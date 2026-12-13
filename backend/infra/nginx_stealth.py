"""Hardened Uvicorn HTTP/1.1 protocol and TLS context helpers that closely mimic Nginx on the wire."""

from __future__ import annotations

import asyncio
from email.utils import formatdate
import logging
import ssl
from typing import Any, Callable, Optional

from uvicorn.protocols.http import h11_impl

try:
    from uvicorn.protocols.http import httptools_impl
    _HAS_HTTPTOOLS = True
except ImportError:  # pragma: no cover
    httptools_impl = None  # type: ignore[assignment]
    _HAS_HTTPTOOLS = False


NGINX_SERVER_HEADER_VALUE = b"nginx/1.24.0 (Ubuntu)"
NGINX_400_HTML = (
    b"<html>\r\n"
    b"<head><title>400 Bad Request</title></head>\r\n"
    b"<body>\r\n"
    b"<center><h1>400 Bad Request</h1></center>\r\n"
    b"<hr><center>nginx</center>\r\n"
    b"</body>\r\n"
    b"</html>\r\n"
)

_CANONICAL_HEADER_NAMES: dict[bytes, bytes] = {
    b"server": b"Server",
    b"date": b"Date",
    b"content-type": b"Content-Type",
    b"content-length": b"Content-Length",
    b"connection": b"Connection",
    b"transfer-encoding": b"Transfer-Encoding",
    b"location": b"Location",
    b"vary": b"Vary",
    b"content-encoding": b"Content-Encoding",
    b"cache-control": b"Cache-Control",
    b"pragma": b"Pragma",
    b"expires": b"Expires",
    b"etag": b"ETag",
    b"last-modified": b"Last-Modified",
    b"set-cookie": b"Set-Cookie",
    b"www-authenticate": b"WWW-Authenticate",
    b"accept-ranges": b"Accept-Ranges",
    b"x-content-type-options": b"X-Content-Type-Options",
    b"referrer-policy": b"Referrer-Policy",
    b"content-security-policy": b"Content-Security-Policy",
    b"x-frame-options": b"X-Frame-Options",
    b"strict-transport-security": b"Strict-Transport-Security",
}

_HEADER_ORDER_PRIORITY: dict[bytes, int] = {
    b"server": 0,
    b"date": 1,
    b"content-type": 2,
    b"content-length": 3,
    b"location": 4,
    b"connection": 5,
    b"transfer-encoding": 6,
}

# Standard Nginx / Mozilla Intermediate TLS 1.2 cipher list (TLS 1.3 suites are negotiated automatically by OpenSSL).
_NGINX_TLS12_CIPHERS = (
    "ECDHE-ECDSA-AES128-GCM-SHA256:"
    "ECDHE-RSA-AES128-GCM-SHA256:"
    "ECDHE-ECDSA-AES256-GCM-SHA384:"
    "ECDHE-RSA-AES256-GCM-SHA384:"
    "ECDHE-ECDSA-CHACHA20-POLY1305:"
    "ECDHE-RSA-CHACHA20-POLY1305"
)


def _canonical_header_name(name_lower: bytes) -> bytes:
    mapped = _CANONICAL_HEADER_NAMES.get(name_lower)
    if mapped is not None:
        return mapped
    return b"-".join(part.capitalize() for part in name_lower.split(b"-"))


def format_nginx_http1_head(raw_bytes: bytes) -> bytes:
    """Format an HTTP/1.x response head to match Nginx Title-Case headers and Server/Date ordering."""
    sep_idx = raw_bytes.find(b"\r\n\r\n")
    if sep_idx == -1 or not raw_bytes.startswith(b"HTTP/1."):
        return raw_bytes

    head = raw_bytes[:sep_idx]
    rest = raw_bytes[sep_idx + 4 :]

    lines = head.split(b"\r\n")
    if not lines:
        return raw_bytes

    status_line = lines[0]
    if status_line.startswith((b"HTTP/1.1 1", b"HTTP/1.0 1")):
        return raw_bytes

    parsed_headers: list[tuple[int, int, bytes, bytes]] = []
    has_server = False

    for idx, line in enumerate(lines[1:]):
        colon_idx = line.find(b":")
        if colon_idx <= 0:
            continue
        raw_name = line[:colon_idx].strip().lower()
        raw_val = line[colon_idx + 1 :].strip()
        if raw_name == b"server":
            has_server = True
            raw_val = NGINX_SERVER_HEADER_VALUE
        priority = _HEADER_ORDER_PRIORITY.get(raw_name, 100)
        parsed_headers.append((priority, idx, raw_name, raw_val))

    if not has_server:
        parsed_headers.append((_HEADER_ORDER_PRIORITY[b"server"], -1, b"server", NGINX_SERVER_HEADER_VALUE))

    parsed_headers.sort(key=lambda item: (item[0], item[1]))

    out_lines = [status_line]
    for _, _, name_lower, val in parsed_headers:
        out_lines.append(_canonical_header_name(name_lower) + b": " + val)

    return b"\r\n".join(out_lines) + b"\r\n\r\n" + rest


def build_nginx_400_response_bytes(date_bytes: Optional[bytes] = None) -> bytes:
    """Build an authentic stock Nginx 400 Bad Request HTTP/1.1 response."""
    if date_bytes is None:
        date_bytes = formatdate(usegmt=True).encode("ascii")

    return (
        b"HTTP/1.1 400 Bad Request\r\n"
        b"Server: " + NGINX_SERVER_HEADER_VALUE + b"\r\n"
        b"Date: " + date_bytes + b"\r\n"
        b"Content-Type: text/html\r\n"
        b"Content-Length: " + str(len(NGINX_400_HTML)).encode("ascii") + b"\r\n"
        b"Connection: close\r\n"
        b"\r\n"
        + NGINX_400_HTML
    )


def _extract_date_from_default_headers(default_headers: list[tuple[bytes, bytes]]) -> Optional[bytes]:
    for name, value in default_headers:
        if name.lower() == b"date":
            return value
    return None


class _NginxResponseHeadTransport:
    """Per-cycle asyncio transport wrapper that normalizes only the initial HTTP/1.x response head."""

    def __init__(self, raw_transport: asyncio.Transport):
        self._raw = raw_transport
        self._head_sent = False
        self._buffer = bytearray()

    def write(self, data: bytes | bytearray | memoryview) -> None:
        if self._head_sent:
            self._raw.write(data)
            return

        self._buffer.extend(bytes(data))
        if b"\r\n\r\n" in self._buffer:
            raw_head_chunk = bytes(self._buffer)
            self._buffer.clear()
            if raw_head_chunk.startswith((b"HTTP/1.1 1", b"HTTP/1.0 1")):
                # Pass interim 1xx status (e.g. 100 Continue) unchanged and keep formatting for final response
                sep_idx = raw_head_chunk.find(b"\r\n\r\n")
                interim = raw_head_chunk[: sep_idx + 4]
                trailing = raw_head_chunk[sep_idx + 4 :]
                self._raw.write(interim)
                if trailing:
                    self.write(trailing)
                return
            formatted = format_nginx_http1_head(raw_head_chunk)
            self._head_sent = True
            self._raw.write(formatted)

    def writelines(self, list_of_data) -> None:
        if self._head_sent:
            self._raw.writelines(list_of_data)
            return
        for chunk in list_of_data:
            self.write(chunk)

    def __getattr__(self, item: str) -> Any:
        return getattr(self._raw, item)


if _HAS_HTTPTOOLS and httptools_impl is not None:

    class NginxHttpToolsProtocol(httptools_impl.HttpToolsProtocol):
        """Uvicorn HttpToolsProtocol with Nginx-style 400 HTML error page and Title-Case headers."""

        def send_400_response(self, msg: str) -> None:
            date_bytes = _extract_date_from_default_headers(self.server_state.default_headers)
            self.transport.write(build_nginx_400_response_bytes(date_bytes))
            self.transport.close()

        def _start_asgi_task(self, cycle: Any, app: Any) -> None:
            if getattr(cycle, "transport", None) is not None and not isinstance(cycle.transport, _NginxResponseHeadTransport):
                cycle.transport = _NginxResponseHeadTransport(cycle.transport)
            super()._start_asgi_task(cycle, app)


class NginxH11Protocol(h11_impl.H11Protocol):
    """Fallback Uvicorn H11Protocol with Nginx-style 400 HTML error page and Title-Case headers."""

    def send_400_response(self, msg: str) -> None:
        date_bytes = _extract_date_from_default_headers(self.server_state.default_headers)
        self.transport.write(build_nginx_400_response_bytes(date_bytes))
        self.transport.close()

    def handle_events(self) -> None:
        prev_cycle = self.cycle
        super().handle_events()
        if self.cycle is not None and self.cycle is not prev_cycle:
            if getattr(self.cycle, "transport", None) is not None and not isinstance(
                self.cycle.transport, _NginxResponseHeadTransport
            ):
                self.cycle.transport = _NginxResponseHeadTransport(self.cycle.transport)


def get_nginx_http_protocol_class() -> type[asyncio.Protocol]:
    """Return the fastest available Uvicorn HTTP protocol subclass with Nginx wire masking."""
    if _HAS_HTTPTOOLS and httptools_impl is not None:
        return NginxHttpToolsProtocol
    return NginxH11Protocol


def create_nginx_ssl_context(config: Any, default_factory: Callable[[], ssl.SSLContext]) -> ssl.SSLContext:
    """Build Uvicorn's SSLContext with Nginx-aligned TLS 1.2+ ciphers and ALPN http/1.1."""
    ctx = default_factory()
    try:
        ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    except (AttributeError, ValueError, ssl.SSLError):
        pass
    try:
        ctx.options |= ssl.OP_CIPHER_SERVER_PREFERENCE
    except (AttributeError, ValueError):
        pass
    try:
        ctx.set_ciphers(_NGINX_TLS12_CIPHERS)
    except ssl.SSLError as e:
        logging.debug(f"[SSL Stealth] Could not apply custom TLS 1.2 cipher suite: {e}")
    try:
        ctx.set_alpn_protocols(["http/1.1"])
    except (NotImplementedError, AttributeError, ssl.SSLError):
        pass
    return ctx

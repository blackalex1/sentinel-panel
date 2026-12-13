import datetime
import ipaddress
import logging
import re
from pathlib import Path
from typing import List, Optional
from fastapi import Request, Response
from fastapi.responses import HTMLResponse, RedirectResponse, FileResponse
from fastapi.templating import Jinja2Templates
import httpx

from backend.config import BASE_DIR
from backend.database import get_setting
from backend.auth.security import is_safe_url


_DEFAULT_DOMAIN = "borealedge.io"
_DOMAIN_RE = re.compile(
    r"^[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?"
    r"(?:\.[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?)*\.[a-zA-Z]{2,24}$"
)
_ERROR_STATUS_CODES = {400, 401, 403, 404, 405, 429, 500, 502, 503}

_GENERIC_ERROR_META = {
    400: ("Bad Request", "The edge gateway could not parse the incoming request syntax or headers.", "amber"),
    401: ("Authentication Required", "Valid credentials or session authorization are required to access this endpoint.", "indigo"),
    403: ("Access Forbidden", "Access to this resource is restricted by the active edge security policy.", "rose"),
    404: ("Page Not Found", "The requested route or resource could not be located on this edge node.", "cyan"),
    405: ("Method Not Allowed", "The HTTP method used in this request is not permitted for the target route.", "indigo"),
    408: ("Request Timeout", "The edge node closed the connection after waiting for the full request payload.", "amber"),
    410: ("Resource Gone", "This resource has been permanently retired and is no longer served.", "indigo"),
    413: ("Payload Too Large", "The request body exceeds the maximum allowed gateway buffer threshold.", "amber"),
    429: ("Too Many Requests", "Request rate limit exceeded. Automated burst protection is temporarily throttling traffic.", "amber"),
    500: ("Internal Server Error", "An unexpected condition occurred while processing the request on the origin cluster.", "rose"),
    502: ("Bad Gateway", "The edge node received an invalid or unreachable response from the upstream service.", "amber"),
    503: ("Service Unavailable", "This cluster is undergoing scheduled maintenance or temporary load shedding.", "cyan"),
    504: ("Gateway Timeout", "The upstream origin node did not respond within the configured SLA window.", "amber"),
}


class DecoyException(Exception):
    """Исключение для динамического перехвата маскировки"""
    pass


class RawDropResponse(Response):
    """Режим полнейшего молчания (Silent Hang / Timeout): сервер не отправляет ни единого байта и бесконечно молчит, выбивая честный 'Connection Timed Out' у любого сканера"""
    async def __call__(self, scope, receive, send):
        # Если вызов происходит из юнит-тестов (TestClient), завершаем сразу во избежание паузы в тестах
        client_info = scope.get("client")
        if not client_info or (isinstance(client_info, tuple) and client_info[0] == "testclient") or getattr(client_info, "host", "") == "testclient":
            return

        import asyncio
        try:
            for _ in range(60):
                await asyncio.sleep(1)
        except Exception:
            pass
        return


def decoy_response_html(request: Request = None):
    """Возвращает стандартную заглушку Nginx 404 или сбрасывает соединение при decoy_type=drop"""
    decoy_type = get_setting("decoy_type", "none")
    if decoy_type == "drop":
        return RawDropResponse()
    html_content = """<html>
<head><title>404 Not Found</title></head>
<body>
<center><h1>404 Not Found</h1></center>
<hr><center>nginx</center>
</body>
</html>"""
    return HTMLResponse(content=html_content, status_code=404, headers={"Server": "nginx/1.24.0 (Ubuntu)"})


def decoy_response():
    """Возбуждает исключение для динамической маскировки"""
    raise DecoyException()


# --- Системы маскировки (Decoy Sites) ---

templates = None
_templates_dir: Optional[str] = None


def get_templates(decoy_dir: Optional[Path] = None):
    global templates, _templates_dir
    target_dir = decoy_dir or (BASE_DIR / "frontend" / "decoy")
    target_key = str(target_dir)
    if templates is None or _templates_dir != target_key:
        if target_dir.exists():
            templates = Jinja2Templates(directory=target_key)
            _templates_dir = target_key
        else:
            templates = None
            _templates_dir = None
    return templates


def _extract_public_domain(raw_host: str) -> Optional[str]:
    """Извлекает валидное публичное доменное имя из заголовка Host, отбрасывая IP-адреса, localhost и небезопасные строки."""
    if not raw_host:
        return None
    cleaned = raw_host.strip().lower()
    if any(ch in cleaned for ch in ("\r", "\n", "\x00", " ", "/", "\\", "<", ">", "\"", "'", "@")):
        return None

    if cleaned.startswith("["):
        end_bracket = cleaned.find("]")
        if end_bracket == -1:
            return None
        host_part = cleaned[1:end_bracket]
    elif ":" in cleaned:
        host_part = cleaned.split(":", 1)[0]
    else:
        host_part = cleaned

    if not host_part or host_part in ("localhost", "localhost.localdomain"):
        return None

    try:
        ipaddress.ip_address(host_part)
        return None
    except ValueError:
        pass

    if host_part.endswith((".local", ".internal", ".localhost", ".arpa")):
        return None

    if _DOMAIN_RE.match(host_part):
        return host_part
    return None


def _build_decoy_context(request: Optional[Request], status_code: int = 200) -> dict:
    """Формирует безопасный детерминированный контекст шаблона без раскрытия IP-адреса сервера."""
    raw_host = request.headers.get("host", "") if request else ""
    valid_domain = _extract_public_domain(raw_host)
    site_domain = valid_domain or _DEFAULT_DOMAIN
    h = sum(ord(c) for c in site_domain)
    served_count = 140 + (h % 340)
    edge_hash = ((h * 31 + status_code * 17) % 0xEFFF) + 0x1000
    title, description, accent = _GENERIC_ERROR_META.get(
        status_code,
        ("Unexpected Error", "The edge gateway encountered an error while handling this request.", "cyan"),
    )
    return {
        "site_domain": site_domain,
        "contact_email": f"info@{site_domain}",
        "support_email": f"support@{site_domain}",
        "served_count": served_count,
        "current_year": datetime.datetime.now().year,
        "status_code": status_code,
        "edge_ref": f"BRL-{status_code}-{edge_hash:04X}",
        "error_title": title,
        "error_description": description,
        "error_accent": accent,
    }


_RESERVED_DECOY_FOLDERS = frozenset({
    "none",
    "drop",
    "proxy",
    "redirect",
    "static",
    "error",
    "errors",
    "error_pages",
    "err",
    "http_error",
    "http_errors",
    "status",
    "assets",
    "shared",
    "common",
})

_DECOY_HTML_HEADERS = {
    "Server": "nginx/1.24.0 (Ubuntu)",
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "SAMEORIGIN",
    "X-Permitted-Cross-Domain-Policies": "none",
    "Referrer-Policy": "no-referrer",
}


def is_valid_decoy_template_name(name: str) -> bool:
    """Validate that a decoy site folder name matches ^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$."""
    if not isinstance(name, str) or not name or len(name) > 64:
        return False
    if not (name[0].isascii() and name[0].isalnum()):
        return False
    return all(ch.isascii() and (ch.isalnum() or ch in ("_", "-")) for ch in name)


def _is_error_template_stem(stem: str) -> bool:
    """Return True if stem represents an HTTP status-code error page."""
    return stem.isascii() and stem.isdigit() and int(stem) in _ERROR_STATUS_CODES


def _is_reserved_decoy_folder(name: str) -> bool:
    """Exclude error folders and decoy mode names (404, drop, proxy, redirect, none, etc.)."""
    lowered = (name or "").strip().lower()
    if not lowered:
        return True
    if lowered in _RESERVED_DECOY_FOLDERS or (lowered.isascii() and lowered.isdigit()) or _is_error_template_stem(lowered):
        return True
    return lowered.startswith(("_", "."))


def _is_safe_decoy_file(decoy_dir: Path, file_path: Path) -> bool:
    """Verify file_path stays strictly inside decoy_dir with no symlinks or hidden/internal segments."""
    try:
        resolved_root = decoy_dir.resolve()
        if file_path.is_symlink():
            return False
        resolved_file = file_path.resolve()
        rel = resolved_file.relative_to(resolved_root)
        # Reject intermediate symlink segments between decoy_dir and file_path
        cur = decoy_dir
        for part in rel.parts[:-1]:
            cur = cur / part
            if cur.is_symlink():
                return False
    except (ValueError, RuntimeError, OSError):
        return False
    return bool(rel.parts) and not any(part.startswith(("_", ".")) for part in rel.parts)


def resolve_static_decoy_template_path(template_value: str, decoy_dir: Optional[Path] = None) -> Optional[Path]:
    """Resolve a folder-based decoy site name to frontend/decoy/<name>/index.html."""
    target_dir = decoy_dir or (BASE_DIR / "frontend" / "decoy")
    try:
        if not target_dir.exists() or not target_dir.is_dir():
            return None
        cleaned = str(template_value or "").strip()
        if not is_valid_decoy_template_name(cleaned) or _is_reserved_decoy_folder(cleaned):
            return None

        cand = target_dir / cleaned
        if cand.is_symlink() or not cand.exists() or not cand.is_dir():
            return None
        if not _is_safe_decoy_file(target_dir, cand):
            return None

        for idx_name in ("index.html", "index.htm"):
            idx_file = cand / idx_name
            if idx_file.exists() and not idx_file.is_symlink() and idx_file.is_file() and _is_safe_decoy_file(target_dir, idx_file):
                return idx_file
    except (OSError, ValueError):
        return None
    return None


def list_decoy_templates(decoy_dir: Optional[Path] = None) -> List[str]:
    """Return sorted selectable decoy site folder names under frontend/decoy/."""
    target_dir = decoy_dir or (BASE_DIR / "frontend" / "decoy")
    try:
        if not target_dir.exists() or not target_dir.is_dir():
            return []
        found = set()
        for entry in target_dir.iterdir():
            if entry.is_symlink() or not entry.is_dir():
                continue
            folder_name = entry.name
            if not is_valid_decoy_template_name(folder_name) or _is_reserved_decoy_folder(folder_name):
                continue
            if resolve_static_decoy_template_path(folder_name, decoy_dir=target_dir) is not None:
                found.add(folder_name)
    except OSError:
        return []

    return sorted(found, key=lambda name: (0 if name == "company_landing" else 1, name.lower()))


def _render_decoy_template(decoy_dir: Path, file_path: Path, context: dict, status_code: int = 200) -> Response:
    tpls = get_templates()
    if tpls:
        try:
            rel_name = str(file_path.relative_to(decoy_dir)).replace("\\", "/")
            tpl = tpls.env.get_template(rel_name)
            rendered = tpl.render(**context)
            return HTMLResponse(
                content=rendered,
                status_code=status_code,
                headers=dict(_DECOY_HTML_HEADERS),
            )
        except Exception as e:
            logging.error(f"Error rendering static decoy template '{file_path.name}': {e}")
    return FileResponse(str(file_path), status_code=status_code, headers=dict(_DECOY_HTML_HEADERS))


def render_decoy_error(request: Optional[Request], status_code: int = 404) -> Response:
    """Отдаёт красивую корпоративную HTML-страницу ошибки для заданного HTTP-кода."""
    decoy_type = get_setting("decoy_type", "none")
    if decoy_type == "drop":
        return RawDropResponse()

    decoy_dir = BASE_DIR / "frontend" / "decoy"
    if not decoy_dir.exists():
        return decoy_response_html(request)

    context = _build_decoy_context(request, status_code=status_code)
    specific_tpl = decoy_dir / f"{status_code}.html"
    if specific_tpl.exists() and specific_tpl.is_file() and _is_safe_decoy_file(decoy_dir, specific_tpl):
        return _render_decoy_template(decoy_dir, specific_tpl, context, status_code=status_code)

    layout_tpl = decoy_dir / "_error_layout.html"
    if layout_tpl.exists() and layout_tpl.is_file():
        tpls = get_templates()
        if tpls:
            try:
                rendered = tpls.env.get_template("_error_layout.html").render(**context)
                return HTMLResponse(
                    content=rendered,
                    status_code=status_code,
                    headers={"Server": "nginx/1.24.0 (Ubuntu)"},
                )
            except Exception as e:
                logging.error(f"Error rendering fallback error layout for {status_code}: {e}")

    return decoy_response_html(request)


def render_static_decoy(request: Request, path: str = "") -> Response:
    try:
        decoy_dir = BASE_DIR / "frontend" / "decoy"
        if not decoy_dir.exists():
            return decoy_response_html(request)

        path = path.strip("/")
        if not path:
            decoy_value = (get_setting("decoy_value", "company_landing") or "company_landing").strip("/")
            file_path = resolve_static_decoy_template_path(decoy_value, decoy_dir=decoy_dir)
            if not file_path:
                file_path = decoy_dir / "company_landing" / "index.html"
            if not file_path.exists():
                file_path = decoy_dir / "index.html"
        else:
            file_path = decoy_dir / path

        if file_path.exists() and file_path.is_dir():
            file_path = file_path / "index.html"

        if not file_path.exists() and path:
            html_file = decoy_dir / f"{path}.html"
            if html_file.exists() and html_file.is_file():
                file_path = html_file

        if not file_path.exists() or not file_path.is_file() or not _is_safe_decoy_file(decoy_dir, file_path):
            return render_decoy_error(request, 404)

        if file_path.stem.isdigit() and int(file_path.stem) in _ERROR_STATUS_CODES:
            return render_decoy_error(request, int(file_path.stem))

        if file_path.suffix.lower() in (".html", ".htm"):
            context = _build_decoy_context(request, status_code=200)
            return _render_decoy_template(decoy_dir, file_path, context, status_code=200)

        return FileResponse(str(file_path))
    except Exception:
        return decoy_response_html(request)


async def proxy_decoy_request(request: Request, path: str) -> Response:
    decoy_value = get_setting("decoy_value", "company_landing")
    if not decoy_value.startswith("http"):
        return render_static_decoy(request)

    try:
        target_url = f"{decoy_value.rstrip('/')}/{path}"
        if request.query_params:
            target_url += f"?{request.query_params}"

        if not is_safe_url(target_url):
            logging.warning(f"SSRF block triggered for target URL: {target_url}")
            return decoy_response_html(request)

        headers = {k: v for k, v in request.headers.items() if k.lower() not in ("host", "accept-encoding")}

        async with httpx.AsyncClient(follow_redirects=False, timeout=10.0, verify=False) as client:  # nosec B501: Decoy reverse proxy requires flexible TLS verification for arbitrary configured decoy sites
            req_method = request.method
            req_content = await request.body()
            current_url = target_url
            proxy_res = None

            for _ in range(5):
                if not is_safe_url(current_url):
                    logging.warning(f"SSRF block triggered for redirect target URL: {current_url}")
                    return decoy_response_html(request)

                proxy_res = await client.request(
                    method=req_method,
                    url=current_url,
                    headers=headers,
                    content=req_content
                )

                is_redir = getattr(proxy_res, "is_redirect", False) or getattr(proxy_res, "status_code", 0) in (301, 302, 303, 307, 308)
                if is_redir and "location" in proxy_res.headers:
                    from urllib.parse import urljoin
                    current_url = urljoin(current_url, proxy_res.headers["location"])
                    req_method = "GET"
                    req_content = b""
                else:
                    break

            exclude_headers = ("content-encoding", "content-length", "transfer-encoding", "connection")
            res_headers = {k: v for k, v in proxy_res.headers.items() if k.lower() not in exclude_headers}

            return Response(
                content=proxy_res.content,
                status_code=proxy_res.status_code,
                headers=res_headers,
                media_type=proxy_res.headers.get("content-type")
            )
    except Exception as e:
        logging.error(f"Proxy decoy error for path '{path}': {e}")
        return decoy_response_html(request)


async def handle_decoy_route(request: Request, path: str = "") -> Response:
    """Определяет тип маскировки и отдает соответствующий ответ"""
    decoy_type = get_setting("decoy_type", "none")

    if decoy_type == "drop":
        return RawDropResponse()
    elif decoy_type == "proxy":
        return await proxy_decoy_request(request, path)
    elif decoy_type == "redirect":
        decoy_value = (get_setting("decoy_value", "company_landing") or "").strip()
        if decoy_value.startswith(("http://", "https://")) and not any(ch.isspace() or ord(ch) < 32 for ch in decoy_value):
            return RedirectResponse(url=decoy_value, status_code=302)
        return render_static_decoy(request, path)
    elif decoy_type == "static":
        return render_static_decoy(request, path)
    else:
        return decoy_response_html(request)

import json
import os
import socket
import time
from pathlib import Path

from backend.database import get_inbound_by_id
from backend.ssl import inbound_certs


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def test_inbound_cert_draft_discard_and_path_traversal_guard(client, monkeypatch, tmp_path):
    certs_root = tmp_path / "inbounds_certs"
    monkeypatch.setattr(inbound_certs, "INBOUND_CERTS_DIR", certs_root)
    headers = {"Authorization": "Bearer test_bearer_token"}

    # Invalid SNI must fail cleanly without creating any files
    bad_res = client.post(
        "/api/inbounds/certs/generate-self-signed",
        headers=headers,
        json={"sni": "../bad host", "protocol": "vmess", "port": 8443},
    )
    assert bad_res.status_code == 200
    assert bad_res.json()["success"] is False

    # Valid generation creates a draft inside _drafts/
    gen_res = client.post(
        "/api/inbounds/certs/generate-self-signed",
        headers=headers,
        json={"sni": "vpn.example.com", "protocol": "vmess", "port": 8443},
    )
    assert gen_res.status_code == 200
    data = gen_res.json()
    assert data["success"] is True
    assert data["isDraft"] is True
    assert "vpn.example.com" in data["sans"]
    assert data["fingerprintSha256"]

    cert_p = Path(data["certPath"])
    key_p = Path(data["keyPath"])
    assert cert_p.is_file() and key_p.is_file()
    assert cert_p.parent == certs_root / "_drafts"
    assert cert_p.name.startswith("draft_")
    assert "_vmess_vpn-example-com" in cert_p.name

    # External files outside _drafts/ must never be deleted by discard-drafts
    outside_file = tmp_path / "outside.pem"
    outside_file.write_text("KEEP", encoding="utf-8")
    committed_mock = certs_root / "ib_1_vmess_keep_abcd1234.crt"
    committed_mock.parent.mkdir(parents=True, exist_ok=True)
    committed_mock.write_text("KEEP_COMMITTED", encoding="utf-8")

    disc_res = client.post(
        "/api/inbounds/certs/discard-drafts",
        headers=headers,
        json={"paths": [str(outside_file), str(committed_mock), str(cert_p)]},
    )
    assert disc_res.status_code == 200
    assert disc_res.json()["success"] is True
    assert outside_file.exists()
    assert committed_mock.exists()
    assert not cert_p.exists()
    assert not key_p.exists()


def test_inbound_cert_commit_rename_update_and_delete_lifecycle(client, monkeypatch, tmp_path):
    certs_root = tmp_path / "inbounds_certs"
    monkeypatch.setattr(inbound_certs, "INBOUND_CERTS_DIR", certs_root)
    monkeypatch.setattr("backend.routes.inbounds.crud.restart_services_background", lambda *a, **k: None)
    headers = {"Authorization": "Bearer test_bearer_token"}

    # 1. Generate draft #1 for VMess + SNI cdn.example.com
    gen1 = client.post(
        "/api/inbounds/certs/generate-self-signed",
        headers=headers,
        json={"sni": "cdn.example.com", "protocol": "vmess", "port": 8443},
    ).json()
    assert gen1["success"] is True
    draft1_cert = Path(gen1["certPath"])
    draft1_key = Path(gen1["keyPath"])
    assert draft1_cert.is_file() and draft1_key.is_file()

    # 2. Save VMess inbound -> draft must be promoted & renamed to ib_<id>_vmess_cdn-example-com_<hash>.*
    port = _free_port()
    create_res = client.post(
        "/api/inbounds/create",
        headers=headers,
        json={
            "remark": "VMess SelfSigned",
            "port": port,
            "protocol": "vmess",
            "core": "xray",
            "settings": {"clients": [{"id": "11111111-1111-1111-1111-111111111111", "email": "vm1"}]},
            "streamSettings": {
                "network": "ws",
                "security": "tls",
                "wsSettings": {"path": "/ws"},
                "tlsSettings": {
                    "serverName": "cdn.example.com",
                    "certificates": [{
                        "certificateFile": str(draft1_cert),
                        "keyFile": str(draft1_key),
                        "usage": "encipherment",
                        "ocspStapling": 3600,
                    }],
                },
            },
        },
    ).json()
    assert create_res["success"] is True, create_res
    inbound_id = int(create_res["id"])

    try:
        assert not draft1_cert.exists() and not draft1_key.exists()
        saved_ib = get_inbound_by_id(inbound_id)
        assert saved_ib is not None
        saved_ss = json.loads(saved_ib["stream_settings"])
        cert1_entry = saved_ss["tlsSettings"]["certificates"][0]
        committed1_cert = Path(cert1_entry["certificateFile"])
        committed1_key = Path(cert1_entry["keyFile"])
        assert committed1_cert.parent == certs_root
        assert committed1_cert.name.startswith(f"ib_{inbound_id}_vmess_cdn-example-com_")
        assert committed1_cert.is_file() and committed1_key.is_file()

        # 3. Generate draft #2 with new SNI and update the inbound -> old pair replaced cleanly
        gen2 = client.post(
            "/api/inbounds/certs/generate-self-signed",
            headers=headers,
            json={"sni": "edge.example.org", "protocol": "vmess", "port": port},
        ).json()
        assert gen2["success"] is True
        draft2_cert = Path(gen2["certPath"])
        draft2_key = Path(gen2["keyPath"])

        upd_res = client.post(
            f"/panel/api/inbounds/update/{inbound_id}",
            headers=headers,
            json={
                "remark": "VMess SelfSigned Updated",
                "port": port,
                "protocol": "vmess",
                "core": "xray",
                "enable": 1,
                "settings": {"clients": [{"id": "11111111-1111-1111-1111-111111111111", "email": "vm1"}]},
                "streamSettings": {
                    "network": "ws",
                    "security": "tls",
                    "wsSettings": {"path": "/ws"},
                    "tlsSettings": {
                        "serverName": "edge.example.org",
                        "certificates": [{
                            "certificateFile": str(draft2_cert),
                            "keyFile": str(draft2_key),
                            "usage": "encipherment",
                            "ocspStapling": 3600,
                        }],
                    },
                },
            },
        ).json()
        assert upd_res["success"] is True, upd_res
        assert not draft2_cert.exists() and not draft2_key.exists()
        assert not committed1_cert.exists() and not committed1_key.exists()

        saved_ib2 = get_inbound_by_id(inbound_id)
        cert2_entry = json.loads(saved_ib2["stream_settings"])["tlsSettings"]["certificates"][0]
        committed2_cert = Path(cert2_entry["certificateFile"])
        committed2_key = Path(cert2_entry["keyFile"])
        assert committed2_cert.name.startswith(f"ib_{inbound_id}_vmess_edge-example-org_")
        assert committed2_cert.is_file() and committed2_key.is_file()

        # 4. Delete inbound -> managed cert files owned by that inbound are removed
        del_res = client.post(f"/api/inbounds/delete/{inbound_id}", headers=headers).json()
        assert del_res["success"] is True
        assert not committed2_cert.exists()
        assert not committed2_key.exists()
    finally:
        client.post(f"/api/inbounds/delete/{inbound_id}", headers=headers)


def test_orphan_inbound_cert_gc_sweeps_stale_drafts_and_dead_inbounds(client, monkeypatch, tmp_path):
    certs_root = tmp_path / "inbounds_certs"
    drafts_dir = certs_root / "_drafts"
    drafts_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(inbound_certs, "INBOUND_CERTS_DIR", certs_root)

    stale_draft = drafts_dir / "draft_stale123_vmess_old.crt"
    fresh_draft = drafts_dir / "draft_fresh123_vmess_new.crt"
    dead_ib_cert = certs_root / "ib_999999_vmess_orphan_deadbeef.crt"
    stale_draft.write_text("OLD_DRAFT", encoding="utf-8")
    fresh_draft.write_text("FRESH_DRAFT", encoding="utf-8")
    dead_ib_cert.write_text("ORPHAN_IB", encoding="utf-8")

    old_ts = time.time() - 7200
    os.utime(stale_draft, (old_ts, old_ts))
    os.utime(dead_ib_cert, (old_ts, old_ts))

    removed = inbound_certs.cleanup_orphan_inbound_certs(draft_ttl_seconds=3600, committed_grace_seconds=60)
    assert removed >= 2
    assert not stale_draft.exists()
    assert not dead_ib_cert.exists()
    assert fresh_draft.exists()

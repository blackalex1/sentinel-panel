import pytest
from unittest.mock import patch

pytestmark = pytest.mark.xdist_group("core_ops")

from backend.database import db_session, Inbound, ClientStats
from backend.cores.singbox.service import query_singbox_traffic, stop_singbox
from backend.cores.xray.service import query_traffic_stats, stop_xray
from backend.sentinel_core_bridge.traffic_sessions import reset_unified_traffic_stats


def test_singbox_traffic_calculation_cumulative_deltas(monkeypatch):
    """Verifies query_singbox_traffic applies Go-computed wrap-safe deltas cleanly."""
    stop_singbox()
    reset_unified_traffic_stats()

    email = "test_user_singbox@example.com"
    with db_session() as session:
        session.query(ClientStats).filter_by(email=email).delete()
        ib = session.query(Inbound).filter_by(core="singbox").first()
        if not ib:
            ib = Inbound(remark="Singbox Test Inbound", port=19090, protocol="vless", core="singbox", enable=1)
            session.add(ib)
            session.commit()
        ib_id = ib.id
        c = ClientStats(inbound_id=ib_id, email=email, client_uuid_or_pwd="uuid-test-sb", up=0, down=0)
        session.add(c)
        session.commit()

    monkeypatch.setattr("backend.cores.singbox.service.is_singbox_running", lambda: True)

    polls = [
        {
            "success": True,
            "sessionIps": {},
            "deltas": [{"key": email, "kind": "client", "email": email, "upDelta": 10 * 1024 * 1024, "downDelta": 100 * 1024 * 1024, "activeCore": "singbox"}],
        },
        {
            "success": True,
            "sessionIps": {},
            "deltas": [{"key": email, "kind": "client", "email": email, "upDelta": 20 * 1024 * 1024, "downDelta": 200 * 1024 * 1024, "activeCore": "singbox"}],
        },
        {
            "success": True,
            "sessionIps": {},
            "deltas": [{"key": email, "kind": "client", "email": email, "upDelta": 5 * 1024 * 1024, "downDelta": 50 * 1024 * 1024, "activeCore": "singbox"}],
        },
    ]

    with patch("backend.sentinel_core_bridge.traffic_sessions.get_unified_traffic_deltas", side_effect=polls):
        query_singbox_traffic()
        with db_session() as session:
            c = session.query(ClientStats).filter_by(email=email).first()
            assert c.down == 100 * 1024 * 1024
            assert c.up == 10 * 1024 * 1024

        query_singbox_traffic()
        with db_session() as session:
            c = session.query(ClientStats).filter_by(email=email).first()
            assert c.down == 300 * 1024 * 1024
            assert c.up == 30 * 1024 * 1024

        query_singbox_traffic()
        with db_session() as session:
            c = session.query(ClientStats).filter_by(email=email).first()
            assert c.down == 350 * 1024 * 1024
            assert c.up == 35 * 1024 * 1024

    stop_singbox()


def test_xray_traffic_calculation_single_update_per_email():
    """Verifies multi-inbound clients receive delta once on matching inbound."""
    stop_xray()
    email = "multi_inbound_user@example.com"

    with db_session() as session:
        session.query(ClientStats).filter_by(email=email).delete()
        inbounds = session.query(Inbound).limit(2).all()
        if len(inbounds) < 2:
            ib1 = Inbound(remark="IB 1", port=40001, protocol="vless")
            ib2 = Inbound(remark="IB 2", port=40002, protocol="vmess")
            session.add_all([ib1, ib2])
            session.commit()
            inbounds = [ib1, ib2]

        c1 = ClientStats(inbound_id=inbounds[0].id, email=email, client_uuid_or_pwd="pwd1", up=0, down=0)
        c2 = ClientStats(inbound_id=inbounds[1].id, email=email, client_uuid_or_pwd="pwd2", up=0, down=0)
        session.add_all([c1, c2])
        session.commit()

    reset_unified_traffic_stats()
    with patch(
        "backend.sentinel_core_bridge.traffic_sessions.get_unified_traffic_deltas",
        return_value={
            "success": True,
            "sessionIps": {},
            "deltas": [{"key": email, "kind": "client", "email": email, "upDelta": 50 * 1024 * 1024, "downDelta": 500 * 1024 * 1024, "activeCore": "xray"}],
        },
    ):
        query_traffic_stats()

    with db_session() as session:
        records = session.query(ClientStats).filter_by(email=email).all()
        assert sum(r.down for r in records) == 500 * 1024 * 1024
        assert sum(r.up for r in records) == 50 * 1024 * 1024

    stop_xray()

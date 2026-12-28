import json
from backend.models import RoutingRule
from backend.database import connection as _db_conn

def routing_rule_to_dict(rule: RoutingRule) -> dict:
    if not rule:
        return None
    return {
        "id": rule.id,
        "remark": rule.remark,
        "outbound_tag": rule.outbound_tag,
        "inbound_tags": json.loads(rule.inbound_tags) if rule.inbound_tags else [],
        "users": json.loads(rule.users) if rule.users else [],
        "domains": json.loads(rule.domains) if rule.domains else [],
        "ips": json.loads(rule.ips) if rule.ips else [],
        "ports": json.loads(rule.ports) if getattr(rule, "ports", None) else [],
        "protocols": json.loads(rule.protocols) if rule.protocols else [],
        "enable": rule.enable,
        "sort_order": rule.sort_order
    }

def get_all_routing_rules():
    with _db_conn.db_session() as session:
        rules = session.query(RoutingRule).order_by(RoutingRule.sort_order.asc()).all()
        return [routing_rule_to_dict(r) for r in rules]

def get_routing_rule_by_id(rule_id: int):
    with _db_conn.db_session() as session:
        rule = session.query(RoutingRule).filter_by(id=rule_id).first()
        return routing_rule_to_dict(rule)

def add_routing_rule(remark: str, outbound_tag: str, inbound_tags: list = None, users: list = None, domains: list = None, ips: list = None, protocols: list = None, enable: int = 1, sort_order: int = 0, ports: list = None):
    def _create():
        with _db_conn.db_session() as session:
            effective_order = sort_order
            if effective_order == 0:
                max_order = session.query(RoutingRule.sort_order).order_by(RoutingRule.sort_order.desc()).first()
                effective_order = (max_order[0] + 1) if (max_order and max_order[0] is not None) else 1

            rule = RoutingRule(
                remark=remark,
                outbound_tag=outbound_tag,
                inbound_tags=json.dumps(inbound_tags or []),
                users=json.dumps(users or []),
                domains=json.dumps(domains or []),
                ips=json.dumps(ips or []),
                ports=json.dumps(ports or []),
                protocols=json.dumps(protocols or []),
                enable=enable,
                sort_order=effective_order
            )
            session.add(rule)
            session.flush()
            return rule.id

    return _db_conn.run_with_sequence_retry(_create, tables=("routing_rules",))

def update_routing_rule(rule_id: int, remark: str, outbound_tag: str, inbound_tags: list = None, users: list = None, domains: list = None, ips: list = None, protocols: list = None, enable: int = 1, sort_order: int = None, ports: list = None):
    with _db_conn.db_session() as session:
        rule = session.query(RoutingRule).filter_by(id=rule_id).first()
        if not rule:
            return False
            
        rule.remark = remark
        rule.outbound_tag = outbound_tag
        rule.inbound_tags = json.dumps(inbound_tags or [])
        rule.users = json.dumps(users or [])
        rule.domains = json.dumps(domains or [])
        rule.ips = json.dumps(ips or [])
        if ports is not None:
            rule.ports = json.dumps(ports)
        rule.protocols = json.dumps(protocols or [])
        rule.enable = enable
        if sort_order is not None:
            rule.sort_order = sort_order
        return True

def delete_routing_rule(rule_id: int):
    with _db_conn.db_session() as session:
        rule = session.query(RoutingRule).filter_by(id=rule_id).first()
        if not rule:
            return False
        session.delete(rule)
        return True

def update_rules_priority(rule_ids_in_order: list):
    with _db_conn.db_session() as session:
        rules = session.query(RoutingRule).all()
        rule_map = {r.id: r for r in rules}
        for idx, rule_id in enumerate(rule_ids_in_order):
            rule = rule_map.get(int(rule_id))
            if rule:
                rule.sort_order = idx + 1
        return True



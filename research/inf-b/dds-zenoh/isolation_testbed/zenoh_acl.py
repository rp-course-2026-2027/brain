import argparse
import json
import re
from functools import cache
from pathlib import Path

from isolation_testbed.contracts import (
    PUBLIC_RPC_SERVICES,
    PUBLIC_TELEMETRY_TOPICS,
    validate_domain_id,
    validate_robot_id,
)

ALL_ZENOH_MESSAGES: list[str] = [
    "put",
    "delete",
    "declare_subscriber",
    "query",
    "reply",
    "declare_queryable",
    "liveliness_token",
    "liveliness_query",
    "declare_liveliness_subscriber",
]


def mangle_ros_name(ros_path: str) -> str:
    if not ros_path.startswith("/"):
        raise ValueError(
            f"Expected absolute ROS name starting with '/', got {ros_path!r}"
        )
    return ros_path.replace("/", "%")


def _base_router_transport_config(
    listen_endpoint: str, connect_endpoints: list[str]
) -> dict:
    return {
        "mode": "router",
        "listen": {"endpoints": [listen_endpoint]},
        "connect": {
            "timeout_ms": {"router": -1, "peer": -1, "client": 0},
            "endpoints": connect_endpoints,
            "exit_on_failure": {"router": False, "peer": False, "client": True},
            "retry": {
                "period_init_ms": 500,
                "period_max_ms": 2000,
                "period_increase_factor": 2,
            },
        },
        "scouting": {
            "timeout": 3000,
            "delay": 200,
            "multicast": {"enabled": False},
            "gossip": {"enabled": True, "multihop": True},
        },
    }


def _build_hub_acl_rules(domain_id: int) -> list[dict]:
    telemetry_keys = [f"{domain_id}/*/{topic}/*/*" for topic in PUBLIC_TELEMETRY_TOPICS]
    rpc_keys = [f"{domain_id}/*/{srv}/*/*" for srv in PUBLIC_RPC_SERVICES]
    lv_token_keys = [f"@ros2_lv/{domain_id}/*/*/*/NN/**"]
    for topic in PUBLIC_TELEMETRY_TOPICS:
        mangled_suffix = topic.replace("/", "%")
        lv_token_keys.append(
            f"@ros2_lv/{domain_id}/*/*/*/MP/*/*/*/%$*%{mangled_suffix}/**"
        )
        lv_token_keys.append(
            f"@ros2_lv/{domain_id}/*/*/*/MS/*/*/*/%$*%{mangled_suffix}/**"
        )
    for srv in PUBLIC_RPC_SERVICES:
        mangled_suffix = srv.replace("/", "%")
        lv_token_keys.append(
            f"@ros2_lv/{domain_id}/*/*/*/SS/*/*/*/%$*%{mangled_suffix}/**"
        )
        lv_token_keys.append(
            f"@ros2_lv/{domain_id}/*/*/*/SC/*/*/*/%$*%{mangled_suffix}/**"
        )

    return [
        {
            "id": "allow_hub_lv_queries",
            "messages": ["liveliness_query", "declare_liveliness_subscriber"],
            "flows": ["ingress", "egress"],
            "permission": "allow",
            "key_exprs": [f"@ros2_lv/{domain_id}/**"],
        },
        {
            "id": "allow_hub_lv_tokens",
            "messages": ["liveliness_token", "reply"],
            "flows": ["ingress", "egress"],
            "permission": "allow",
            "key_exprs": lv_token_keys,
        },
        {
            "id": "allow_hub_telemetry",
            "messages": ["put", "delete", "declare_subscriber"],
            "flows": ["ingress", "egress"],
            "permission": "allow",
            "key_exprs": telemetry_keys,
        },
        {
            "id": "allow_hub_tf_static_cache",
            "messages": list(ALL_ZENOH_MESSAGES),
            "flows": ["ingress", "egress"],
            "permission": "allow",
            "key_exprs": [
                f"{domain_id}/*/tf_static/*/*",
                f"{domain_id}/*/tf_static/*/*/@adv/**",
            ],
        },
        {
            "id": "allow_hub_rpc",
            "messages": ["query", "reply", "declare_queryable"],
            "flows": ["ingress", "egress"],
            "permission": "allow",
            "key_exprs": rpc_keys,
        },
    ]


def build_hub_router_config(
    listen_endpoint: str = "tcp/0.0.0.0:7447",
    domain_id: int = 0,
    hub_ifaces: tuple[str, ...] = ("lo", "eth0"),
) -> dict:
    if not listen_endpoint:
        raise ValueError("listen_endpoint must be non-empty")
    validate_domain_id(domain_id)
    if not hub_ifaces or any(not iface or "/" in iface for iface in hub_ifaces):
        raise ValueError(f"Invalid hub_ifaces {hub_ifaces!r}")

    hub_rules = _build_hub_acl_rules(domain_id)
    cfg = _base_router_transport_config(listen_endpoint, connect_endpoints=[])
    cfg["routing"] = {"router": {"peers_failover_brokering": True}}
    cfg["access_control"] = {
        "enabled": True,
        "default_permission": "deny",
        "rules": hub_rules,
        "subjects": [{"id": "hub_links", "interfaces": list(hub_ifaces)}],
        "policies": [
            {
                "id": "policy_hub",
                "rules": [rule["id"] for rule in hub_rules],
                "subjects": ["hub_links"],
            }
        ],
    }
    return cfg


def _build_wan_data_and_rpc_rules(robot_id: str, domain_id: int) -> list[dict]:
    telemetry_keys = [
        f"{domain_id}/{robot_id}/{topic}/*/*" for topic in PUBLIC_TELEMETRY_TOPICS
    ]
    rpc_keys = [f"{domain_id}/{robot_id}/{srv}/*/*" for srv in PUBLIC_RPC_SERVICES]
    return [
        {
            "id": "allow_telemetry_egress",
            "messages": ["put", "delete"],
            "flows": ["egress"],
            "permission": "allow",
            "key_exprs": telemetry_keys,
        },
        {
            "id": "allow_telemetry_sub_ingress",
            "messages": ["declare_subscriber"],
            "flows": ["ingress"],
            "permission": "allow",
            "key_exprs": telemetry_keys,
        },
        {
            "id": "allow_rpc_ingress",
            "messages": ["query"],
            "flows": ["ingress"],
            "permission": "allow",
            "key_exprs": rpc_keys,
        },
        {
            "id": "allow_rpc_egress",
            "messages": ["declare_queryable", "reply"],
            "flows": ["egress"],
            "permission": "allow",
            "key_exprs": rpc_keys,
        },
    ]


def _build_wan_tf_static_rules(robot_id: str, domain_id: int) -> list[dict]:
    tf_static_base = f"{domain_id}/{robot_id}/tf_static/*/*"
    return [
        {
            "id": "allow_tf_static_cache_egress",
            "messages": ["put", "delete", "reply", "declare_queryable"],
            "flows": ["egress"],
            "permission": "allow",
            "key_exprs": [tf_static_base],
        },
        {
            "id": "allow_tf_static_adv_pub_egress",
            "messages": [
                "put",
                "delete",
                "reply",
                "declare_queryable",
                "liveliness_token",
            ],
            "flows": ["egress"],
            "permission": "allow",
            "key_exprs": [f"{tf_static_base}/@adv/pub/**"],
        },
        {
            "id": "allow_tf_static_adv_sub_egress",
            "messages": ["liveliness_query", "declare_liveliness_subscriber"],
            "flows": ["egress"],
            "permission": "allow",
            "key_exprs": [f"{tf_static_base}/@adv/sub/**"],
        },
        {
            "id": "allow_tf_static_cache_ingress",
            "messages": ["declare_subscriber", "query"],
            "flows": ["ingress"],
            "permission": "allow",
            "key_exprs": [tf_static_base],
        },
        {
            "id": "allow_tf_static_adv_pub_ingress",
            "messages": [
                "declare_subscriber",
                "query",
                "liveliness_query",
                "declare_liveliness_subscriber",
            ],
            "flows": ["ingress"],
            "permission": "allow",
            "key_exprs": [f"{tf_static_base}/@adv/pub/**"],
        },
        {
            "id": "allow_tf_static_adv_sub_ingress",
            "messages": ["liveliness_token", "reply"],
            "flows": ["ingress"],
            "permission": "allow",
            "key_exprs": [f"{tf_static_base}/@adv/sub/**"],
        },
    ]


def _build_wan_liveliness_rules(robot_id: str, domain_id: int) -> list[dict]:
    lv_egress_keys = [f"@ros2_lv/{domain_id}/*/*/*/NN/*/%{robot_id}/*"]
    lv_egress_keys.extend(
        f"@ros2_lv/{domain_id}/*/*/*/MP/*/%{robot_id}/*/"
        f"{mangle_ros_name(f'/{robot_id}/{topic}')}/**"
        for topic in PUBLIC_TELEMETRY_TOPICS
    )
    lv_egress_keys.extend(
        f"@ros2_lv/{domain_id}/*/*/*/SS/*/%{robot_id}/*/"
        f"{mangle_ros_name(f'/{robot_id}/{srv}')}/**"
        for srv in PUBLIC_RPC_SERVICES
    )
    lv_ingress_keys = [
        f"@ros2_lv/{domain_id}/*/*/*/MS/*/*/*/"
        f"{mangle_ros_name(f'/{robot_id}/{topic}')}/**"
        for topic in PUBLIC_TELEMETRY_TOPICS
    ]
    lv_ingress_keys.extend(
        f"@ros2_lv/{domain_id}/*/*/*/SC/*/*/*/"
        f"{mangle_ros_name(f'/{robot_id}/{srv}')}/**"
        for srv in PUBLIC_RPC_SERVICES
    )
    return [
        {
            "id": "allow_lv_queries_wan",
            "messages": ["liveliness_query", "declare_liveliness_subscriber"],
            "flows": ["ingress", "egress"],
            "permission": "allow",
            "key_exprs": [f"@ros2_lv/{domain_id}/**"],
        },
        {
            "id": "allow_robot_lv_egress",
            "messages": ["liveliness_token", "reply"],
            "flows": ["egress"],
            "permission": "allow",
            "key_exprs": lv_egress_keys,
        },
        {
            "id": "allow_authorized_lv_ingress",
            "messages": ["liveliness_token", "reply"],
            "flows": ["ingress"],
            "permission": "allow",
            "key_exprs": lv_ingress_keys,
        },
    ]


def _build_wan_acl_rules(robot_id: str, domain_id: int) -> list[dict]:
    return [
        *_build_wan_liveliness_rules(robot_id, domain_id),
        *_build_wan_data_and_rpc_rules(robot_id, domain_id),
        *_build_wan_tf_static_rules(robot_id, domain_id),
    ]


def build_robot_router_config(
    robot_id: str,
    hub_endpoint: str,
    domain_id: int = 0,
    wan_iface: str = "eth0",
    local_port: int = 7447,
) -> dict:
    validate_robot_id(robot_id)
    validate_domain_id(domain_id)
    if not wan_iface or "/" in wan_iface:
        raise ValueError(f"Invalid wan_iface {wan_iface!r}")
    if not (1 <= local_port <= 65535):
        raise ValueError(f"Invalid local_port {local_port}")
    connect_endpoints = [hub_endpoint] if hub_endpoint else []

    lo_rule = {
        "id": "allow_all_lo",
        "messages": list(ALL_ZENOH_MESSAGES),
        "flows": ["ingress", "egress"],
        "permission": "allow",
        "key_exprs": ["**", "@ros2_lv/**", "**/@adv/**"],
    }
    wan_rules = _build_wan_acl_rules(robot_id, domain_id)

    cfg = _base_router_transport_config(
        listen_endpoint=f"tcp/127.0.0.1:{local_port}",
        connect_endpoints=connect_endpoints,
    )
    cfg["access_control"] = {
        "enabled": True,
        "default_permission": "deny",
        "rules": [lo_rule, *wan_rules],
        "subjects": [
            {"id": "local_lo", "interfaces": ["lo"]},
            {"id": "wan_uplink", "interfaces": [wan_iface]},
        ],
        "policies": [
            {
                "id": "policy_lo",
                "rules": ["allow_all_lo"],
                "subjects": ["local_lo"],
            },
            {
                "id": "policy_wan",
                "rules": [rule["id"] for rule in wan_rules],
                "subjects": ["wan_uplink"],
            },
        ],
    }
    return cfg


def _chunk_matches(pat_chunk: str, key_chunk: str) -> bool:
    if key_chunk == "**":
        return False
    if pat_chunk.startswith("@") or key_chunk.startswith("@"):
        if "*" in pat_chunk or "*" in key_chunk:
            return False
        return pat_chunk == key_chunk
    if pat_chunk == "*":
        return True
    if "*" in pat_chunk.replace("$*", ""):
        raise ValueError(
            f"Invalid Zenoh chunk pattern {pat_chunk!r}: bare '*' cannot mix with text; use '$*'"
        )
    regex = "^" + ".*".join(re.escape(part) for part in pat_chunk.split("$*")) + "$"
    return re.match(regex, key_chunk) is not None


def zenoh_key_matches(pattern: str, key: str) -> bool:
    if not pattern or not key or pattern.startswith("/") or key.startswith("/"):
        return False
    p_chunks = tuple(pattern.split("/"))
    k_chunks = tuple(key.split("/"))
    if any(c == "" for c in p_chunks) or any(c == "" for c in k_chunks):
        return False

    @cache
    def _match(pi: int, ki: int) -> bool:
        if pi == len(p_chunks) and ki == len(k_chunks):
            return True
        if pi == len(p_chunks):
            return False
        pc = p_chunks[pi]
        if pc == "**":
            if _match(pi + 1, ki):
                return True
            if ki < len(k_chunks) and not k_chunks[ki].startswith("@"):
                return _match(pi, ki + 1)
            return False
        if ki == len(k_chunks):
            return False
        return _chunk_matches(pc, k_chunks[ki]) and _match(pi + 1, ki + 1)

    return _match(0, 0)


def evaluate_acl(
    config: dict,
    interface: str,
    flow: str,
    message: str,
    key_expr: str,
) -> str:
    if flow not in ("ingress", "egress"):
        raise ValueError(f"Invalid flow {flow!r}")
    if message not in ALL_ZENOH_MESSAGES:
        raise ValueError(f"Invalid Zenoh message {message!r}")

    acl = config.get("access_control")
    if not acl or not acl.get("enabled", False):
        return "allow"

    rules_by_id = {rule["id"]: rule for rule in acl.get("rules", [])}
    matching_subjects = {
        subj["id"]
        for subj in acl.get("subjects", [])
        if interface in subj.get("interfaces", [])
    }

    applicable_rules: list[dict] = []
    for policy in acl.get("policies", []):
        if matching_subjects.intersection(policy.get("subjects", [])):
            for rule_id in policy.get("rules", []):
                applicable_rules.append(rules_by_id[rule_id])

    matched_permissions: set[str] = set()
    for rule in applicable_rules:
        if flow not in rule.get("flows", []):
            continue
        if message not in rule.get("messages", []):
            continue
        if any(zenoh_key_matches(pat, key_expr) for pat in rule.get("key_exprs", [])):
            matched_permissions.add(rule["permission"])

    if "deny" in matched_permissions:
        return "deny"
    if "allow" in matched_permissions:
        return "allow"
    return acl.get("default_permission", "deny")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=("robot", "hub"), default="robot")
    parser.add_argument("--robot-id", default="")
    parser.add_argument("--hub-endpoint", default="tcp/10.242.30.10:7447")
    parser.add_argument("--listen-endpoint", default="tcp/0.0.0.0:7447")
    parser.add_argument("--domain-id", type=int, default=0)
    parser.add_argument("--wan-iface", default="eth0")
    parser.add_argument("--hub-ifaces", default="lo,eth0")
    parser.add_argument("--local-port", type=int, default=7447)
    parser.add_argument("--out", required=True)
    args = parser.parse_args()

    if args.mode == "hub":
        ifaces = tuple(i.strip() for i in args.hub_ifaces.split(",") if i.strip())
        cfg = build_hub_router_config(
            listen_endpoint=args.listen_endpoint,
            domain_id=args.domain_id,
            hub_ifaces=ifaces,
        )
    else:
        if not args.robot_id:
            parser.error("--robot-id is required when --mode=robot")
        cfg = build_robot_router_config(
            robot_id=args.robot_id,
            hub_endpoint=args.hub_endpoint,
            domain_id=args.domain_id,
            wan_iface=args.wan_iface,
            local_port=args.local_port,
        )
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(cfg, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()

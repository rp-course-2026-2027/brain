import json
import os
from pathlib import Path


def parse_proc_net_dev(
    content: str, exclude_ifaces: tuple[str, ...] = ("lo",)
) -> tuple[int, int]:
    excluded = set(exclude_ifaces)
    rx_total = 0
    tx_total = 0
    for line in content.splitlines()[2:]:
        if ":" not in line:
            continue
        iface, rest = line.split(":", 1)
        iface = iface.strip()
        if not iface or iface in excluded:
            continue
        fields = rest.split()
        if len(fields) < 9:
            raise ValueError(f"Malformed /proc/net/dev interface row: {line!r}")
        rx_total += int(fields[0])
        tx_total += int(fields[8])
    return rx_total, tx_total


def read_external_net_bytes(
    proc_path: Path = Path("/proc/net/dev"),
    exclude_ifaces: tuple[str, ...] = ("lo",),
) -> tuple[int, int]:
    return parse_proc_net_dev(
        proc_path.read_text(encoding="utf-8"), exclude_ifaces=exclude_ifaces
    )


def compute_rate_kib_s(bytes_before: int, bytes_after: int, elapsed_s: float) -> float:
    if elapsed_s <= 0.0:
        raise ValueError(f"elapsed_s must be positive, got {elapsed_s}")
    delta = max(0, bytes_after - bytes_before)
    return round(delta / 1024.0 / elapsed_s, 2)


def atomic_write_json(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    tmp_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp_path, path)

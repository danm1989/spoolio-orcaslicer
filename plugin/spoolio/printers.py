# Spoolio - filament management for OrcaSlicer
# Copyright (c) 2026 Dan J Moore
# Licensed under the PolyForm Shield License 1.0.0, see LICENSE.

import re

from .core import cfg, cfg_edit, progress_settings, source, stats_settings

PRINTER_SLOTS = {"ams": 4, "ht": 1, "ext": 2}
KLIPPER_SLOTS = {"ext": 1, "mmu": 16, "tool": 8}
NET = ("klipper", "prusalink", "octoprint", "creality", "flashforge")
KEYLESS = ("klipper", "creality")
SERIALED = ("bambu", "flashforge")


def parse_printers(value: object) -> list[dict]:
    """Cleaned printers; a spool sits in at most one slot."""
    if not isinstance(value, list):
        return []
    seen: set[str] = set()
    printers = []
    for item in value[:8]:
        if not isinstance(item, dict):
            continue
        kl = item.get("type") in NET
        kinds = KLIPPER_SLOTS if kl else PRINTER_SLOTS
        units = []
        for unit in (item.get("units") if isinstance(item.get("units"), list) else [])[:8]:
            kind = unit.get("kind") if isinstance(unit, dict) else None
            if kind not in kinds or (kind in ("ext", "mmu", "tool") and any(u["kind"] == kind for u in units)):
                continue
            raw = unit.get("slots") if isinstance(unit.get("slots"), list) else []
            size = max(1, min(kinds[kind], len(raw))) if kl else kinds[kind]
            slots: list[str | None] = []
            for index in range(size):
                spool = str(raw[index])[:64] if index < len(raw) and raw[index] not in (None, "") else None
                if spool in seen:
                    spool = None
                if spool:
                    seen.add(spool)
                slots.append(spool)
            units.append({"kind": kind, "slots": slots})
        name = str(item.get("name") or "").strip()[:40] or "Printer"
        ip = str(item.get("ip") or "").strip()[:64]
        serial = re.sub(r"[^A-Za-z0-9]", "", str(item.get("serial") or ""))[:32]
        host = r"(https?://)?[A-Za-z0-9.\-]+(:\d{1,5})?" if kl else r"[A-Za-z0-9.\-]+"
        printers.append({"id": str(item.get("id") or f"p{len(printers) + 1}")[:32], "name": name, "units": units,
                         "ip": ip if re.fullmatch(host, ip) else "", "serial": serial if item.get("type") in SERIALED or not kl else "",
                         "type": item["type"] if kl else "bambu",
                         "user": str(item.get("user") or "").strip()[:32] if item.get("type") == "prusalink" else "",
                         "orca": str(item.get("orca") or "").strip()[:120] if kl else "",
                         **({"no_ext": True} if item.get("no_ext") else {})})
    return printers


def cfs(p: dict) -> bool:
    return p.get("type") == "creality" and any(u["kind"] == "mmu" for u in p.get("units", []))


def reports(p: dict) -> bool:
    """The printer itself says what each slot holds, so slices don't fill its slots."""
    return cfs(p) or p.get("type") == "flashforge"


def printer_by_id(pid: object) -> dict | None:
    return next((p for p in printers_cfg() if p["id"] == pid), None)


def printers_cfg() -> list[dict]:
    saved = cfg().get("printers")
    return parse_printers(saved.get(source())) if isinstance(saved, dict) else []


def save_printers(value: object) -> None:
    def put(s):
        saved = s.get("printers") if isinstance(s.get("printers"), dict) else {}
        saved[source()] = parse_printers(value)
        s["printers"] = saved
    cfg_edit(put)
    prune_codes()
    _local_sync()


def printer_state() -> dict:
    codes = read_codes()
    printers = [dict(p, has_code=bool(codes.get(_code_key(p["id"])))) for p in printers_cfg()]
    live = any(p["ip"] and (p["has_code"] or p["type"] in KEYLESS) for p in printers)
    return {"printers": printers, "live_ok": live, "usage": usage_state(), "progress": progress_settings(),
            "stats": stats_settings()}


from .live.bambu import _code_key, prune_codes, read_codes
from .live.links import _local_sync
from .usage import usage_state

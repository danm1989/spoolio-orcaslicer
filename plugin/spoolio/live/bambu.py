# Spoolio - filament management for OrcaSlicer
# Copyright (c) 2026 Dan J Moore
# Licensed under the PolyForm Shield License 1.0.0, see LICENSE.

import json
import os
import re
import socket
import struct
import threading
import time
from pathlib import Path

from ..core import (
    DATA_DIR,
    AuthError,
    _cfg_lock,
    _hex6,
    _int,
    _load,
    _read,
    _read_c,
    _save,
    log,
    source,
)

LOCAL_PORT = 8883


def _mqtt_len(size: int) -> bytes:
    out = bytearray()
    while True:
        digit, size = size % 128, size // 128
        out.append(digit | (128 if size else 0))
        if not size:
            return bytes(out)


def _mqtt_str(text: str) -> bytes:
    raw = text.encode("utf-8")
    return struct.pack("!H", len(raw)) + raw


def _mqtt_packet(first: int, body: bytes) -> bytes:
    return bytes([first]) + _mqtt_len(len(body)) + body


def _mqtt_connect(user: str, password: str) -> bytes:
    body = _mqtt_str("MQTT") + b"\x04\xc2" + struct.pack("!H", 60)
    body += _mqtt_str("spoolio-" + os.urandom(4).hex()) + _mqtt_str(user) + _mqtt_str(password)
    return _mqtt_packet(0x10, body)


def _mqtt_subscribe(topic: str, packet_id: int) -> bytes:
    return _mqtt_packet(0x82, struct.pack("!H", packet_id) + _mqtt_str(topic) + b"\x00")


def _mqtt_publish(topic: str, payload: str) -> bytes:
    return _mqtt_packet(0x30, _mqtt_str(topic) + payload.encode("utf-8"))


def _mqtt_exact(sock, size: int) -> bytes:
    data = b""
    deadline = time.monotonic() + 15
    while len(data) < size:
        try:
            chunk = sock.recv(size - len(data))
        except socket.timeout:
            if time.monotonic() > deadline:
                raise
            continue
        if not chunk:
            raise ConnectionError("The printer closed the connection")
        data += chunk
    return data


def _mqtt_read(sock) -> tuple[int, bytes] | None:
    """Next packet as (type byte, body), or None on timeout."""
    try:
        first = sock.recv(1)
    except socket.timeout:
        return None
    if not first:
        raise ConnectionError("The printer closed the connection")
    size, shift = 0, 0
    while True:
        digit = _mqtt_exact(sock, 1)[0]
        size += (digit & 127) << shift
        shift += 7
        if not digit & 128 or shift > 21:
            break
    return first[0], _mqtt_exact(sock, size) if size else b""


def live_apply(dev_id: str, name: str, doc: object, link: str = "") -> None:
    report = doc.get("print") if isinstance(doc, dict) else None
    if not isinstance(report, dict):
        return
    with _live_lock:
        state = _live["printers"].setdefault(dev_id, {"name": name, "units": {}, "ext": {}, "time": 0.0, "link": link})
        state["time"] = time.time()
        usage_heard(state)
        ams = report.get("ams")
        if isinstance(ams, dict) and "ams_exist_bits" in ams:
            try:
                state["exist"] = int(str(ams["ams_exist_bits"]), 16)
            except ValueError:
                pass
        for unit in (ams.get("ams") if isinstance(ams, dict) else None) or []:
            if not isinstance(unit, dict) or _int(unit.get("id")) < 0:
                continue
            slots = state["units"].setdefault(_int(unit["id"]), {})
            if unit.get("info"):
                try:
                    # The extruder this unit feeds; 14 means it isn't tied to one.
                    state.setdefault("feeds", {})[_int(unit["id"])] = int(str(unit["info"]), 16) >> 8 & 15
                except ValueError:
                    pass
            for tray in unit.get("tray") or []:
                if not isinstance(tray, dict) or _int(tray.get("id")) < 0:
                    continue
                if set(tray) <= {"id"}:
                    slots.pop(_int(tray["id"]), None)
                else:
                    slots.setdefault(_int(tray["id"]), {}).update(tray)
        ext = report.get("vt_tray")
        if isinstance(ext, dict):
            if set(ext) <= {"id"}:
                state["ext"].clear()
            else:
                state["ext"].update(ext)
        vir = report.get("vir_slot")
        for tray in vir if isinstance(vir, list) else []:
            # Newer printers list their external spool holders here: 255 right or only, 254 left.
            i = _int(tray.get("id")) if isinstance(tray, dict) else -1
            if i in (254, 255):
                holder = state.setdefault("vir", {}).setdefault(i, {})
                holder.clear() if set(tray) <= {"id"} else holder.update(tray)
        job = {k: report[k] for k in ("gcode_state", "mc_percent", "subtask_name", "gcode_file") + JOB_KEYS
               if k in report}
        prog = state.setdefault("prog", {})
        was = str(prog.get("gcode_state") or "").upper()
        prog.update({k: report[k] for k in PROG_KEYS if k in report})
        if isinstance(ams, dict) and "tray_now" in ams:
            prog["tray_now"] = ams["tray_now"]
        dev = report.get("device")
        ex = dev.get("extruder") if isinstance(dev, dict) else None
        if isinstance(ex, dict):
            if "state" in ex:
                prog["ex_now"] = (_int(ex["state"], 0) >> 4) & 0xF
            if len(ex.get("info") or []) > 1:
                prog["dual"] = True
            for e in ex.get("info") or []:
                if isinstance(e, dict) and "snow" in e:
                    prog.setdefault("snow", {})[_int(e.get("id"), 0)] = _int(e["snow"])
        key = tray_key(prog)
        if key != prog.get("key"):
            prog["key"] = key
            log.info("Active tray: %s (tray_now %s, extruder %s, snow %s)", key, prog.get("tray_now"),
                     prog.get("ex_now"), prog.get("snow"))
        state.setdefault("job", {}).update(job)
        events = _note_tray(dev_id, state)
        if "gcode_state" in report:
            gs = str(report["gcode_state"]).upper()
            if gs in ("FINISH", "FAILED"):
                if was in LIVE_STATES:
                    prog["end"] = time.time()
            else:
                prog.pop("end", None)
        if job:
            events += usage_track(dev_id, state, "gcode_state" in report)
    for event in events:
        usage_event(*event)


def _live_tray(slot: int, tray: dict) -> dict:
    kind = str(tray.get("tray_type") or "").strip()
    colour = _hex6(tray.get("tray_color"))
    remain = tray.get("remain")
    uid = str(tray.get("tray_uuid") or tray.get("tag_uid") or "")
    return {
        "slot": slot,
        "empty": not kind and not colour,
        "type": kind,
        "name": str(tray.get("tray_sub_brands") or kind).strip(),
        "colour": colour,
        "remain": remain if isinstance(remain, (int, float)) and 0 <= remain <= 100 else None,
        "rfid": bool(uid.strip("0")),
    }


PROG_KEYS = ("gcode_state", "mc_percent", "mc_remaining_time", "layer_num", "total_layer_num",
             "subtask_name", "gcode_file", "stg_cur", "gcode_start_time", "mapping")
STAGES = {
    1: "Auto Bed Levelling", 2: "Heating Bed", 3: "Sweeping XY Mech Mode", 4: "Changing Filament",
    5: "Paused", 6: "Paused: Filament Runout", 7: "Heating Nozzle", 8: "Calibrating Extrusion",
    9: "Scanning Bed Surface", 10: "Inspecting First Layer", 11: "Identifying Build Plate",
    12: "Calibrating Micro Lidar", 13: "Homing Toolhead", 14: "Cleaning Nozzle Tip",
    15: "Checking Extruder Temperature", 16: "Paused by User", 17: "Paused: Front Cover Removed",
    18: "Calibrating Micro Lidar", 19: "Calibrating Extrusion Flow", 20: "Paused: Nozzle Temperature Fault",
    21: "Paused: Bed Temperature Fault", 22: "Unloading Filament", 23: "Paused: Skipped Step",
    24: "Loading Filament", 25: "Calibrating Motor Noise", 26: "Paused: AMS Lost",
    27: "Paused: Heat Break Fan", 28: "Paused: Chamber Temperature Fault", 29: "Cooling Chamber",
    30: "Paused by G-code", 31: "Motor Noise Showoff", 32: "Paused: Nozzle Covered",
    33: "Paused: Cutter Error", 34: "Paused: First Layer Error", 35: "Paused: Nozzle Clog",
}


def tray_key(p: dict) -> int:
    """Printer tray number feeding now: AMS unit*4+slot, AMS HT unit id, 254 external, -1 none.

    H2 printers report it per extruder as snow = ams_id << 8 | slot; others only have tray_now.
    On a two-nozzle printer 254 is the left external spool and 255 the right one.
    """
    snow = p.get("snow") or {}
    if snow:
        n = snow.get(p.get("ex_now", 0), snow[min(snow)] if len(snow) == 1 else -1)
        unit, slot = n >> 8, n & 0xFF
        if n < 0 or slot == 255:
            return -1
        if unit >= 254:
            return 255 if unit == 255 and p.get("dual") else 254
        return unit if unit >= 128 else unit * 4 + slot
    t = _int(p.get("tray_now"))
    return t if 0 <= t <= 254 else -1


def _live_prog(state: dict) -> dict | None:
    p = state.get("prog") or {}
    gs = str(p.get("gcode_state") or "").upper()
    if not gs:
        return None
    def num(key: str) -> int | None:
        value = _int(p.get(key))
        return value if value >= 0 else None

    tray = None
    t = tray_key(p)
    if state.get("kind") == "net":
        g, k = _int(p.get("gate")), _int(p.get("tool"))
        tray = {"unit": "ext", "slot": 0} if p.get("src") == "ext" else \
            {"unit": "mmu", "slot": g} if g >= 0 else {"unit": "tool", "slot": k} if k >= 0 else None
    elif 0 <= t < 128:
        tray = {"unit": t // 4, "slot": t % 4}
    elif 128 <= t < 254:
        tray = {"unit": t, "slot": 0}
    elif t >= 254:
        tray = {"unit": "ext", "slot": int(t == 254 and bool(p.get("dual")))}
    name = str(p.get("subtask_name") or "").strip() or Path(str(p.get("gcode_file") or "")).name
    start, end = num("gcode_start_time"), p.get("end")
    return {"state": gs, "pct": num("mc_percent"), "left": num("mc_remaining_time"), "layer": num("layer_num"),
            "layers": num("total_layer_num"), "name": name[:80],
            "stage": p.get("stage") if state.get("kind") == "net" else STAGES.get(_int(p.get("stg_cur"))),
            "tray": tray, "took": round((end - start) / 60) if end and start and end > start else None,
            "end": end}


def live_snapshot() -> dict:
    with _live_lock:
        printers = []
        for dev_id, state in _live["printers"].items():
            if state.get("kind") == "net":
                gates = state.get("gates")
                units = [{"id": "mmu", "kind": "mmu", "trays": [dict(_live_tray(i, g), spool_id=g["spool_id"],
                                                                     empty=g["empty"] and not g["spool_id"])
                                                                for i, g in enumerate(gates)]}] if gates else []
                if state.get("cfs"):
                    units.append({"id": "cfs", "kind": "cfs", "trays": [dict(_live_tray(i, g), empty=g["empty"])
                                                                        for i, g in enumerate(state["cfs"])]})
                printers.append({"id": dev_id, "link": state.get("link", ""), "name": state["name"], "kind": "net",
                                 "age": round(time.time() - state["time"]), "units": units,
                                 "ext": [_live_tray(0, state["holder"])] if state.get("holder") is not None else None,
                                 "active_spool": state.get("active"), "books": bool(state.get("books")),
                                 "job": _live_prog(state)})
                continue
            units = []
            for unit_id in sorted(state["units"]):
                slots = state["units"][unit_id]
                size = 1 if unit_id >= 128 else 4
                units.append({"id": unit_id, "kind": "ht" if unit_id >= 128 else "ams",
                              "trays": [_live_tray(i, slots.get(i, {})) for i in range(size)]})
            holders = ext_spools(state)
            shown = [h for h in holders if h[1] in (None, h[2])]
            if len(holders) == 2 and holders[0][2] == holders[1][2]:
                # One box for two holders reports the one feeding, else with an AMS on both, one filled in.
                now = tray_key(state.get("prog") or {})
                shown = [h for h in holders if h[0] == now] \
                    or not free_sides(state) and [h for h in holders if h[4].get("tray_type")] or shown
            ext = [_live_tray(h[2], h[4]) for h in shown[:2]]
            printers.append({"id": dev_id, "link": state.get("link", ""), "name": state["name"], "age": round(time.time() - state["time"]),
                             "units": units, "ext": ext, "job": _live_prog(state)})
        return {"links": dict(_live["links"]), "printers": printers}


CODES_FILE = DATA_DIR / "printer_codes.json"


def _code_key(pid: str) -> str:
    return f"{source()}:{pid}"


def read_codes(rd=None) -> dict:
    data = _load(CODES_FILE, {}, rd or _read_c)
    return {str(k): str(v) for k, v in data.items()} if isinstance(data, dict) else {}


def write_codes(codes: dict) -> None:
    _save(CODES_FILE, codes, True)


def save_printer_code(pid: object, code: object) -> None:
    """Store a printer access code privately; never sent back to the page."""
    pid = str(pid or "")[:32]
    if pid not in {p["id"] for p in printers_cfg()}:
        return
    code = re.sub(r"\s", "", str(code or ""))[:64]
    with _cfg_lock:
        codes = read_codes(_read)
        if code:
            codes[_code_key(pid)] = code
        else:
            codes.pop(_code_key(pid), None)
        write_codes(codes)


def prune_codes() -> None:
    mine = {_code_key(p["id"]) for p in printers_cfg() if p.get("ip")}
    with _cfg_lock:
        try:
            codes = read_codes(_read)
        except OSError:
            log.exception("Printer codes not tidied, as they couldn't be read")
            return
        kept = {k: v for k, v in codes.items() if not k.startswith(f"{source()}:") or k in mine}
        if kept != codes:
            write_codes(kept)


PUSHALL = '{"pushing": {"sequence_id": "0", "command": "pushall"}}'


def _mqtt_run(sock, user: str, password: str, topics: list[str], push: list[tuple[str, str]], on_report, keep) -> None:
    sock.settimeout(5)
    sock.sendall(_mqtt_connect(user, password))
    packet = _mqtt_read(sock)
    if not packet or packet[0] >> 4 != 2 or len(packet[1]) < 2:
        raise ConnectionError("The printer didn't accept the live connection")
    if packet[1][1] in (4, 5):
        raise AuthError("Wrong access code")
    if packet[1][1] != 0:
        raise ConnectionError("The live connection was refused")
    for number, topic in enumerate(topics, 1):
        sock.sendall(_mqtt_subscribe(topic, number))
    for topic, payload in push:
        sock.sendall(_mqtt_publish(topic, payload))
    ping = heard = mark = time.monotonic()
    wall = time.time()
    while keep():
        packet = _mqtt_read(sock)
        now, clock = time.monotonic(), time.time()
        if (clock - wall) - (now - mark) > LIVE_JUMP:
            raise ConnectionError("The computer woke from sleep")
        mark, wall = now, clock
        if packet:
            heard = now
        elif now - heard > LIVE_DEAD:
            raise ConnectionError("The printer stopped answering")
        if packet and packet[0] >> 4 == 9 and 128 in packet[1][2:]:
            raise TopicError("The printer refused the status topic")
        if packet and packet[0] >> 4 == 3:
            body = packet[1]
            size = struct.unpack("!H", body[:2])[0]
            topic = body[2:2 + size].decode("utf-8", "replace")
            dev_id = topic.split("/")[1] if topic.count("/") >= 2 else ""
            try:
                doc = json.loads(body[2 + size:])
            except ValueError:
                continue
            for reply_topic, payload in on_report(dev_id, doc) or []:
                sock.sendall(_mqtt_publish(reply_topic, payload))
        if time.monotonic() - ping > LIVE_PING:
            sock.sendall(b"\xc0\x00")
            ping = time.monotonic()


def _local_session(pid: str, link: dict, stop: threading.Event) -> None:
    context = _tls()
    with socket.create_connection((link["ip"], LOCAL_PORT), timeout=8) as raw:
        with context.wrap_socket(raw, server_hostname=link["ip"]) as sock:
            serial = link["serial"]
            if not serial:
                try:
                    serial = _cert_serial(sock)
                except (OSError, ValueError):
                    serial = ""
                log.info("Printer serial %s", "read from its certificate" if serial else "not found, listening for any")
            topics = [f"device/{serial or '+'}/report"]
            push = [(f"device/{serial}/request", PUSHALL)] if serial else []
            asked: set[str] = set()

            def on_report(dev_id: str, doc: object):
                _live["links"][pid] = "live"
                live_apply(pid, link["name"], doc, link=pid)
                if not serial and dev_id and dev_id not in asked:
                    asked.add(dev_id)
                    return [(f"device/{dev_id}/request", PUSHALL)]
                return None

            _live["links"][pid] = "waiting"
            with _live_lock:
                if pid in _live["printers"]:
                    _live["printers"][pid]["fresh"] = True
            log.info("Live link to a printer on the local network connected")
            _mqtt_run(sock, "bblp", link["code"], topics, push, on_report,
                      lambda: _live_active() and not stop.is_set())


def _where(unit_id: int, slot: int) -> str:
    if unit_id == 254:
        return "External Spool"
    if unit_id >= 128:
        return f"AMS HT {unit_id - 127}"
    return f"AMS {unit_id + 1} · Slot {slot + 1}"


from ..printers import printers_cfg
from ..usage import (
    JOB_KEYS,
    _note_tray,
    ext_spools,
    free_sides,
    usage_event,
    usage_heard,
    usage_track,
)
from .common import (
    LIVE_DEAD,
    LIVE_JUMP,
    LIVE_PING,
    LIVE_STATES,
    TopicError,
    _cert_serial,
    _live,
    _live_active,
    _live_lock,
    _tls,
)

# Spoolio - filament management for OrcaSlicer
# Copyright (c) 2026 Dan J Moore
# Licensed under the PolyForm Shield License 1.0.0, see LICENSE.

import base64
import hashlib
import json
import os
import re
import socket
import struct
import threading
import time
from pathlib import Path

from ..core import TIMEOUT, _fnum, _hex6, log

CR_PORT = 9999
CR_BEAT = 6.0
CR_SILENT = 30.0
CR_BOX = 20.0
CR_MAX = 16 * 1024 * 1024
CR_MODELS = {"F008": "K2 Plus", "F012": "K2 Pro", "F016": "K2 SE", "F021": "K2", "F022": "SPARKX i7",
             "F001": "Ender-3 V3", "F002": "Ender-3 V3 Plus", "F005": "Ender-3 V3 KE", "F018": "Hi"}


class CrSocket:
    """A small WebSocket client for the port Creality Print uses (plain ws, text frames)."""

    def __init__(self, host: str, timeout: float = TIMEOUT):
        h = re.sub(r"^\w+://", "", host.strip()).split("/")[0]
        h = re.sub(r":\d+$", "", h)
        self.buf = b""
        self.sock = socket.create_connection((h, CR_PORT), timeout=timeout)
        try:
            key = base64.b64encode(os.urandom(16)).decode()
            self.sock.sendall((f"GET / HTTP/1.1\r\nHost: {h}:{CR_PORT}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                               f"Sec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n").encode())
            while b"\r\n\r\n" not in self.buf:
                self._more()
                if len(self.buf) > 65536:
                    raise ValueError("Not a WebSocket reply")
            head, self.buf = self.buf.split(b"\r\n\r\n", 1)
            want = base64.b64encode(hashlib.sha1((key + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11").encode()).digest())
            lines = head.split(b"\r\n")
            if b" 101" not in lines[0] or not any(x.lower().startswith(b"sec-websocket-accept:") and
                                                   x.split(b":", 1)[1].strip() == want for x in lines[1:]):
                raise ValueError("Not a Creality printer")
        except BaseException:
            self.sock.close()
            raise

    def _more(self) -> None:
        chunk = self.sock.recv(65536)
        if not chunk:
            raise OSError("The printer closed the connection")
        self.buf += chunk

    def _need(self, n: int) -> None:
        while len(self.buf) < n:
            self._more()

    def send(self, text: str | bytes, op: int = 1) -> None:
        data = text.encode("utf-8") if isinstance(text, str) else text
        n = len(data)
        head = bytes([0x80 | op]) + (bytes([0x80 | n]) if n < 126 else
                                     bytes([0xFE]) + struct.pack(">H", n) if n < 65536 else
                                     bytes([0xFF]) + struct.pack(">Q", n))
        mask = os.urandom(4)
        self.sock.sendall(head + mask + bytes(b ^ mask[i % 4] for i, b in enumerate(data)))

    def recv(self, wait: float) -> str | None:
        """The next text message, or None when none comes within wait seconds."""
        end = time.monotonic() + wait
        parts: list[bytes] = []
        while True:
            self.sock.settimeout(max(0.05, end - time.monotonic()))
            try:
                self._need(2)
                op, n = self.buf[0] & 0x0F, self.buf[1] & 0x7F
                at = 2 + (2 if n == 126 else 8 if n == 127 else 0)
                self._need(at)
                if n == 126:
                    n = struct.unpack(">H", self.buf[2:4])[0]
                elif n == 127:
                    n = struct.unpack(">Q", self.buf[2:10])[0]
                masked = self.buf[1] & 0x80
                if n > CR_MAX:
                    raise ValueError("Message too large")
                self._need(at + (4 if masked else 0) + n)
            except (socket.timeout, TimeoutError):
                return None
            fin = self.buf[0] & 0x80
            if masked:
                key, at = self.buf[at:at + 4], at + 4
                data = bytes(b ^ key[i % 4] for i, b in enumerate(self.buf[at:at + n]))
            else:
                data = self.buf[at:at + n]
            self.buf = self.buf[at + n:]
            if op == 8:
                raise OSError("The printer closed the connection")
            if op == 9:
                self.send(data, 10)
            elif op in (0, 1, 2):
                parts.append(data)
                if sum(len(p) for p in parts) > CR_MAX:
                    raise ValueError("Message too large")
                if fin:
                    return b"".join(parts).decode("utf-8", "replace")
            if time.monotonic() > end and not parts:
                return None

    def close(self) -> None:
        try:
            self.sock.sendall(bytes([0x88, 0x80]) + os.urandom(4))
        except OSError:
            pass
        self.sock.close()


def cr_read(ws: CrSocket, d: dict, wait: float) -> dict | None:
    """Read one message into d; answers heartbeats. Returns the message, or None."""
    msg = ws.recv(wait)
    if msg is None or msg.strip() == "ok":
        return None
    try:
        doc = json.loads(msg)
    except ValueError:
        return None
    if not isinstance(doc, dict):
        return None
    if doc.get("ModeCode") == "heart_beat":
        ws.send("ok")
        return None
    d.update({k: v for k, v in doc.items() if k not in ("retGcodeFileInfo2", "retGcodeFileInfo")})
    return doc


def cr_slots(d: dict) -> list[dict]:
    """The CFS slots, four per box, in the order the printer numbers them (1A, 1B ...)."""
    info = d.get("boxsInfo") if isinstance(d.get("boxsInfo"), dict) else {}
    boxes = [b for b in info.get("materialBoxs") or [] if isinstance(b, dict)
             and _fnum(b.get("type")) == 0 and _fnum(b.get("state")) == 1]
    slots = []
    for box in sorted(boxes, key=lambda b: _fnum(b.get("id")) or 0):
        mats = {int(_fnum(m.get("id")) or 0): m for m in box.get("materials") or [] if isinstance(m, dict)}
        for i in range(4):
            m = mats.get(i) or {}
            col = str(m.get("color") or "").lstrip("#")
            col = _hex6(col[1:] if len(col) == 7 else col)
            kind = str(m.get("type") or "").strip()
            full = (_fnum(m.get("state")) or 0) != 0 and bool(kind or col)
            slots.append({"tray_type": kind if full else "", "tray_color": col if full else "",
                          "tray_sub_brands": str(m.get("name") or "").strip() if full else "",
                          "vendor": str(m.get("vendor") or "").strip() if full else "", "empty": not full,
                          "on": full and _fnum(m.get("selected")) == 1})
    return slots


def cr_holder(d: dict) -> dict | None:
    """The external spool holder, which the printer lists as a box of type 1."""
    info = d.get("boxsInfo") if isinstance(d.get("boxsInfo"), dict) else {}
    box = next((b for b in info.get("materialBoxs") or [] if isinstance(b, dict) and _fnum(b.get("type")) == 1), None)
    if box is None:
        return None
    m = next((m for m in box.get("materials") or [] if isinstance(m, dict)), {})
    col = str(m.get("color") or "").lstrip("#")
    col = _hex6(col[1:] if len(col) == 7 else col)
    kind = str(m.get("type") or "").strip()
    full = (_fnum(m.get("state")) or 0) != 0 and bool(kind or col)
    return {"tray_type": kind if full else "", "tray_color": col if full else "",
            "tray_sub_brands": str(m.get("name") or "").strip() if full else "",
            "on": _fnum(m.get("selected")) == 1}


def cfs_name(i: int) -> str:
    return f"{i // 4 + 1}{'ABCD'[i % 4]}"


def cr_state(d: dict, last: str) -> str:
    """The printer's state number as the state names other printers use."""
    st = _fnum(d.get("state"))
    pct = _fnum(d.get("printProgress") if d.get("printProgress") is not None else d.get("dProgress")) or 0
    left = _fnum(d.get("printLeftTime")) or 0
    test = _fnum(d.get("withSelfTest")) or 0
    if not d.get("printFileName"):
        return "IDLE"
    if st in (1, 5) and not (pct >= 100 and left <= 0):
        return "PAUSE" if st == 5 else "PREPARE" if 1 <= test <= 99 else "RUNNING"
    if pct >= 100 or st == 2:
        return "FINISH"
    if st == 4:
        return "FAILED"
    if st == 9:
        return "PREPARE"
    # 0 and 7 also come mid-print and while a stop finishes, so they keep what the printer last said.
    if not last and pct > 0:
        return ""
    return last if last in LIVE_STATES or (pct > 0 and last != "IDLE") else "IDLE"


def cr_apply(pid: str, link: dict, d: dict, run: dict) -> None:
    gs = cr_state(d, run.get("gs", ""))
    if not gs:
        # Just connected to a printer that could be mid-print: wait until it says.
        return
    run["gs"] = gs
    file = str(d.get("printFileName") or "")
    pct = max(0, min(100, round(_fnum(d.get("printProgress") if d.get("printProgress") is not None
                                        else d.get("dProgress")) or 0)))
    slots = cr_slots(d)
    on = next((i for i, s in enumerate(slots) if s["on"]), -1)
    layer, layers = _fnum(d.get("layer")), _fnum(d.get("TotalLayer"))
    # Without a CFS the toolhead's own spool is the external one.
    holder = cr_holder(d) if slots else None
    ext = bool(holder) and holder.pop("on")
    # No job id: the printer has none, so a print is known by its file.
    net_put(pid, link, gs, pct, Path(file).stem, file, _fnum(d.get("printLeftTime")), "",
            layer=int(layer) if layer else None, layers=int(layers) if layers else None,
            tool=0 if on < 0 else -1, gate=on, cfs=slots, holder=holder,
            src="ext" if ext else "mms" if on >= 0 else None)


def cr_session(pid: str, link: dict, stop: threading.Event) -> None:
    ws = CrSocket(link["ip"])
    try:
        log.info("Live link to a Creality printer connected")
        d: dict = {}
        run: dict = {}
        heard = beat = box = put = time.monotonic()
        box -= CR_BOX
        while _live_active() and not stop.is_set():
            got = cr_read(ws, d, 1.0) is not None
            now = time.monotonic()
            if got:
                heard = now
            elif now - heard > CR_SILENT:
                raise OSError("The printer stopped sending")
            if now - beat > CR_BEAT:
                beat = now
                ws.send(json.dumps({"ModeCode": "heart_beat", "msg": time.strftime("%Y-%m-%dT%H:%M:%S")}))
            if _fnum(d.get("cfsConnect")) == 1 and now - box > CR_BOX:
                box = now
                ws.send(json.dumps({"method": "get", "params": {"boxsInfo": 1}}))
            if d and (now - put >= _net_gap(pid) or got and cr_state(d, run.get("gs", "")) != run.get("gs")):
                put = now
                _live["links"][pid] = "live"
                cr_apply(pid, link, d, run)
    finally:
        ws.close()


def cr_items(entry: dict) -> list[dict] | None:
    """Grams per filament from the printer's file list; None when it has none or can't be split."""
    weights = [float(x) for x in re.findall(r"\d+(?:\.\d+)?", str(entry.get("filamentWeight") or ""))]
    colours = re.findall(r"#?([0-9A-Fa-f]{6})\b", str(entry.get("materialColors") or ""))
    types = [x.strip() for x in re.split(r"[,;]", str(entry.get("material") or "")) if x.strip()]
    if not weights or (len(weights) == 1 and len(colours) > 1):
        return None
    rows = []
    for i, grams in enumerate(weights):
        if grams > 0:
            rows.append({"n": i + 1, "grams": round(grams, 2), "preset": "",
                         "colour": colours[i].upper() if i < len(colours) else "",
                         "material": types[i] if i < len(types) else types[0] if len(types) == 1 else ""})
    return rows or None


def cr_fetch_job(link: dict, job: dict) -> list[dict] | None:
    file = job.get("file") or ""
    if not file:
        return None
    ws = CrSocket(link["ip"])
    try:
        ws.send(json.dumps({"method": "get", "params": {"reqGcodeFile": 1}}))
        end = time.monotonic() + 10
        while time.monotonic() < end:
            doc = cr_read(ws, {}, end - time.monotonic())
            if doc and isinstance(doc.get("retGcodeFileInfo2"), list):
                files = [e for e in doc["retGcodeFileInfo2"] if isinstance(e, dict)]
                base = file.rsplit("/", 1)[-1]
                entry = next((e for e in files if e.get("path") == file), None) or \
                    next((e for e in files if e.get("name") == base), None)
                if entry is None:
                    log.info("The printer lists no details for %s", base)
                    return None
                return cr_items(entry)
    finally:
        ws.close()
    return None


def cr_test(host: str, code: str, user: str = "") -> dict:
    try:
        ws = CrSocket(host)
    except (OSError, ValueError) as exc:
        return {"ok": False, "text": f"Can't reach a Creality printer at {host} on port {CR_PORT} ({exc})"}
    d: dict = {}
    try:
        ws.send(json.dumps({"method": "get", "params": {"boxsInfo": 1}}))
        end = time.monotonic() + 4
        while time.monotonic() < end and not ("model" in d and "boxsInfo" in d):
            cr_read(ws, d, end - time.monotonic())
    except (OSError, ValueError):
        pass
    finally:
        ws.close()
    if not d:
        return {"ok": False, "text": "The printer didn't answer. Is it a Creality K1 or K2 on stock firmware?"}
    model = str(d.get("model") or "").strip()
    name = CR_MODELS.get(model, model.replace("CR-", "")) or "Creality printer"
    ver = re.search(r"SW Ver:\s*([\w.\-]+)", str(d.get("modelVersion") or ""))
    slots = cr_slots(d)
    cfs = f"CFS, {len(slots)} slots" if slots else "No CFS"
    return {"ok": True, "text": " · ".join(x for x in (name, f"Firmware {ver.group(1)}" if ver else "", cfs) if x),
            "cfs": len(slots)}


from .common import LIVE_STATES, _live, _live_active, _net_gap, net_put

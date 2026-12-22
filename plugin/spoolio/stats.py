# Spoolio - filament management for OrcaSlicer
# Copyright (c) 2026 Dan J Moore
# Licensed under the PolyForm Shield License 1.0.0, see LICENSE.

import time

from .core import (
    DATA_DIR,
    _hex6,
    _load,
    _read,
    _read_c,
    _save,
    cfg,
    is_cal,
    parse_low,
    stats_settings,
)

HISTORY_FILE = DATA_DIR / "history.json"
PERIODS = {"30": 30, "90": 90, "year": 0, "all": -1}


def hist_load(rd=_read) -> list[dict]:
    data = _load(HISTORY_FILE, [], rd)
    return [e for e in data if isinstance(e, dict)] if isinstance(data, list) else []


def _hex(sp: dict) -> str:
    f = sp.get("filament") or {}
    cs = [c for c in (_hex6(x) for x in str(f.get("multi_color_hexes") or "").split(",")) if c]
    return (cs[0] if len(cs) > 1 else _hex6(f.get("color_hex"))) or ""


def _cost(sp: dict, grams: float) -> float | None:
    f = sp.get("filament") or {}
    price = sp.get("price") if isinstance(sp.get("price"), (int, float)) else f.get("price")
    wt = sp.get("initial_weight") or f.get("weight")
    if not isinstance(price, (int, float)) or not isinstance(wt, (int, float)) or wt <= 0:
        return None
    return round(price / wt * grams, 4)


def hist_note(entry: dict, by_id: dict) -> None:
    """Keep the uncapped history in step with a print's booked rows. Holds _usage_lock."""
    hist = hist_load()
    old = next((e for e in hist if e.get("id") == entry["id"]), None)
    prev = {r.get("spool"): r for r in (old or {}).get("rows") or []}
    rows = []
    nb = bool(entry.get("nb"))
    for row in entry["rows"]:
        if row["state"] != "booked" and not nb:
            continue
        sp, p = by_id.get(row["spool"]), prev.get(row["spool"]) or {}
        if sp:
            f = sp.get("filament") or {}
            p = {"label": row.get("label") or _spool_label(sp), "material": f.get("material") or row.get("material") or "",
                 "colour": _hex(sp) or _hex6(row.get("colour")), "cost": _cost(sp, row["grams"])}
        rows.append({"spool": row["spool"], "grams": row["grams"],
                     "label": p.get("label") or row.get("label") or row.get("preset") or "",
                     "material": p.get("material") or row.get("material") or "",
                     "colour": p.get("colour") or _hex6(row.get("colour")), "cost": p.get("cost"),
                     **{k: row[k] for k in ("ws", "wp") if isinstance(row.get(k), (int, float))}})
    hist = [e for e in hist if e.get("id") != entry["id"]]
    if rows:
        hist.append({"id": entry["id"], "time": entry.get("time") or time.time(), "name": entry.get("name") or "",
                     "printer": entry.get("printer") or "", "result": entry.get("result") or "",
                     "pct": entry.get("pct"), "rows": rows, **({"cal": True} if entry.get("cal") else {}),
                     **({"nb": True} if nb else {})})
        hist.sort(key=lambda e: e.get("time") or 0)
    elif old is None:
        return
    _save(HISTORY_FILE, hist)


def spool_stats() -> dict:
    """Per spool, from the print history: counts, recent use, waste split, last print mix and spools used alongside."""
    with _usage_lock:
        hist = hist_load(_read_c)
    out: dict = {}
    now = time.time()
    for e in sorted(hist, key=lambda x: x.get("time") or 0):
        rows = [r for r in e.get("rows") or [] if r.get("spool") is not None and isinstance(r.get("grams"), (int, float))]
        t = e.get("time") or 0
        cal = bool(e.get("cal")) or is_cal(e.get("name") or "")
        for r in rows:
            o = out.setdefault(str(r["spool"]), {"n": 0, "ok": 0, "w7": 0, "g": 0.0, "r30": 0.0, "pr": {}, "last": None,
                                                 "pts": [], "wst": [0.0, 0.0, 0.0, 0.0], "mix": [], "co": {}})
            g = r["grams"]
            o["n"] += 1
            o["ok"] += e.get("result") == "finished"
            o["g"] += g
            if t >= now - 7 * 86400:
                o["w7"] += 1
            if t >= now - 30 * 86400:
                o["r30"] += g
            if t >= now - 60 * 86400:
                o["pts"].append([int(t), round(g, 1)])
            if cal:
                o["wst"][3] += g
            elif "ws" in r:
                o["wst"][1] += g * r["ws"]
                o["wst"][2] += g * r["wp"]
                o["wst"][0] += g * (1 - r["ws"] - r["wp"])
            if e.get("printer"):
                o["pr"][e["printer"]] = o["pr"].get(e["printer"], 0) + 1
            for x in rows:
                if x["spool"] != r["spool"]:
                    k = str(x["spool"])
                    o["co"][k] = [o["co"].get(k, [0])[0] + 1, x.get("colour") or ""]
            o["last"] = {"t": t, "name": e.get("name") or "", "printer": e.get("printer") or "",
                         "res": e.get("result") or "", "pct": e.get("pct"), "g": round(g, 1)}
            o["mix"] = [{"sp": x["spool"], "c": x.get("colour") or "", "g": round(x["grams"], 1), "l": x.get("label") or ""}
                        for x in rows]
    for o in out.values():
        o["g"], o["r30"] = round(o["g"], 1), round(o["r30"], 1)
        o["wst"] = [round(v, 1) for v in o["wst"]]
        o["co"] = [[k, v[1]] for k, v in sorted(o["co"].items(), key=lambda kv: -kv[1][0])[:3]]
        o["pts"] = o["pts"][-120:]
    return out


def cur_sign() -> str:
    st = stats_settings()
    url = cfg()["spoolman_url"]
    code = (spoolman_currency(url) if url else "EUR") if st["cur"] == "spoolman" else st["cur"].upper()
    return CUR_SIGNS.get(code, code + " ")


def _hkey(r: dict) -> object:
    return r["spool"] if r.get("spool") is not None else "?" + (r.get("label") or r.get("material") or "")


def stats_data(period: object) -> dict:
    st = stats_settings()
    url = cfg()["spoolman_url"]
    code = spoolman_currency(url) if st["cur"] == "spoolman" and url else st["cur"].upper()
    if st["cur"] == "spoolman" and not url:
        code = "EUR"
    with _usage_lock:
        hist = hist_load(_read_c)
    now = time.time()
    lt = time.localtime(now)
    days = PERIODS.get(str(period), 30)
    if days > 0:
        start = now - days * 86400
    elif days == 0:
        start = time.mktime((lt.tm_year, 1, 1, 0, 0, 0, 0, 0, -1))
    else:
        start = 0.0
    sel = [e for e in hist if (e.get("time") or 0) >= start]
    total = sum(r["grams"] for e in sel for r in e["rows"])
    costs = [r["cost"] for e in sel for r in e["rows"] if isinstance(r.get("cost"), (int, float))]
    mats: dict = {}
    top: dict = {}
    for e in sel:
        for r in e["rows"]:
            m = (r.get("material") or "Other").strip() or "Other"
            mats[m] = mats.get(m, 0) + r["grams"]
            t = top.setdefault(_hkey(r), {"label": r["label"], "colour": r["colour"], "g": 0})
            t["g"] += r["grams"]
    week0 = time.mktime((lt.tm_year, lt.tm_mon, lt.tm_mday - lt.tm_wday, 0, 0, 0, 0, 0, -1))
    weeks = []
    for i in range(7, -1, -1):
        a = time.mktime((lt.tm_year, lt.tm_mon, lt.tm_mday - lt.tm_wday - 7 * i, 0, 0, 0, 0, 0, -1))
        b = time.mktime((lt.tm_year, lt.tm_mon, lt.tm_mday - lt.tm_wday - 7 * i + 7, 0, 0, 0, 0, 0, -1))
        parts: dict = {}
        for e in hist:
            if a <= (e.get("time") or 0) < b:
                for r in e["rows"]:
                    k = parts.setdefault(_hkey(r), {"label": r["label"], "colour": r["colour"], "g": 0})
                    k["g"] += r["grams"]
        weeks.append({"start": a, "now": a == week0,
                      "parts": sorted(parts.values(), key=lambda x: -x["g"])})
    low = parse_low(cfg().get("low_stock_grams"))
    rate: dict = {}
    for e in hist:
        if (e.get("time") or 0) >= now - 28 * 86400 and not e.get("nb"):
            for r in e["rows"]:
                rate[r["spool"]] = rate.get(r["spool"], 0) + r["grams"] / 4
    out, nlow = [], 0
    for sp in (plate_spools(url) if url else None) or []:
        left = sp.get("remaining_weight")
        if sp.get("archived") or not isinstance(left, (int, float)):
            continue
        is_low = left < low
        nlow += is_low
        wk = left / rate[sp.get("id")] if rate.get(sp.get("id")) else None
        if is_low or (wk is not None and wk <= 8):
            f = sp.get("filament") or {}
            full = sp.get("initial_weight") or f.get("weight") or 0
            out.append({"label": _spool_label(sp), "colour": _hex(sp), "left": left, "low": is_low,
                        "weeks": round(wk, 1) if wk is not None else None,
                        "pct": max(0, min(100, left / full * 100)) if full else None})
    out.sort(key=lambda x: (not x["low"], x["weeks"] if x["weeks"] is not None else 99, x["left"]))
    ws = {"model": 0.0, "support": 0.0, "purge": 0.0, "cal": 0.0, "cost": 0.0, "mcost": 0.0, "scost": 0.0, "pcost": 0.0,
          "ccost": 0.0, "prints": 0}
    worst = []
    for e in sel:
        if e.get("cal") or is_cal(e.get("name") or ""):
            ws["prints"] += 1
            ws["cal"] += sum(r["grams"] for r in e["rows"])
            ws["ccost"] += sum(r["cost"] for r in e["rows"] if isinstance(r.get("cost"), (int, float)))
            continue
        rows = [r for r in e["rows"] if "ws" in r]
        if not rows:
            continue
        ws["prints"] += 1
        g = c = sg = pg = 0.0
        for r in rows:
            s_, p_ = r["grams"] * r["ws"], r["grams"] * r["wp"]
            ws["support"] += s_
            ws["purge"] += p_
            ws["model"] += r["grams"] - s_ - p_
            sg, pg = sg + s_, pg + p_
            g += s_ + p_
            if isinstance(r.get("cost"), (int, float)):
                ws["scost"] += r["cost"] * r["ws"]
                ws["pcost"] += r["cost"] * r["wp"]
                ws["mcost"] += r["cost"] * (1 - r["ws"] - r["wp"])
                c += r["cost"] * (r["ws"] + r["wp"])
        if g > 0:
            worst.append({"name": e["name"], "g": round(g, 1), "cost": round(c, 2), "kind": "support" if sg >= pg else "purge"})
    ws["cost"] = ws["scost"] + ws["pcost"]
    ws = {k: round(v, 2) if isinstance(v, float) else v for k, v in ws.items()}
    return {"period": str(period), "since": hist[0]["time"] if hist else None, "code": code,
            "sign": CUR_SIGNS.get(code, code + " "), "grams": round(total, 1), "prints": len(sel),
            "cost": round(sum(costs), 2) if costs else None, "low": nlow,
            "mats": sorted(({"name": k, "g": round(v, 1)} for k, v in mats.items()), key=lambda x: -x["g"]),
            "top": sorted(top.values(), key=lambda x: -x["g"])[:5], "weeks": weeks, "soon": out[:5],
            "waste": ws if ws["prints"] else None, "worst": sorted(worst, key=lambda x: -x["g"])[:3],
            "history": [{"time": e["time"], "name": e["name"], "printer": e["printer"], "result": e["result"],
                         "pct": e.get("pct"), "rows": e["rows"], "nb": bool(e.get("nb")),
                         "cal": bool(e.get("cal") or is_cal(e.get("name") or ""))}
                        for e in reversed(sel)]}


# Imported last, as these modules import this one too.
from .plate import plate_spools
from .spoolman import CUR_SIGNS, spoolman_currency
from .usage import _spool_label, _usage_lock

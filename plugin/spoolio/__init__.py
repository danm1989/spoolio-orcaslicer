# Spoolio - filament management for OrcaSlicer
# Copyright (c) 2026 Dan J Moore
# Licensed under the PolyForm Shield License 1.0.0, see LICENSE.
import urllib.parse

import orca

from .core import _SLICING, _bg, cfg, log, plate_settings

if _SLICING:

    class SpoolioSliceSync(orca.slicing.SlicingPipelineCapabilityBase):
        """After each slice: checks the plate's filament, plans the booking and fills non-Bambu toolheads."""

        def get_name(self):
            return "Spoolio Slice Sync"

        def execute(self, ctx):
            try:
                if ctx.step == getattr(orca.slicing.Step, "posSlice", None):
                    if _plate["payload"]:
                        _bg(clear_plate)
                    return orca.ExecutionResult.success()
                if ctx.step != orca.slicing.Step.psGCodePostProcess:
                    return orca.ExecutionResult.success()
                enabled, margin = plate_settings()
                slots = plate_slots(ctx, parse_usage(read_tail(ctx.gcode_path)))
                usage_plan(slots, str(ctx.gcode_path or ""))
                _bg(_fs_poke)
                _bg(run_heads, slots, str(ctx.config_value("printer_settings_id") or ""))
                if enabled:
                    if any(slot["grams"] > 0 for slot in slots):
                        # Off the slicing thread: it may fetch the spool list, and UI calls from
                        # here can deadlock while the GUI waits for slicing to finish.
                        _bg(run_check, slots, margin)
            except Exception:
                log.exception("Filament check failed")
            return orca.ExecutionResult.success()


@orca.plugin
class SpoolioPlugin(orca.base):
    def register_capabilities(self):
        # A Yes on OrcaSlicer's runtime prompt covers one exact URL; asked here, it covers the whole host.
        try:
            hosts = net_hosts()
            if hosts and hasattr(orca, "request_permissions"):
                orca.request_permissions(network=hosts)
        except Exception:
            log.exception("Couldn't ask OrcaSlicer for network access")
        # Printers are followed from the start, not only once the tab is opened or a plate sliced.
        _bg(_local_sync)
        orca.register_capability(SpoolioPage)
        if _SLICING:
            orca.register_capability(SpoolioSliceSync)


def net_hosts() -> list[str]:
    """Every address Spoolio talks to, as scheme://host, for OrcaSlicer's permission request."""
    s = cfg()
    urls = [s.get("spoolman_url") or ""]
    saved = s.get("printers") if isinstance(s.get("printers"), dict) else {}
    urls += [mr_base(p["ip"]) for v in saved.values() for p in parse_printers(v) if p.get("ip")]
    if AUTH_FILE.exists():
        urls.append(BAMBU_HOSTS.get(read_auth().get("region") or "", BAMBU_HOSTS["global"]))
    out = []
    for u in urls:
        try:
            parts = urllib.parse.urlsplit(u)
            host = parts.scheme in ("http", "https") and parts.hostname
        except ValueError:
            host = None
        if host and f"{parts.scheme}://{host}" not in out:
            out.append(f"{parts.scheme}://{host}")
    return out


# The modules import each other, so each takes its siblings at the end of the file.
from .bambu_cloud import AUTH_FILE, BAMBU_HOSTS, read_auth
from .live.common import mr_base
from .live.links import _local_sync
from .page import SpoolioPage
from .plate import _plate, clear_plate, parse_usage, plate_slots, read_tail, run_check, run_heads
from .printers import parse_printers
from .tuning import _fs_poke
from .usage import usage_plan

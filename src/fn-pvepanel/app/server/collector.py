#!/usr/bin/env python3
"""collector.py - turns a pile of PVE endpoints into one snapshot per server.

Rules that shape this file, each paid for with a measurement:

1. **A dead token must cost one 3-second request, not sixty.** PVE answers every
   failed authentication with HTTP 401 after sitting on the response for a full
   three seconds, and 4xx replies always carry `Connection: close`. Eight
   endpoints in series is 24 seconds; a three-node cluster is 60. So the first
   401 aborts the whole batch, keeps the last good snapshot and flips the panel
   into an explicit "credentials are wrong" state.
2. **Nothing is polled faster than it changes.** pvestatd itself updates every
   10s, RRD is minute-grained and smartctl is expensive, so each family has its
   own TTL and a page hit reuses whatever is still fresh.
3. **Missing fields are hidden, never zeroed.** PVE 7/8 lack PSI and memhost,
   and the schema's `returns` is documentation rather than a whitelist (wearout
   and memhost are returned but undeclared). The UI decides what to draw by
   testing for the key, not by comparing a version number.
"""

import concurrent.futures
import re
import threading
import time
import urllib.parse

import pveclient
import store as store_mod

_NULL_LOCK = threading.Lock()

TTL = {
    "fingerprint": 5,
    "cluster": 8,
    "resources": 8,
    "guests": 8,
    "nodes": 8,
    "services": 60,
    "storages": 30,
    "rrd": 60,
    "tasks": 30,
    "subscription": 300,
    "disks": 300,
    "smart": 300,
    "fleet": 30,
    "apt": 1800,
    "backup_coverage": 300,
    "guest_detail": 20,
}

DISK_WARN_TEMP = 55
DISK_CRIT_TEMP = 65


def _due_ts(value):
    """PVE reports nextduedate as "YYYY-MM-DD"; some versions hand back epoch
    seconds. Normalise both, or the expiry reminder silently never fires."""
    if value is None or value == "":
        return None
    text = str(value).strip()
    if text.isdigit():
        try:
            return float(text)
        except ValueError:
            return None
    try:
        import calendar
        import datetime
        return float(calendar.timegm(datetime.datetime.strptime(text, "%Y-%m-%d").timetuple()))
    except (ValueError, TypeError):
        return None


def _parse_temp(smart):
    """Disk temperature has no unified field and differs per drive family.

    ATA exposes attributes[] where id 194 (or a vendor id 190) carries the
    reading as the first token of `raw`. NVMe and SAS only give smartctl's raw
    text, and the column padding differs per firmware, so the number has to come
    out of it with a regex rather than a fixed-width window.
    """
    if not isinstance(smart, dict):
        return None
    if smart.get("type") == "ata":
        for a in smart.get("attributes") or []:
            if not isinstance(a, dict):
                continue
            name = a.get("name") or ""
            if a.get("id") in ("194", "190") or "Temperature" in name:
                raw = (a.get("raw") or "").strip()
                head = raw.split(" ", 1)[0] if raw else ""
                if head.isdigit():
                    return int(head)
    txt = smart.get("text") or ""
    for pat in (r"Temperature\s*:\s*(\d+)",
                r"Drive Temperature\s*:\s*(\d+)",
                r"Current Drive Temperature\s*:\s*(\d+)"):
        m = re.search(pat, txt, re.IGNORECASE)
        if m:
            return int(m.group(1))
    return None


def _cfg_pairs(value):
    """Split a PVE config property string into (key, value) pairs.

    "virtio=AA:BB:CC:DD:EE:FF,bridge=vmbr0,tag=10" -> [("virtio", mac),
    ("bridge", "vmbr0"), ("tag", "10")]. A bare token (no "=") is returned
    under the key "_". The first token of a disk value is the volume id, so
    callers keep it separately.
    """
    out = []
    for part in str(value or "").split(","):
        part = part.strip()
        if not part:
            continue
        if "=" in part:
            k, v = part.split("=", 1)
            out.append((k.strip(), v.strip()))
        else:
            out.append(("_", part))
    return out


def _task_vmid(task):
    """vzdump task id is the VMID, occasionally prefixed with qemu/ or lxc/."""
    text = str((task or {}).get("id") or "").strip()
    m = re.match(r"^(?:(?:qemu|lxc)/)?(\d+)$", text)
    return int(m.group(1)) if m else None


def _task_ok(status):
    """Return (ok, warn) for a PVE task status string.

    Empty status means the task is still running. "OK" is success; some
    backups finish with "WARNINGS: ..." which is still a usable backup but
    worth showing in a different tone.
    """
    s = str(status or "").strip()
    if not s:
        return False, False
    up = s.upper()
    if up == "OK":
        return True, False
    if up.startswith("WARNINGS"):
        return True, True
    return False, False


def fleet_card_from_snapshot(rec, snap):
    """Derive the compact fleet card from one full snapshot.

    Kept as a pure function so tests can feed hand-written snapshots without
    a network or a fake PVEClient.
    """
    snap = snap if isinstance(snap, dict) else {}
    meta = snap.get("meta") or {}
    card = {
        "id": rec.get("id") or "", "name": rec.get("name") or rec.get("host") or "",
        "host": rec.get("host") or "", "port": rec.get("port") or 8006,
        "online": bool(snap.get("ok")), "stale": bool(snap.get("stale")),
        "auth_failed": bool(meta.get("auth_failed")),
        "fetched_at": meta.get("fetched_at") or 0,
        "nodes_total": 0, "nodes_online": 0,
        "guests_running": 0, "guests_stopped": 0,
        "cpu_max": None, "mem_max": None, "storage_max": None,
        "alert_count": 0, "alerts": [], "errors": list(snap.get("errors") or [])[:3],
    }
    cluster = snap.get("cluster") or {}
    nodes = cluster.get("nodes") or []
    card["nodes_total"] = len(nodes)
    card["nodes_online"] = sum(1 for n in nodes if n.get("online"))
    for g in snap.get("guests") or []:
        if g.get("template"):
            continue
        if g.get("status") == "running":
            card["guests_running"] += 1
        elif g.get("status") == "stopped":
            card["guests_stopped"] += 1
    for n in snap.get("nodes") or []:
        cpu = n.get("cpu")
        if isinstance(cpu, (int, float)):
            card["cpu_max"] = max(card["cpu_max"] or 0, round(cpu * 100, 1))
        mem, maxmem = n.get("mem"), n.get("maxmem")
        if mem is not None and maxmem:
            card["mem_max"] = max(card["mem_max"] or 0, round(mem / maxmem * 100, 1))
    for s in snap.get("storages") or []:
        frac = s.get("frac")
        if isinstance(frac, (int, float)):
            card["storage_max"] = max(card["storage_max"] or 0, round(frac * 100, 1))
    alerts = snap.get("alerts") or []
    card["alert_count"] = len(alerts)
    card["alerts"] = [{"title": a.get("title") or a.get("key") or "",
                       "level": a.get("level") or "warn",
                       "key": a.get("key") or ""} for a in alerts[:3]]
    return card


class ServerState:
    """Everything cached for one PVE endpoint."""

    def __init__(self, rec):
        self.id = rec.get("id")
        self.rec = dict(rec)
        self.cache = {}
        self.lock = threading.Lock()
        self.client = None
        self.client_key = None
        self.auth_failed = False
        self.auth_error = ""
        self.last_good = None
        self.pool = concurrent.futures.ThreadPoolExecutor(max_workers=4)

    def client_for(self):
        rec = self.rec
        key = (rec.get("host"), rec.get("port"), rec.get("token"),
               bool(rec.get("verify_tls")), rec.get("ca_pem") or "")
        if self.client is not None and self.client_key == key:
            return self.client
        if self.client is not None:
            try:
                self.client.close()
            except Exception:
                pass
        self.client = pveclient.PVEClient(
            host=key[0], port=key[1], token=key[2],
            verify=key[3], ca_pem=key[4], timeout=10.0)
        self.client_key = key
        self.auth_failed = False
        self.auth_error = ""
        return self.client

    def reset_cache(self):
        """Drop cached data and the pooled sockets.

        Keeping the sockets after a failure means the next request reuses the
        same dead connections; closing them forces a fresh handshake.
        """
        keep_apt = None
        with self.lock:
            # The pending-package list is node-wide and costs a slow PVE call
            # to rebuild; a page refresh or a power action must not throw it
            # away (the badge would flicker out until the next poll).
            keep_apt = self.cache.get("apt")
            self.cache = {}
            if keep_apt is not None:
                self.cache["apt"] = keep_apt
        if self.client is not None:
            try:
                self.client.close()
            except Exception:
                pass


class Collector:
    def __init__(self, store, log):
        self.store = store
        self.log = log
        self._states = {}
        self._lock = threading.Lock()

    # ---------------- state plumbing ----------------

    def state(self, rec):
        with self._lock:
            st = self._states.get(rec.get("id"))
            key = (rec.get("host"), rec.get("port"), rec.get("token"),
                   bool(rec.get("verify_tls")), rec.get("ca_pem") or "")
            if st is None:
                st = ServerState(rec)
                self._states[rec["id"]] = st
            elif st.client_key is not None and st.client_key != key:
                st.rec = dict(rec)
                st.reset_cache()
                # Different endpoint/token: the old node's package list is not
                # about this server any more.
                with st.lock:
                    st.cache.pop("apt", None)
                    st.cache.pop("fleet", None)
                st.auth_failed = False
            else:
                st.rec = dict(rec)
            return st

    def invalidate(self, sid=None):
        if sid is None:
            with self._lock:
                self._states = {}
            return
        with self._lock:
            self._states.pop(sid, None)

    def auth_failed_since(self):
        """Which servers currently cannot authenticate - the notifier needs it."""
        with self._lock:
            return {sid: st.auth_error for sid, st in self._states.items() if st.auth_failed}

    # ---------------- endpoint fetchers ----------------

    def _cached(self, st, name, fn):
        ttl = TTL.get(name, 30)
        now = time.time()
        hit = st.cache.get(name)
        if hit and now - hit[0] < ttl:
            return hit[1]
        val = fn()
        st.cache[name] = (now, val)
        return val

    def _fetch_cluster(self, c):
        status = c.request("/api2/json/cluster/status") or []
        nodes, quorate, name = [], None, ""
        for item in status:
            t = item.get("type")
            if t == "cluster":
                quorate = item.get("quorate")
                name = item.get("name") or ""
            elif t == "node":
                nodes.append({
                    "node": item.get("name"),
                    "online": (item.get("online") or 0) == 1,
                    "level": item.get("level"),
                    "ip": item.get("ip"),
                })
        return {"nodes": nodes, "quorate": (quorate == 1) if quorate is not None else None,
                "name": name}

    def _fetch_node_status(self, c, node):
        s = c.request("/api2/json/nodes/%s/status" % node) or {}
        mem = s.get("memory") or {}
        swap = s.get("swap") or {}
        root = s.get("rootfs") or {}
        ci = s.get("cpuinfo") or {}
        ker = s.get("current-kernel") or {}
        boot = s.get("boot-info") or {}
        return {
            "node": node, "online": True,
            "cpu": s.get("cpu"),
            "maxcpu": ci.get("cpus"),
            "sockets": ci.get("sockets"),
            "cpumodel": ci.get("model") or "",
            "mem": mem.get("used"), "maxmem": mem.get("total"),
            "memfree": mem.get("free"), "memavailable": mem.get("available"),
            "swapused": swap.get("used"), "swaptotal": swap.get("total"),
            "rootused": root.get("used"), "roottotal": root.get("total"),
            "rootavail": root.get("avail"),
            "uptime": s.get("uptime"),
            "loadavg": s.get("loadavg") or [],
            "wait": s.get("wait"), "idle": s.get("idle"),
            "pveversion": s.get("pveversion"),
            # PVE 8+ gives a structured kernel object; PVE 7 only a bare string.
            "kernel": ker.get("release") or s.get("kversion") or "",
            "bootmode": boot.get("mode") or "",
            "secureboot": boot.get("secureboot"),
            "ksm": (s.get("ksm") or {}).get("shared"),
        }

    def _fetch_resources(self, c):
        """One request that describes every guest, storage and node at once.

        This is the only place live per-guest cpu/mem comes from without an
        N-nodes x M-guests request blowup, so it also is what the dashboard
        aggregate uses."""
        rows = c.request("/api2/json/cluster/resources") or []
        guests, storages = {}, {}
        for r in rows:
            if not isinstance(r, dict):
                continue
            t = r.get("type")
            if t in ("qemu", "lxc"):
                guests[(r.get("node"), r.get("vmid"))] = {
                    "cpu": r.get("cpu"), "maxcpu": r.get("maxcpu"),
                    "mem": r.get("mem"), "maxmem": r.get("maxmem"),
                    "disk": r.get("disk"), "maxdisk": r.get("maxdisk"),
                    "netin": r.get("netin"), "netout": r.get("netout"),
                    "diskread": r.get("diskread"), "diskwrite": r.get("diskwrite"),
                    "uptime": r.get("uptime"), "status": r.get("status"),
                    "hastate": r.get("hastate"), "lock": r.get("lock"),
                    "tags": r.get("tags") or "", "template": bool(r.get("template")),
                    "name": r.get("name"),
                }
            elif t == "storage":
                storages[(r.get("node"), r.get("storage"))] = {
                    "total": r.get("maxdisk"), "used": r.get("disk"),
                    "shared": bool(r.get("shared")), "status": r.get("status"),
                }
        return {"guests": guests, "storages": storages}

    def _fetch_guests(self, c, node):
        out = []
        for kind in ("qemu", "lxc"):
            try:
                rows = c.request("/api2/json/nodes/%s/%s" % (node, kind)) or []
            except pveclient.PVEUnauthorized:
                raise
            except pveclient.PVEError:
                rows = []
            for r in rows:
                out.append({
                    "vmid": r.get("vmid"),
                    "name": r.get("name") or str(r.get("vmid")),
                    "type": kind, "node": node,
                    "status": r.get("status") or "unknown",
                    "uptime": r.get("uptime"),
                    "maxmem": r.get("maxmem"), "maxdisk": r.get("maxdisk"),
                    "maxcpu": r.get("cpus") or r.get("maxcpu"),
                    "tags": r.get("tags") or "",
                    "template": bool(r.get("template")),
                })
        return out

    def _fetch_storages(self, c, node):
        rows = c.request("/api2/json/nodes/%s/storage" % node) or []
        out = []
        for r in rows:
            total = r.get("total") or 0
            used = r.get("used") or 0
            out.append({
                "node": node, "storage": r.get("storage"),
                "type": r.get("type") or "", "content": r.get("content") or "",
                "active": bool(r.get("active")), "enabled": bool(r.get("enabled")),
                "shared": bool(r.get("shared")),
                "total": total, "used": used,
                "avail": r.get("avail") if r.get("avail") is not None else max(0, total - used),
                "frac": (float(used) / total) if total else 0.0,
            })
        return out

    def _fetch_disks(self, c, node):
        rows = c.request("/api2/json/nodes/%s/disks/list" % node) or []
        out = []
        for r in rows:
            out.append({
                "node": node, "devpath": r.get("devpath") or "",
                "model": (r.get("model") or r.get("vendor") or "").strip(),
                "size": r.get("size") or 0, "type": r.get("type") or "",
                "health": r.get("health") or "",
                # wearout is returned by PVE but absent from the declared schema
                "wearout": r.get("wearout"),
                "serial": r.get("serial") or "", "temp": None,
            })
        return out

    def _fetch_tasks(self, c, node):
        rows = c.request("/api2/json/nodes/%s/tasks?limit=40" % node) or []
        out = []
        for r in rows:
            out.append({
                "upid": r.get("upid") or "", "type": r.get("type") or "",
                "id": r.get("id") or "", "node": node,
                "user": r.get("user") or "",
                "starttime": r.get("starttime") or 0,
                "endtime": r.get("endtime") or 0,
                "status": r.get("status") or "",
            })
        return out

    def _fetch_services(self, c, node):
        try:
            rows = c.request("/api2/json/nodes/%s/services" % node) or []
        except pveclient.PVEUnauthorized:
            raise
        except pveclient.PVEError:
            return []
        out = []
        for r in rows:
            if not isinstance(r, dict):
                continue
            name = r.get("service") or r.get("name") or ""
            if not name:
                continue
            state = r.get("state") or r.get("active-state") or ""
            out.append({"node": node, "service": name, "state": state,
                        "active": state in ("running", "active", "enabled")})
        return out

    def _rrd(self, st, c, node, timeframe):
        tf = timeframe if timeframe in ("hour", "day", "week", "month", "year", "decade") else "hour"
        key = "rrd:%s:%s" % (node, tf)
        hit = st.cache.get(key)
        if hit and time.time() - hit[0] < TTL["rrd"]:
            return hit[1]
        rows = c.request("/api2/json/nodes/%s/rrddata?timeframe=%s&cf=AVERAGE" % (node, tf)) or []
        pts = []
        for r in rows:
            if not isinstance(r, dict) or r.get("time") is None:
                continue
            cpu = r.get("cpu")
            memused, memtotal = r.get("memused"), r.get("memtotal")
            pts.append({
                "time": r.get("time"),
                "cpu": None if cpu is None else round(float(cpu) * 100, 2),
                "memused": (round(float(memused) / float(memtotal) * 100, 2)
                            if memused is not None and memtotal else None),
                "netin": r.get("netin"), "netout": r.get("netout"),
                "iowait": (round(float(r["iowait"]) * 100, 2)
                           if r.get("iowait") is not None else None),
            })
        st.cache[key] = (time.time(), pts)
        return pts

    # ---------------- snapshot ----------------

    def snapshot(self, rec, timeframe=None, force=False):
        """Collect one server's state.

        `force` means "ignore what is cached": the refresh button and every guest
        action use it, and without it a power action followed by an immediate
        refresh just replays the 8-second-old cache and looks like the action
        did nothing.
        """
        cfg = self.store.settings()
        tf = timeframe or cfg.get("timeframe") or "hour"
        snap = {
            "server": {"id": rec.get("id"), "name": rec.get("name") or rec.get("host"),
                       "host": rec.get("host"), "port": rec.get("port")},
            "timeframe": tf,
            "ok": False, "stale": False, "errors": [], "alerts": [], "alerts_ignored": {},
            "meta": {"fetched_at": int(time.time()), "auth_failed": False, "configured": True},
        }
        if not rec.get("host"):
            snap["meta"] = {"fetched_at": int(time.time()), "configured": False,
                            "reason": "unconfigured", "auth_failed": False}
            return snap

        st = self.state(rec)
        if force:
            st.reset_cache()
        try:
            c = st.client_for()
        except Exception as e:
            snap["errors"].append(str(e))
            snap["meta"]["reason"] = "client"
            return snap

        # The fingerprint probe is decorative (version + node name) and hits the
        # unauthenticated root page. A transient failure there used to abort the
        # whole snapshot, which the UI renders as "everything vanished"; retry
        # once, and if it still fails keep going - the authenticated endpoints
        # below are the real test of reachability.
        try:
            snap["fingerprint"] = self._cached(st, "fingerprint", c.fingerprint)
        except pveclient.PVEError as e:
            try:
                snap["fingerprint"] = c.fingerprint()
                st.cache["fingerprint"] = (time.time(), snap["fingerprint"])
            except pveclient.PVEError:
                snap["fingerprint"] = {}
                snap["errors"].append("指纹探测：%s" % e)

        try:
            cluster = self._cached(st, "cluster", lambda: self._fetch_cluster(c))
            snap["cluster"] = cluster
        except pveclient.PVEUnauthorized as e:
            return self._stale_copy(st, snap, "auth", str(e))
        except pveclient.PVEError as e:
            snap["errors"].append("集群状态：%s" % e)
            # Reuse the last known node list rather than pretending the cluster
            # is empty; the per-node calls below will fail on their own if the
            # host really is gone, and that is what sets "unreachable".
            prev = st.cache.get("cluster")
            if prev:
                cluster = prev[1]
                snap["stale_nodes"] = True
            else:
                cluster = {"nodes": [], "quorate": None, "name": ""}
            snap["cluster"] = cluster

        node_names = [n.get("node") for n in cluster.get("nodes") or [] if n.get("node")]
        if not node_names:
            node_names = [cfg.get("pve_node") or "pve"]

        try:
            workers = {}
            for n in node_names:
                workers["n:" + n] = st.pool.submit(
                    lambda nn=n: self._fetch_node_status(c, nn))
                workers["g:" + n] = st.pool.submit(
                    lambda nn=n: self._fetch_guests(c, nn))
                workers["s:" + n] = st.pool.submit(
                    lambda nn=n: self._fetch_storages(c, nn))
                workers["t:" + n] = st.pool.submit(
                    lambda nn=n: self._fetch_tasks(c, nn))
                workers["v:" + n] = st.pool.submit(
                    lambda nn=n: self._fetch_services(c, nn))

            nodes, guests, storages, tasks, services = [], [], [], [], []
            for key, fut in workers.items():
                try:
                    val = self._cached(st, key, fut.result)
                except pveclient.PVEUnauthorized:
                    raise
                except pveclient.PVEPermission as e:
                    snap.setdefault("permission_errors", []).append("%s：%s" % (key, e))
                    continue
                except pveclient.PVEError as e:
                    snap["errors"].append("%s：%s" % (key, e))
                    continue
                if key.startswith("n:"):
                    nodes.append(val)
                elif key.startswith("g:"):
                    guests.extend(val)
                elif key.startswith("s:"):
                    storages.extend(val)
                elif key.startswith("t:"):
                    tasks.extend(val)
                elif key.startswith("v:"):
                    services.extend(val)

            snap["nodes"] = nodes
            if node_names and not nodes and not st.cache.get("nodes"):
                # Every node call failed on a fresh collection: the host is
                # down, not merely slow. Without this the response would claim
                # ok=true while carrying no data at all.
                snap["meta"]["reason"] = "unreachable"
                return self._stale_copy(st, snap, "unreachable",
                                        "所有节点查询失败，PVE 可能不可达")
            try:
                res = self._cached(st, "resources", lambda: self._fetch_resources(c))
            except pveclient.PVEUnauthorized:
                raise
            except pveclient.PVEError:
                res = {"guests": {}, "storages": {}}
            for g in guests:
                extra = (res.get("guests") or {}).get((g.get("node"), g.get("vmid")))
                if not extra:
                    continue
                for k, v in extra.items():
                    if v is not None:
                        g[k] = v
            snap["guests"] = sorted(guests, key=lambda g: (g.get("node") or "", g.get("vmid") or 0))
            for s in storages:
                extra = (res.get("storages") or {}).get((s.get("node"), s.get("storage")))
                if extra and not s.get("total") and extra.get("total"):
                    s["total"] = extra["total"]
                    s["used"] = extra.get("used") or 0
                    s["frac"] = float(s["used"]) / s["total"] if s["total"] else 0.0
            snap["storages"] = storages
            snap["tasks"] = sorted(tasks, key=lambda t: t.get("starttime") or 0, reverse=True)
            snap["services"] = services
        except pveclient.PVEUnauthorized as e:
            return self._stale_copy(st, snap, "auth", str(e))

        # Slower families, best-effort. A 403 here means the token lacks that
        # permission (typically Sys.Audit on /) - a configuration issue to
        # surface, not a reason to fail the whole snapshot.
        try:
            snap["rrd"] = self._rrd(st, c, node_names[0], tf)
        except pveclient.PVEPermission as e:
            snap["rrd"] = []
            snap.setdefault("permission_errors", []).append("曲线：%s" % e)
        except pveclient.PVEUnauthorized:
            raise
        except pveclient.PVEError as e:
            snap["rrd"] = []
            snap["errors"].append("曲线：%s" % e)

        for family in ("disks", "smart"):
            try:
                snap[family] = self._slow(st, c, node_names, family)
            except pveclient.PVEPermission as e:
                snap[family] = []
                snap.setdefault("permission_errors", []).append(str(e))
            except pveclient.PVEUnauthorized:
                raise
            except pveclient.PVEError as e:
                snap[family] = []
                snap["errors"].append("%s：%s" % (family, e))

        gaps = self._optional(st, c, "/api2/json/cluster/backup-info/not-backed-up", []) or []
        index = {g.get("vmid"): g for g in snap.get("guests") or []}
        snap["backup_gaps"] = [
            {"vmid": g.get("vmid"),
             "name": (index.get(g.get("vmid")) or {}).get("name") or "",
             "node": (index.get(g.get("vmid")) or {}).get("node") or "",
             "type": g.get("type") or ""}
            for g in gaps if isinstance(g, dict)
        ]

        ha = self._optional(st, c, "/api2/json/cluster/ha/status/current", []) or []
        snap["ha"] = {
            "resources": [x for x in ha if isinstance(x, dict) and x.get("type") == "service"],
            "quorate": next((bool(x.get("quorate")) for x in ha
                             if isinstance(x, dict) and x.get("type") == "quorum"), None),
        }
        snap["subs"] = {}
        for n in node_names:
            sub = self._optional(st, c, "/api2/json/nodes/%s/subscription" % n, {})
            if isinstance(sub, dict) and sub.get("status"):
                snap["subs"][n] = sub

        # 节点系统更新（只读，30 分钟缓存）。只读 PVE 本地缓存，不触发 apt update。
        try:
            snap["updates"] = self._apt(st, c, node_names)
        except pveclient.PVEUnauthorized:
            raise
        except pveclient.PVEError as e:
            snap["updates"] = {}
            snap["errors"].append("更新状态：%s" % e)

        # 维护窗口状态：前端据此显示提示条；推送静默在 notifier 里判断。
        try:
            snap["maintenance"] = store_mod.maintenance_status(cfg, rec.get("id"))
        except Exception:
            snap["maintenance"] = {"active": False}

        # 被用户忽略的告警在这里就滤掉，而不是前端隐藏：notifier 消费的正是
        # snap["alerts"]，服务端过滤之后推送也一并闭嘴，两处不会各说各话。
        snap["alerts"], snap["alerts_ignored"] = self._visible_alerts(
            self._alerts(snap, cfg), (cfg.get("ignored_alerts") or {}).get(rec.get("id")))
        snap["ok"] = True
        snap["meta"]["fetched_at"] = int(time.time())
        with st.lock:
            st.last_good = snap
        if st.auth_failed:
            st.auth_failed = False
            st.auth_error = ""
        return snap

    def _optional(self, st, c, path, default):
        try:
            return self._cached(st, path, lambda: c.request(path))
        except pveclient.PVEError:
            return default

    def _slow(self, st, c, node_names, family):
        key = family
        hit = st.cache.get(key)
        if hit and time.time() - hit[0] < TTL.get(family, 300):
            return hit[1]
        out = []
        disks = []
        if family == "smart":
            dh = st.cache.get("disks")
            if dh:
                disks = dh[1]
            if not disks:
                # smart needs the device list; fetching it here keeps the two
                # families independent so a disks failure cannot blank SMART.
                for n in node_names:
                    try:
                        disks.extend(self._fetch_disks(c, n))
                    except pveclient.PVEUnauthorized:
                        raise
                    except pveclient.PVEError:
                        continue
        for n in node_names:
            try:
                if family == "disks":
                    out.extend(self._fetch_disks(c, n))
                else:
                    for d in disks:
                        if d.get("node") != n or not d.get("devpath"):
                            continue
                        try:
                            s = c.request("/api2/json/nodes/%s/disks/smart?disk=%s"
                                          % (n, d["devpath"])) or {}
                        except pveclient.PVEUnauthorized:
                            raise
                        except pveclient.PVEPermission:
                            raise
                        except pveclient.PVEError:
                            continue
                        out.append({"node": n, "devpath": d["devpath"],
                                    "health": s.get("health") or "",
                                    "temp": _parse_temp(s),
                                    "type": s.get("type") or "",
                                    "wearout": s.get("wearout")})
            except pveclient.PVEUnauthorized:
                raise
            except pveclient.PVEError as e:
                self.log("apt update status skipped for %s: %r" % (n, e))
                continue
        st.cache[key] = (time.time(), out)
        return out

    def _stale_copy(self, st, snap, reason, msg):
        """Return the previous good snapshot flagged as stale.

        A dead token must not wipe the screen: the operator still needs to see
        what the cluster looked like a second ago, with a loud "this is frozen"
        notice. What must never happen is reporting "everything is fine" from an
        empty payload.
        """
        st.auth_failed = True
        st.auth_error = msg
        self.log("[%s] auth failed: %s" % (st.id, msg))
        snap["meta"]["auth_failed"] = True
        snap["meta"]["reason"] = reason
        snap["errors"].append(msg)
        last = st.last_good
        if not last:
            snap["ok"] = False
            return snap
        out = dict(last)
        out["stale"] = True
        out["meta"] = dict(last.get("meta") or {})
        out["meta"]["auth_failed"] = True
        out["meta"]["reason"] = reason
        out["errors"] = list(last.get("errors") or []) + [msg]
        out["alerts"] = list(last.get("alerts") or [])
        return out

    # ---------------- alerts ----------------

    def _visible_alerts(self, alerts, ignored):
        """Drop the alerts the user chose to ignore; report how many, per key.

        The count has to leave with the snapshot, otherwise "ignored" is
        indistinguishable from "fixed" - the card would say 暂无异常 while nine
        guests still have no backup, and the user would never learn that the
        condition is still there (or that they could un-ignore it).

        Returns (kept, {key: count}). Returning the count instead of stashing it
        on self keeps this callable from two servers' refreshes at once.
        """
        ignored = set(ignored or [])
        if not ignored:
            return alerts, {}
        kept, hidden = [], {}
        for a in alerts:
            key = a.get("key") or ""
            if key and key in ignored:
                hidden[key] = hidden.get(key, 0) + 1
                continue
            kept.append(a)
        return kept, hidden

    def _alerts(self, snap, cfg):
        """Build the alert list.

        Each entry carries a stable `key` plus the numbers behind it, so the
        browser can render the sentence in whichever language is selected. The
        Chinese title/detail stay as a fallback for log lines and for any client
        without an i18n table, which is why they are still filled in.
        """
        a = []

        def add(level, key, detail, params, title):
            a.append({"level": level, "key": key, "params": params,
                      "title": title, "detail": detail})

        if snap.get("permission_errors"):
            add("warn", "perm",
                "部分数据无法读取，请确认 PVEAuditor 授在 / 并勾选「继承」",
                {}, "权限不足")
        thr = float(cfg.get("storage_warn") or 85)
        for n in snap.get("cluster", {}).get("nodes") or []:
            if not n.get("online"):
                add("err", "node_offline", "%s 不在线" % n.get("node"),
                    {"node": n.get("node")}, "节点离线")
        cluster = snap.get("cluster") or {}
        if cluster.get("quorate") is False:
            add("err", "no_quorum", "quorate = 0，写操作会被拒绝", {}, "集群失去仲裁")
        for st in snap.get("storages") or []:
            if st.get("frac") and st["frac"] * 100 >= thr:
                add("warn" if st["frac"] < 0.95 else "err", "storage_high",
                    "%s/%s 已用 %.0f%%" % (st.get("node"), st.get("storage"),
                                             st["frac"] * 100),
                    {"node": st.get("node"), "storage": st.get("storage"),
                     "pct": round(st["frac"] * 100)}, "存储水位")
        for n in snap.get("nodes") or []:
            load = n.get("loadavg") or []
            if load and n.get("maxcpu"):
                try:
                    ratio = float(load[0]) / float(n["maxcpu"])
                except (TypeError, ValueError, ZeroDivisionError):
                    ratio = 0
                if ratio >= float(cfg.get("load_warn") or 0.85):
                    add("warn", "load_high",
                        "%s 1 分钟负载 %s（%d 核）" % (n["node"], load[0], n["maxcpu"]),
                        {"node": n.get("node"), "load": load[0],
                         "cores": n.get("maxcpu")}, "负载偏高")
            if n.get("mem") and n.get("maxmem"):
                pctm = float(n["mem"]) / float(n["maxmem"]) * 100
                if pctm >= float(cfg.get("mem_warn") or 90):
                    add("warn", "mem_high",
                        "%s 已用 %.0f%%" % (n["node"], pctm),
                        {"node": n.get("node"), "pct": round(pctm)}, "内存紧张")
        gaps = snap.get("backup_gaps") or []
        if gaps:
            names = ", ".join((g.get("name") or str(g.get("vmid"))) for g in gaps[:5])
            add("warn", "backup_missing",
                "%d 台未被任何备份任务覆盖：%s" % (len(gaps), names),
                {"count": len(gaps), "names": names}, "虚拟机无备份")
        for t in (snap.get("tasks") or [])[:60]:
            if (t.get("type") == "vzdump" and t.get("status")
                    and not str(t["status"]).startswith("OK")):
                add("err", "backup_failed",
                    "%s 于节点 %s" % (t.get("id"), t.get("node")),
                    {"vmid": t.get("id"), "node": t.get("node")}, "备份任务失败")
                break
        warn_t = float(cfg.get("temp_warn") or DISK_WARN_TEMP)
        crit_t = float(cfg.get("temp_crit") or DISK_CRIT_TEMP)
        for d in snap.get("smart") or []:
            t = d.get("temp")
            if isinstance(t, int):
                if t >= crit_t:
                    add("err", "disk_temp", "%s 达 %d°C" % (d.get("devpath"), t),
                        {"dev": d.get("devpath"), "temp": t,
                         "node": d.get("node") or ""}, "磁盘温度过高")
                elif t >= warn_t:
                    add("warn", "disk_temp", "%s 达 %d°C" % (d.get("devpath"), t),
                        {"dev": d.get("devpath"), "temp": t,
                         "node": d.get("node") or ""}, "磁盘温度偏高")
            h = (d.get("health") or "").upper()
            if h and h not in ("PASSED", "OK", "UNKNOWN", "SMART DISABLED"):
                add("err", "disk_health", "%s 报告 %s" % (d.get("devpath"), h),
                    {"dev": d.get("devpath"), "health": d.get("health"),
                     "node": d.get("node") or ""},
                    "磁盘 SMART 异常")
        now = time.time()
        for node, sub in (snap.get("subs") or {}).items():
            due = _due_ts(sub.get("nextduedate"))
            if due:
                days = int((due - now) / 86400)
                if days <= 30:
                    add("warn" if days > 0 else "err", "sub_due",
                        ("%s 于 %d 天后到期" % (node, days)) if days > 0
                        else ("%s 订阅已过期" % node),
                        {"node": node, "days": days},
                        "订阅即将到期" if days > 0 else "订阅已过期")
        order = {"err": 0, "warn": 1, "info": 2}
        a.sort(key=lambda x: order.get(x.get("level"), 3))
        return a

    # ---------------- 节点系统更新（只读） ----------------

    def _apt(self, st, c, node_names):
        """Pending package updates per node, from PVE's cached package list.

        GET /nodes/{node}/apt/update is read-only and does not run apt-get
        update; it answers from the node's local cache, so the result is "what
        PVE last saw", not a live check. It needs Sys.Audit on the node path,
        which PVEAuditor on / already provides. Cached 30 minutes because
        packages do not change every ten seconds.

        The endpoint can be slow on a large node, so it is never awaited by
        the snapshot: this returns what is cached right now and lets a
        background thread refresh it. The next poll picks up the result. A
        failure simply leaves the badge absent (no data invented).
        """
        now = time.time()
        hit = st.cache.get("apt")
        if hit and now - hit[0] < TTL["apt"]:
            return hit[1]
        with getattr(st, "lock", _NULL_LOCK):
            if getattr(st, "_apt_inflight", False):
                return hit[1] if hit else {}
            st._apt_inflight = True
        nodes = list(node_names or [])

        def work():
            try:
                fresh = self._fetch_apt(c, nodes)
                if fresh:
                    st.cache["apt"] = (time.time(), fresh)
            except Exception as e:  # noqa: BLE001 - background work must not die loudly
                try:
                    self.log("apt update status failed: %r" % (e,))
                except Exception:
                    pass
            finally:
                with getattr(st, "lock", _NULL_LOCK):
                    st._apt_inflight = False

        try:
            t = threading.Thread(target=work, name="apt-status", daemon=True)
            t.start()
        except Exception:
            with getattr(st, "lock", _NULL_LOCK):
                st._apt_inflight = False
        return hit[1] if hit else {}

    def _fetch_apt(self, c, node_names):
        """One blocking pass over the nodes' apt cache; used by the worker."""
        out = {}
        for n in node_names:
            try:
                rows = c.request("/api2/json/nodes/%s/apt/update" % n) or []
            except pveclient.PVEUnauthorized:
                raise
            except pveclient.PVEError:
                continue
            items = []
            for r in rows:
                if not isinstance(r, dict):
                    continue
                items.append({
                    "package": r.get("Package") or "",
                    "title": r.get("Title") or "",
                    "old": r.get("OldVersion") or "",
                    "new": r.get("Version") or "",
                    "priority": r.get("Priority") or "",
                    "section": r.get("Section") or "",
                })
            kernel = [it for it in items
                      if str(it.get("package") or "").startswith("proxmox-kernel")]
            out[n] = {"count": len(items), "items": items[:30],
                      "kernel": bool(kernel)}
        return out

    # ---------------- 备份覆盖质量 ----------------

    def backup_coverage_for(self, rec, force=False):
        """Snapshot + coverage in one call for the backup page/endpoint."""
        snap = self.snapshot(rec, timeframe="hour", force=force)
        if not snap.get("ok"):
            return {"ok": False, "error": (snap.get("errors") or ["无法读取服务器"])[0],
                    "guests": [], "summary": {"ok": 0, "stale": 0, "none": 0},
                    "errors": []}
        st = self.state(rec)
        try:
            c = st.client_for()
        except Exception as e:
            return {"ok": False, "error": str(e), "guests": [],
                    "summary": {"ok": 0, "stale": 0, "none": 0}, "errors": []}
        cfg = self.store.settings()
        try:
            out = self._backup_coverage(st, c, snap, cfg)
        except pveclient.PVEUnauthorized as e:
            return {"ok": False, "error": str(e), "guests": [],
                    "summary": {"ok": 0, "stale": 0, "none": 0}, "errors": []}
        except pveclient.PVEError as e:
            return {"ok": False, "error": str(e), "guests": [],
                    "summary": {"ok": 0, "stale": 0, "none": 0}, "errors": []}
        out = dict(out)
        out["ok"] = True
        return out

    def _backup_coverage(self, st, c, snap, cfg):
        """Per-guest backup coverage: newest good backup, age, size, trend.

        Evidence of a backup is the backup artifact in storage content, not
        only task history: a task list only keeps recent rows and can be
        rotated out; the artifact is what actually exists. Tasks provide the
        success/failure trend and the last run result. Datastore.Audit on /
        covers the content endpoint. Cached five minutes, per server.
        """
        now = int(time.time())
        try:
            warn_days = max(1, int(float(cfg.get("backup_warn_days") or 7)))
        except (TypeError, ValueError):
            warn_days = 7
        hit = st.cache.get("backup_coverage")
        if hit and time.time() - hit[0] < TTL["backup_coverage"]:
            cached = hit[1]
            if cached.get("warn_days") == warn_days:
                return cached
            # The stale threshold is a display rule, not collected data. If it
            # changed, re-derive the three levels from the cached evidence
            # instead of forcing a rescan (or showing the old threshold).
            out = dict(cached)
            guests = [dict(g) for g in cached.get("guests") or []]
            summary = {"ok": 0, "stale": 0, "none": 0}
            for g in guests:
                if g.get("last_ok"):
                    g["age_days"] = max(0, int((now - g["last_ok"]) // 86400))
                    g["status"] = "stale" if g["age_days"] > warn_days else "ok"
                else:
                    g["status"] = "none"
                summary[g["status"]] = summary.get(g["status"], 0) + 1
            out["guests"], out["summary"], out["warn_days"] = guests, summary, warn_days
            st.cache["backup_coverage"] = (hit[0], out)
            return out
        guests = {}
        for g in snap.get("guests") or []:
            if not isinstance(g, dict) or g.get("template"):
                continue
            vmid = g.get("vmid")
            if vmid is None:
                continue
            guests[int(vmid)] = {
                "vmid": int(vmid), "name": g.get("name") or str(vmid),
                "type": g.get("type") or "qemu", "node": g.get("node") or "",
                "last_ok": 0, "last_ok_end": 0, "last_status": "",
                "last_volume": "", "last_size": 0, "last_storage": "",
                "recent": [], "ok_count": 0, "fail_count": 0,
                "status": "none", "age_days": None,
            }

        # 1) artifacts: GET /nodes/{node}/storage/{storage}/content?content=backup
        errors = []
        for s in snap.get("storages") or []:
            content = str(s.get("content") or "")
            if "backup" not in [x.strip() for x in content.split(",")]:
                continue
            node = s.get("node")
            storage = s.get("storage")
            if not node or not storage:
                continue
            try:
                rows = c.request("/api2/json/nodes/%s/storage/%s/content?content=backup"
                                 % (node, storage)) or []
            except pveclient.PVEUnauthorized:
                raise
            except pveclient.PVEError as e:
                errors.append("%s/%s: %s" % (node, storage, e))
                continue
            for r in rows:
                if not isinstance(r, dict):
                    continue
                vmid = r.get("vmid")
                if vmid is None:
                    m = re.search(r"vzdump-(qemu|lxc)-(\d+)-", str(r.get("volid") or ""))
                    if m:
                        vmid = int(m.group(2))
                try:
                    vmid = int(vmid)
                except (TypeError, ValueError):
                    continue
                g = guests.get(vmid)
                if g is None:
                    continue
                ctime = r.get("ctime") or 0
                if ctime > g["last_ok"]:
                    g["last_ok"] = int(ctime)
                    g["last_volume"] = r.get("volid") or ""
                    g["last_size"] = int(r.get("size") or 0)
                    g["last_storage"] = storage

        # 2) task history: success/failure trend for each guest
        # The node's 40-row task list does not reach back a week on a busy
        # server, so ask for vzdump tasks explicitly (separate cache, 5 min).
        # If a per-guest query fails, fall back to the small list we already
        # have; that is incomplete but better than no trend at all.
        by_vmid = {}
        task_nodes = sorted(set(g["node"] for g in guests.values() if g.get("node")))
        for node in task_nodes:
            key = "vzdump_tasks:%s" % node
            hit2 = st.cache.get(key)
            if hit2 and time.time() - hit2[0] < TTL["backup_coverage"]:
                rows2 = hit2[1]
            else:
                try:
                    rows2 = c.request("/api2/json/nodes/%s/tasks?typefilter=vzdump&limit=400"
                                      % node) or []
                except pveclient.PVEUnauthorized:
                    raise
                except pveclient.PVEError as e:
                    errors.append("%s 的任务记录：%s" % (node, e))
                    rows2 = None
                if rows2 is not None:
                    st.cache[key] = (time.time(), rows2)
            source = rows2 if rows2 is not None else (snap.get("tasks") or [])
            for t in source:
                if not isinstance(t, dict) or t.get("type") != "vzdump":
                    continue
                if t.get("node") not in (None, "", node):
                    continue
                vmid = _task_vmid(t)
                if vmid is None:
                    continue
                by_vmid.setdefault(vmid, []).append(t)
        if not task_nodes:
            for t in snap.get("tasks") or []:
                if isinstance(t, dict) and t.get("type") == "vzdump":
                    vmid = _task_vmid(t)
                    if vmid is not None:
                        by_vmid.setdefault(vmid, []).append(t)
        for vmid, g in guests.items():
            rows = sorted(by_vmid.get(vmid) or [],
                          key=lambda x: x.get("starttime") or 0, reverse=True)
            recent = []
            for t in rows[:10]:
                ok, warn = _task_ok(t.get("status"))
                recent.append({"start": int(t.get("starttime") or 0),
                               "end": int(t.get("endtime") or 0),
                               "ok": ok, "warn": warn,
                               "status": str(t.get("status") or "")[:80]})
            g["recent"] = recent
            g["ok_count"] = sum(1 for r in recent if r["ok"])
            g["fail_count"] = sum(1 for r in recent if not r["ok"] and r["status"])
            # The artifact is the evidence a backup exists: task history
            # alone must not turn a deleted or unsaved artifact into a
            # successful, covered backup. Task times are reported separately
            # as the latest run result.
            if rows:
                g["last_status"] = "ok" if recent[0]["ok"] else ("running" if not rows[0].get("status") else "failed")
            done = [t for t in rows if _task_ok(t.get("status"))[0]]
            if done:
                last = done[0]
                g["last_ok_end"] = int(last.get("endtime") or last.get("starttime") or 0)
            if g["last_ok"]:
                g["age_days"] = max(0, int((now - g["last_ok"]) // 86400))
                g["status"] = "stale" if g["age_days"] > warn_days else "ok"
            else:
                g["status"] = "none"

        summary = {"ok": 0, "stale": 0, "none": 0}
        for g in guests.values():
            summary[g["status"]] = summary.get(g["status"], 0) + 1
        out = {"guests": sorted(guests.values(), key=lambda g: g["vmid"]),
               "summary": summary, "warn_days": warn_days, "errors": errors,
               "fetched_at": now}
        st.cache["backup_coverage"] = (time.time(), out)
        return out

    # ---------------- 单台虚拟机详情（只读，按需） ----------------

    def guest_detail(self, rec, node, kind, vmid, timeframe="hour", force=False):
        """Everything the guest detail drawer shows: config, RRD curves,
        snapshots, recent tasks and last backup. Read-only; every block
        degrades independently so one 403 never blanks the whole page.
        """
        if kind not in ("qemu", "lxc"):
            return {"ok": False, "error": "unsupported kind"}
        if timeframe not in ("hour", "day", "week", "month", "year"):
            timeframe = "hour"
        st = self.state(rec)
        if force:
            st.reset_cache()
        key = "detail:%s:%s:%s:%s" % (node, kind, vmid, timeframe)
        hit = st.cache.get(key)
        if hit and time.time() - hit[0] < TTL["guest_detail"]:
            return hit[1]
        try:
            c = st.client_for()
        except Exception as e:
            return {"ok": False, "error": str(e)}
        base = "/api2/json/nodes/%s/%s/%s" % (node, kind, vmid)
        out = {"ok": True, "node": node, "type": kind, "vmid": int(vmid),
               "timeframe": timeframe, "errors": [], "fetched_at": int(time.time())}
        try:
            out["config"] = self._guest_config(c, base, kind)
        except pveclient.PVEUnauthorized:
            raise
        except pveclient.PVEPermission as e:
            out["config"] = None
            out["errors"].append("配置：%s" % e)
        except pveclient.PVEError as e:
            out["config"] = None
            out["errors"].append("配置：%s" % e)
        try:
            out["rrd"] = self._guest_rrd(c, node, kind, vmid, timeframe)
        except pveclient.PVEUnauthorized:
            raise
        except pveclient.PVEError as e:
            out["rrd"] = []
            out["errors"].append("曲线：%s" % e)
        try:
            rows = c.request(base + "/snapshot") or []
            snaps = []
            for r in rows:
                if not isinstance(r, dict):
                    continue
                name = r.get("name")
                if not name:
                    continue
                if name == "current":
                    # PVE lists "current" as the live state, not a snapshot.
                    continue
                snaps.append({"name": name, "time": r.get("snaptime") or 0,
                              "vmstate": bool(r.get("vmstate")),
                              "description": (r.get("description") or "")[:300]})
            snaps.sort(key=lambda s: s["time"], reverse=True)
            out["snapshots"] = snaps
        except pveclient.PVEUnauthorized:
            raise
        except pveclient.PVEError as e:
            out["snapshots"] = None
            out["errors"].append("快照：%s" % e)
        try:
            rows = c.request("/api2/json/nodes/%s/tasks?vmid=%s&limit=12"
                             % (node, vmid)) or []
            out["tasks"] = [{"type": r.get("type") or "", "id": r.get("id") or "",
                             "status": r.get("status") or "",
                             "starttime": r.get("starttime") or 0,
                             "endtime": r.get("endtime") or 0}
                            for r in rows if isinstance(r, dict)]
        except pveclient.PVEUnauthorized:
            raise
        except pveclient.PVEError as e:
            out["tasks"] = None
            out["errors"].append("任务：%s" % e)
        try:
            rows = c.request("/api2/json/nodes/%s/tasks?vmid=%s&typefilter=vzdump&limit=30"
                             % (node, vmid)) or []
            backups = []
            for r in rows:
                if not isinstance(r, dict):
                    continue
                ok, warn = _task_ok(r.get("status"))
                backups.append({"start": r.get("starttime") or 0,
                                "end": r.get("endtime") or 0,
                                "status": r.get("status") or "",
                                "ok": ok, "warn": warn})
            out["backups"] = backups
        except pveclient.PVEUnauthorized:
            raise
        except pveclient.PVEError as e:
            out["backups"] = None
            out["errors"].append("备份：%s" % e)
        st.cache[key] = (time.time(), out)
        return out

    def _guest_config(self, c, base, kind):
        """Normalised, read-only view of a guest's hardware configuration."""
        raw = c.request(base + "/config") or {}
        if not isinstance(raw, dict):
            raw = {}
        disks, nets = [], []
        if kind == "qemu":
            for key in sorted(raw):
                val = raw.get(key)
                if re.match(r"^(scsi|virtio|ide|sata|efidisk|tpmstate)\d+$", key):
                    parts = _cfg_pairs(val)
                    vol = parts[0][1] if parts and parts[0][0] == "_" else ""
                    opts = {k: v for k, v in parts if k != "_"}
                    if not vol and not opts:
                        continue
                    disks.append({"key": key, "volume": vol,
                                  "size": opts.get("size") or "",
                                  "format": opts.get("format") or "",
                                  "media": opts.get("media") or ""})
                elif re.match(r"^net\d+$", key):
                    parts = _cfg_pairs(val)
                    opts = {k: v for k, v in parts if k != "_"}
                    # "virtio=AA:BB:CC:DD:EE:FF,bridge=vmbr0" splits into a
                    # keyed pair whose key is the NIC model, not a bare token.
                    model, mac = "", ""
                    for mk, mv in parts:
                        if mk == "model":
                            model = mv
                        elif mk == "_":
                            if "=" in mv:
                                model, mac = mv.split("=", 1)
                            else:
                                model = mv
                        elif mk in ("virtio", "e1000", "e1000e", "rtl8139", "vmxnet3",
                                    "ne2k_pci", "pcnet"):
                            model, mac = mk, mv
                    nets.append({"key": key, "model": model, "mac": mac,
                                 "bridge": opts.get("bridge") or "",
                                 "tag": opts.get("tag") or "",
                                 "firewall": opts.get("firewall") == "1"})
            cpu = {"cores": raw.get("cores"), "sockets": raw.get("sockets"),
                   "type": raw.get("cpu") or "", "numa": raw.get("numa") == "1"}
            return {
                "name": raw.get("name") or "", "description": raw.get("description") or "",
                "cores": cpu["cores"], "sockets": cpu["sockets"], "cpu_type": cpu["type"],
                "numa": cpu["numa"], "memory_mb": raw.get("memory"),
                "balloon": raw.get("balloon"), "machine": raw.get("machine") or "",
                "bios": raw.get("bios") or "", "ostype": raw.get("ostype") or "",
                "vga": raw.get("vga") or "", "scsihw": raw.get("scsihw") or "",
                "boot": raw.get("boot") or "",
                "onboot": str(raw.get("onboot") if raw.get("onboot") is not None else "") == "1",
                "startup": raw.get("startup") or "", "tags": raw.get("tags") or "",
                "agent": raw.get("agent") or "", "disks": disks, "nets": nets,
            }
        # LXC
        for key in sorted(raw):
            if re.match(r"^(rootfs|mp\d+)$", key):
                parts = _cfg_pairs(raw.get(key))
                vol = parts[0][1] if parts and parts[0][0] == "_" else ""
                opts = {k: v for k, v in parts if k != "_"}
                disks.append({"key": key, "volume": vol,
                              "size": opts.get("size") or "",
                              "mountpoint": opts.get("mp") or ""})
            elif re.match(r"^net\d+$", key):
                opts = {k: v for k, v in _cfg_pairs(raw.get(key))}
                nets.append({"key": key, "model": opts.get("type") or "veth",
                             "mac": opts.get("hwaddr") or "",
                             "bridge": opts.get("bridge") or "",
                             "tag": opts.get("tag") or "",
                             "firewall": opts.get("firewall") == "1"})
        return {
            "name": raw.get("hostname") or "", "description": raw.get("description") or "",
            "cores": raw.get("cores"), "sockets": None, "cpu_type": "",
            "numa": False, "memory_mb": raw.get("memory"),
            "swap_mb": raw.get("swap"), "arch": raw.get("arch") or "",
            "ostype": raw.get("ostype") or "",
            "unprivileged": str(raw.get("unprivileged") if raw.get("unprivileged") is not None else "") == "1",
            "features": raw.get("features") or "",
            "onboot": str(raw.get("onboot") if raw.get("onboot") is not None else "") == "1",
            "startup": raw.get("startup") or "", "tags": raw.get("tags") or "",
            "disks": disks, "nets": nets,
        }

    def _guest_rrd(self, c, node, kind, vmid, timeframe):
        """Per-guest RRD points, normalised for LineChart."""
        rows = c.request("/api2/json/nodes/%s/%s/%s/rrddata?timeframe=%s&cf=AVERAGE"
                         % (node, kind, vmid, timeframe)) or []
        pts = []
        for r in rows:
            if not isinstance(r, dict) or r.get("time") is None:
                continue
            cpu = r.get("cpu")
            mem = r.get("mem")
            maxmem = r.get("maxmem")
            pts.append({
                "time": r.get("time"),
                "cpu": None if cpu is None else round(float(cpu) * 100, 2),
                "mem": None if mem is None else mem,
                "mem_pct": (round(float(mem) / float(maxmem) * 100, 2)
                            if mem is not None and maxmem else None),
                "diskread": r.get("diskread"), "diskwrite": r.get("diskwrite"),
                "netin": r.get("netin"), "netout": r.get("netout"),
            })
        return pts

    # ---------------- 多服务器总览（只读） ----------------

    def fleet_card(self, rec, force=False):
        """One compact card for the fleet view.

        A slim collection: cluster/resources + nodes status + storages +
        tasks, the same sources the dashboard uses for numbers and alerts.
        No RRD, no disks/SMART, no services or HA here, so a card costs a
        couple of requests instead of the whole dashboard snapshot. It never
        takes the global SNAP_LOCK, so the fleet view cannot block or be
        blocked by the main 10-second poll. Cached 30 s per server.
        """
        sid = rec.get("id")
        st = self.state(rec)
        now = time.time()
        hit = st.cache.get("fleet")
        if hit and not force and now - hit[0] < TTL["fleet"]:
            return hit[1]
        try:
            snap = self._fleet_snapshot(st, rec)
        except pveclient.PVEUnauthorized as e:
            st.auth_failed = True
            st.auth_error = str(e)
            return {"id": rec.get("id"), "name": rec.get("name") or rec.get("host"),
                    "host": rec.get("host"), "port": rec.get("port"),
                    "online": False, "stale": False, "auth_failed": True,
                    "error": str(e), "fetched_at": 0, "nodes_total": 0,
                    "nodes_online": 0, "guests_running": 0, "guests_stopped": 0,
                    "cpu_max": None, "mem_max": None, "storage_max": None,
                    "alert_count": 0, "alerts": [], "errors": [str(e)]}
        except Exception as e:
            return {"id": rec.get("id"), "name": rec.get("name") or rec.get("host"),
                    "host": rec.get("host"), "port": rec.get("port"),
                    "online": False, "stale": False, "auth_failed": False,
                    "error": str(e), "fetched_at": 0, "nodes_total": 0,
                    "nodes_online": 0, "guests_running": 0, "guests_stopped": 0,
                    "cpu_max": None, "mem_max": None, "storage_max": None,
                    "alert_count": 0, "alerts": [], "errors": [str(e)]}
        card = fleet_card_from_snapshot(rec, snap)
        card["online"] = True
        card["stale"] = False
        card["auth_failed"] = False
        card["fetched_at"] = int(time.time())
        st.cache["fleet"] = (time.time(), card)
        return card

    def _fleet_snapshot(self, st, rec):
        """Compact snapshot for one server; raises on auth failure."""
        c = st.client_for()
        cfg = self.store.settings()
        snap = {"server": {"id": rec.get("id"), "name": rec.get("name") or rec.get("host")},
                "ok": True, "stale": False, "errors": [],
                "meta": {"fetched_at": int(time.time()), "auth_failed": False}}
        try:
            snap["cluster"] = self._cached(st, "cluster", lambda: self._fetch_cluster(c))
        except pveclient.PVEUnauthorized:
            raise
        except pveclient.PVEError as e:
            snap["cluster"] = {"nodes": [], "quorate": None, "name": ""}
            snap["errors"].append(str(e))
        names = [n.get("node") for n in snap["cluster"].get("nodes") or [] if n.get("node")]

        def one_node(n):
            return self._cached(st, "n:" + n, lambda nn=n: self._fetch_node_status(c, nn))

        def one_guests(n):
            return self._cached(st, "g:" + n, lambda nn=n: self._fetch_guests(c, nn))

        def one_storages(n):
            return self._cached(st, "s:" + n, lambda nn=n: self._fetch_storages(c, nn))

        def one_tasks(n):
            return self._cached(st, "t:" + n, lambda nn=n: self._fetch_tasks(c, nn))

        nodes, guests, storages, tasks = [], [], [], []
        if len(names) > 1:
            # Own executor: the fleet view must not queue behind (or delay) the
            # dashboard's per-server pool.
            futs = {}
            pool = concurrent.futures.ThreadPoolExecutor(
                max_workers=min(8, len(names) * 4))
            try:
                for n in names:
                    futs["n:" + n] = pool.submit(one_node, n)
                    futs["g:" + n] = pool.submit(one_guests, n)
                    futs["s:" + n] = pool.submit(one_storages, n)
                    futs["t:" + n] = pool.submit(one_tasks, n)
                results = {}
                for k, fut in futs.items():
                    try:
                        results[k] = fut.result()
                    except pveclient.PVEUnauthorized:
                        raise
                    except pveclient.PVEError as e:
                        snap["errors"].append("%s：%s" % (k, e))
            finally:
                pool.shutdown(wait=False)
        else:
            results = {}
            for n in names:
                for prefix, fn in (("n:", one_node), ("g:", one_guests),
                                   ("s:", one_storages), ("t:", one_tasks)):
                    try:
                        results[prefix + n] = fn(n)
                    except pveclient.PVEUnauthorized:
                        raise
                    except pveclient.PVEError as e:
                        snap["errors"].append("%s%s：%s" % (prefix, n, e))
        for k, val in results.items():
            if k.startswith("n:"):
                nodes.append(val)
            elif k.startswith("g:"):
                guests.extend(val)
            elif k.startswith("s:"):
                storages.extend(val)
            elif k.startswith("t:"):
                tasks.extend(val)
        try:
            res = self._cached(st, "resources", lambda: self._fetch_resources(c))
        except pveclient.PVEUnauthorized:
            raise
        except pveclient.PVEError as e:
            res = {"guests": {}, "storages": {}}
            snap["errors"].append(str(e))
        for g in guests:
            extra = (res.get("guests") or {}).get((g.get("node"), g.get("vmid")))
            if extra:
                for k, v in extra.items():
                    if v is not None:
                        g[k] = v
        for s in storages:
            extra = (res.get("storages") or {}).get((s.get("node"), s.get("storage")))
            if extra and not s.get("total") and extra.get("total"):
                s["total"] = extra["total"]
                s["used"] = extra.get("used") or 0
                s["frac"] = float(s["used"]) / s["total"] if s["total"] else 0.0
        snap["nodes"] = nodes
        snap["guests"] = guests
        snap["storages"] = storages
        snap["tasks"] = sorted(tasks, key=lambda t: t.get("starttime") or 0, reverse=True)
        snap["services"] = []
        snap["rrd"] = []
        snap["disks"] = []
        snap["smart"] = []
        gaps = self._optional(st, c, "/api2/json/cluster/backup-info/not-backed-up", []) or []
        index = {g.get("vmid"): g for g in guests}
        snap["backup_gaps"] = [
            {"vmid": g.get("vmid"),
             "name": (index.get(g.get("vmid")) or {}).get("name") or "",
             "node": (index.get(g.get("vmid")) or {}).get("node") or "",
             "type": g.get("type") or ""}
            for g in gaps if isinstance(g, dict)]
        # Alerts use the same rules as the dashboard. SMART and backup coverage
        # are not collected for this slim card, so only node / storage / memory /
        # backup-gap / backup-task alerts appear here.
        visible, _ignored = self._visible_alerts(
            self._alerts(snap, cfg), (cfg.get("ignored_alerts") or {}).get(rec.get("id")))
        snap["alerts"] = visible
        return snap

    def fleet_cards(self, recs, force=False):
        """All server cards in parallel, one short timeout budget per server."""
        if not recs:
            return []
        out = []
        with concurrent.futures.ThreadPoolExecutor(max_workers=min(8, len(recs))) as pool:
            futs = [pool.submit(self.fleet_card, r, force) for r in recs]
            for f in futs:
                try:
                    out.append(f.result())
                except Exception as e:
                    out.append({"id": "", "name": "", "host": "", "port": 8006,
                                "online": False, "error": str(e), "fetched_at": 0,
                                "alert_count": 0, "alerts": []})
        return out

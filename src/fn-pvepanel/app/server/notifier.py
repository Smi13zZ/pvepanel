#!/usr/bin/env python3
"""notifier.py - turns collector alerts into pushed messages.

Two rules keep this from becoming a second monitoring engine:

1. **It watches the same alert list the UI shows.** If a condition is not worth
   a row in the panel it is not worth a push, and the two can never disagree.
2. **It never repeats itself.** Each event carries a key; once fired, the key is
   suppressed for `COOLDOWN` seconds (and re-armed when the condition clears),
   so a disk that stays at 91% does not page every poll.

The alert text is already localised-ish in the collector (Chinese, with the
numbers embedded). Pushes are sent in the panel's current language when the
event has a translation, otherwise the collector's text is used verbatim - that
keeps this module independent of the i18n table on the server side.
"""

import json
import os
import threading
import time
import uuid

try:
    import store as store_mod
except Exception:  # pragma: no cover - store is always shipped next to this file
    store_mod = None

#: Delivery records: one entry per push attempt, newest first.
#:
#: The point is answering "did it actually go out, and what did it say" without
#: reading the service log - a webhook that silently 404s is invisible otherwise.
#: The body is kept (that is the whole value of the record) but channel secrets
#: never are: they live in config.json / servers.json only, and this file is
#: written 0600 next to them. Ring buffered, atomic replace, corrupt file = empty.
NOTIFY_LOG_NAME = "notify-log.json"
NOTIFY_LOG_MAX = 300
NOTIFY_LOG_BODY = 600
NOTIFY_LOG_LOCK = threading.Lock()

#: Which release has already been announced. Persisted, because the background
#: version poll runs in a long-lived process but the process itself does not:
#: an in-memory marker forgets on every restart (and every upgrade), so the same
#: release gets announced again out of nowhere. 0600 next to the config.
NOTIFY_STATE_NAME = "notify-state.json"
NOTIFY_STATE_LOCK = threading.Lock()


def notify_state_path(var_dir):
    return os.path.join(var_dir, NOTIFY_STATE_NAME) if var_dir else ""


def load_notify_state(var_dir):
    """The small persisted notify bookkeeping. Missing or broken file = {}."""
    path = notify_state_path(var_dir)
    if not path:
        return {}
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def save_notify_state(var_dir, state):
    """Atomic write, same reasoning as the delivery log: no half file."""
    path = notify_state_path(var_dir)
    if not path:
        return False
    try:
        os.makedirs(var_dir, exist_ok=True)
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8", newline="\n") as f:
            json.dump(state if isinstance(state, dict) else {}, f,
                      ensure_ascii=False, indent=1)
            f.flush()
            try:
                os.fsync(f.fileno())
            except OSError:
                pass
        try:
            os.chmod(tmp, 0o600)
        except OSError:
            pass
        os.replace(tmp, path)
        return True
    except OSError:
        return False


def notify_log_path(var_dir):
    return os.path.join(var_dir, NOTIFY_LOG_NAME) if var_dir else ""


def load_notify_log(var_dir):
    """Every stored record, newest first. A missing or damaged file is empty."""
    path = notify_log_path(var_dir)
    if not path:
        return []
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return []
    recs = data.get("records") if isinstance(data, dict) else data
    if not isinstance(recs, list):
        return []
    return [r for r in recs if isinstance(r, dict)]


def _save_notify_log(var_dir, records):
    """Atomic write: a crash mid-save must not destroy the whole history."""
    path = notify_log_path(var_dir)
    if not path:
        return False
    try:
        os.makedirs(var_dir, exist_ok=True)
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8", newline="\n") as f:
            json.dump({"records": records}, f, ensure_ascii=False, indent=1)
            f.flush()
            try:
                os.fsync(f.fileno())
            except OSError:
                pass
        try:
            os.chmod(tmp, 0o600)
        except OSError:
            pass
        os.replace(tmp, path)
        return True
    except OSError:
        return False


def clear_notify_log(var_dir):
    with NOTIFY_LOG_LOCK:
        return _save_notify_log(var_dir, [])


def record_delivery(var_dir, channel, title, body, event, ok, detail=""):
    """Append one attempt. Called for successes and failures alike."""
    ch = channel if isinstance(channel, dict) else {}
    rec = {
        "id": uuid.uuid4().hex[:12],
        "at": int(time.time()),
        "event": str(event or "manual"),
        "channel": str(ch.get("name") or ch.get("type") or "")[:80],
        "channel_id": str(ch.get("id") or "")[:40],
        "type": str(ch.get("type") or "")[:40],
        "ok": bool(ok),
        "detail": str(detail or "")[:300],
        "title": str(title or "")[:200],
        "body": str(body or "")[:NOTIFY_LOG_BODY],
    }
    with NOTIFY_LOG_LOCK:
        recs = load_notify_log(var_dir)
        recs.insert(0, rec)
        del recs[NOTIFY_LOG_MAX:]
        _save_notify_log(var_dir, recs)
    return rec


# key -> (cooldown seconds, re-arm delay)
COOLDOWN = {
    "node_offline": 600,
    "storage_full": 6 * 3600,
    "disk_temp": 3600,
    "disk_health": 6 * 3600,
    "backup_failed": 3 * 3600,
    "backup_missing": 12 * 3600,
    "load_high": 1800,
    "mem_high": 1800,
    "sub_due": 24 * 3600,
    "auth_failed": 3600,
    # 停机/恢复是一对会来回切换的状态，冷却不能太长，否则「又停了」收不到。
    "guest_stopped": 300,
    "update_available": 24 * 3600,
    # 告警恢复通知：同一实体的恢复消息至少间隔 60 秒，避免抖动刷屏。
    "alert_recovered": 60,
}

# How the collector's alert titles map onto the event keys the settings page
# offers. A title that is not here is a UI-only alert and is never pushed.
TITLE_TO_EVENT = {
    "节点离线": "node_offline",
    "存储水位": "storage_full",
    "磁盘温度过高": "disk_temp",
    "磁盘温度偏高": "disk_temp",
    "磁盘 SMART 异常": "disk_health",
    "备份任务失败": "backup_failed",
    "虚拟机无备份": "backup_missing",
    "负载偏高": "load_high",
    "内存紧张": "mem_high",
    "订阅即将到期": "sub_due",
    "订阅已过期": "sub_due",
}

# One push carries both languages instead of picking one: the panel's UI
# language is a per-browser preference, while the phone it is pushed to belongs
# to a person who may read either. Sending "中文 / English" costs one extra line
# and removes a whole class of "I set the panel to English but the alerts are
# still Chinese" confusion.
HEADLINE = {
    "node_offline": ("节点离线", "Node offline"),
    "storage_full": ("存储将满", "Storage filling up"),
    "disk_temp": ("磁盘温度高", "Disk running hot"),
    "disk_health": ("磁盘健康异常", "Disk health problem"),
    "backup_failed": ("备份失败", "Backup failed"),
    "backup_missing": ("虚拟机无备份", "Guest without backup"),
    "load_high": ("负载偏高", "High load"),
    "mem_high": ("内存紧张", "Memory pressure"),
    "sub_due": ("订阅到期", "Subscription due"),
    "auth_failed": ("Token 失效", "Token invalid"),
    # 这两个事件以前只有开关没有发送方，标题也就一直没进这张表；
    # 现在补上，否则 push_update / push_guest_stopped 取不到标题。
    "update_available": ("有新版本", "Update available"),
    "guest_stopped": ("虚拟机停机", "Guest stopped"),
    "alert_recovered": ("告警恢复", "Alert resolved"),
}

# collector 的告警 key 与通知事件 key 的对应：忽略表里存的是前者，
# 通知开关里用的是后者。
COLLECTOR_TO_EVENT = {
    "storage_high": "storage_full",
    "disk_temp": "disk_temp",
    "disk_health": "disk_health",
    "backup_missing": "backup_missing",
    "backup_failed": "backup_failed",
    "load_high": "load_high",
    "mem_high": "mem_high",
    "node_offline": "node_offline",
    "sub_due": "sub_due",
}

# 恢复通知正文里用的说法：比「XX 告警已恢复」更具体，读起来不像系统术语。
RECOVERED = {
    "node_offline": ("节点恢复在线", "Node back online"),
    "storage_full": ("存储水位恢复正常", "Storage usage back to normal"),
    "disk_temp": ("磁盘温度恢复正常", "Disk temperature back to normal"),
    "disk_health": ("磁盘健康告警已解除", "Disk health alert cleared"),
    "backup_failed": ("备份失败告警已解除", "Backup failure alert cleared"),
    "backup_missing": ("虚拟机备份覆盖已恢复", "Backup coverage restored"),
    "load_high": ("负载恢复正常", "Load back to normal"),
    "mem_high": ("内存压力解除", "Memory pressure relieved"),
    "sub_due": ("订阅到期提醒已解除", "Subscription alert cleared"),
    "auth_failed": ("Token 已恢复可用", "Token is valid again"),
    "guest_stopped": ("虚拟机已重新运行", "Guest is running again"),
}


def alert_entity(key, params):
    """Stable identity of one alert, independent of the numbers in its text.

    The old dedupe key embedded the rendered detail ("local 已用 87%"), so a
    percentage ticking from 87 to 88 looked like a brand new alert and reset
    the cooldown. Identity is event + subject; the numbers only decorate.
    """
    p = params if isinstance(params, dict) else {}
    key = COLLECTOR_TO_EVENT.get(key, key)
    if key == "node_offline":
        return "node:%s" % (p.get("node") or "")
    if key == "storage_full":
        return "storage:%s/%s" % (p.get("node") or "", p.get("storage") or "")
    if key in ("disk_temp", "disk_health"):
        return "disk:%s:%s" % (p.get("node") or "", p.get("dev") or "")
    if key == "backup_failed":
        return "backup:%s:%s" % (p.get("node") or "", p.get("vmid") or "")
    if key == "backup_missing":
        return "backup_missing"
    if key in ("load_high", "mem_high", "sub_due"):
        return "%s:%s" % (key, p.get("node") or "")
    return key


def format_duration(seconds, lang="zh"):
    """Human duration for recovery notices. Negative/unknown -> a dash."""
    try:
        sec = int(max(0, float(seconds)))
    except (TypeError, ValueError):
        sec = 0
    if lang == "en":
        if sec < 60:
            return "less than a minute"
        if sec < 3600:
            return "%d min" % (sec // 60)
        if sec < 86400:
            return "%d h %d min" % (sec // 3600, (sec % 3600) // 60)
        return "%d d %d h" % (sec // 86400, (sec % 86400) // 3600)
    if sec < 60:
        return "不到1分钟"
    if sec < 3600:
        return "%d分钟" % (sec // 60)
    if sec < 86400:
        return "%d小时%d分钟" % (sec // 3600, (sec % 3600) // 60)
    return "%d天%d小时" % (sec // 86400, (sec % 86400) // 3600)


# --------------------------------------------------------------------------
# 按语言渲染正文
# --------------------------------------------------------------------------
#: collector 每条告警都带 (key, params) 这两份结构化数据，所以正文可以在这里
#: 按界面语言重新拼出来，而不是直接用 collector 的中文 detail。
#:
#: 中英两侧都不带节点名：正文第一行的「服务器：」已经写过了，重复一遍在手机上
#: 正好把真正的信息挤下去。中文侧还负责去掉「3 台」这类数字与量词之间的空格。
DETAIL_EN = {
    "perm": lambda p: "Some data is unreadable; check that PVEAuditor is granted "
                      "on / with Propagate checked",
    "node_offline": lambda p: "Node is offline",
    "no_quorum": lambda p: "The cluster has lost quorum; writes will be rejected",
    "storage_high": lambda p: "%s is %.0f%% full" % (
        p.get("storage", ""), float(p.get("pct") or 0)),
    "load_high": lambda p: "1-minute load %s across %d cores" % (
        p.get("load", ""), int(p.get("cores") or 0)),
    "mem_high": lambda p: "Memory is %.0f%% used" % float(p.get("pct") or 0),
    "backup_missing": lambda p: "%d guest(s) not covered by any backup job: %s"
        % (int(p.get("count") or 0), p.get("names", "")),
    "backup_failed": lambda p: "Backup of %s failed" % p.get("vmid", ""),
    "disk_temp": lambda p: "%s at %d°C" % (p.get("dev", ""), int(p.get("temp") or 0)),
    "disk_health": lambda p: "%s reports %s" % (p.get("dev", ""), p.get("health", "")),
    "sub_due_expired": lambda p: "Subscription has expired",
    "sub_due_soon": lambda p: "Subscription expires in %d days" % int(p.get("days") or 0),
    "auth_failed": lambda p: "The token is invalid or expired; polling has stopped.",
    "update_available": lambda p: "Installed %s, latest %s." % (
        p.get("current", ""), p.get("latest", "")),
    "guest_stopped": lambda p: "Guest %s (VMID %s) is stopped." % (
        p.get("name", ""), p.get("vmid", "")),
}


#: 中文正文也按 (key, params) 重新拼，而不是直接用 collector 的 detail。
#:
#: 两个原因：
#: 1. detail 里带着节点名（「pve9 不在线」），而推送正文第一行已经是
#:    「服务器：pve9」—— 同一条消息里出现两遍，手机通知只有两三行可见，
#:    重复的那几个字正好把真正的信息挤下去。
#: 2. detail 里数字与中文单位之间带空格（「3 台」「1 分钟」），中文读起来
#:    不该有那个空格。
DETAIL_ZH = {
    "perm": lambda p: "部分数据无法读取，请确认 PVEAuditor 授在 / 并勾选「继承」",
    "node_offline": lambda p: "节点不在线",
    "no_quorum": lambda p: "集群失去仲裁，写操作会被拒绝",
    "storage_high": lambda p: "%s 已用 %.0f%%" % (
        p.get("storage", ""), float(p.get("pct") or 0)),
    "load_high": lambda p: "1分钟负载 %s（%d核）" % (
        p.get("load", ""), int(p.get("cores") or 0)),
    "mem_high": lambda p: "内存已用 %.0f%%" % float(p.get("pct") or 0),
    "backup_missing": lambda p: "%d台未被任何备份任务覆盖：%s"
        % (int(p.get("count") or 0), p.get("names", "")),
    "backup_failed": lambda p: "%s 备份失败" % p.get("vmid", ""),
    "disk_temp": lambda p: "%s 达 %d°C" % (p.get("dev", ""), int(p.get("temp") or 0)),
    "disk_health": lambda p: "%s 报告 %s" % (p.get("dev", ""), p.get("health", "")),
    "sub_due_expired": lambda p: "订阅已过期",
    "sub_due_soon": lambda p: "%d天后到期" % int(p.get("days") or 0),
    "auth_failed": lambda p: "Token 无效或已过期，面板已停止轮询。",
    "guest_stopped": lambda p: "虚拟机 %s（VMID %s）已停机。" % (
        p.get("name", ""), p.get("vmid", "")),
}


def detail_zh(key, params, fallback=""):
    """按事件 key 与参数拼一句中文；没有对应模板时用 fallback。"""
    fn = DETAIL_ZH.get(str(key or ""))
    if fn is None:
        return str(fallback or "")
    try:
        return fn(params if isinstance(params, dict) else {})
    except (TypeError, ValueError):
        return str(fallback or "")


def detail_en(key, params, fallback=""):
    """按事件 key 与参数拼一句英文；没有对应模板时用 fallback（可能仍是中文）。"""
    fn = DETAIL_EN.get(str(key or ""))
    if fn is None:
        return str(fallback or "")
    try:
        return fn(params if isinstance(params, dict) else {})
    except (TypeError, ValueError):
        return str(fallback or "")


def normalize_lang(lang):
    """把任意写法收敛成 'zh' 或 'en'；空值按中文。"""
    text = str(lang or "").strip().lower()
    return "en" if text.startswith("en") else "zh"


def render(zh_title, en_title, zh_lines, en_lines, lang="zh"):
    """按语言挑一套标题与正文，返回 (title, body)。"""
    if normalize_lang(lang) == "en":
        title, lines_ = en_title, en_lines
    else:
        title, lines_ = zh_title, zh_lines
    body = "\n".join(str(line) for line in (lines_ or []) if line is not None)
    return str(title or ""), body.strip()


#: 所有推送标题的统一前缀。不带方括号：手机通知横幅本来就会截断，
#: 多一个符号就少一个字。
PREFIX = "PVEpanel"


def alert_message(head_zh, head_en, server, content_zh, content_en, lang="zh",
                  when=""):
    """一条告警的固定排版，返回 (title, body)。

    标题只写「PVEpanel + 事件名」，正文固定三行：服务器 / 内容 / 时间。

    为什么服务器放进正文而不是标题：管着多个集群时标题会变成
    「PVEpanel pve9 节点离线」，手机横幅上事件名被挤掉，只看得到机器名 ——
    恰恰是「出了什么事」先看不见。
    """
    lang = normalize_lang(lang)
    when = when or time.strftime("%Y-%m-%d %H:%M:%S")
    server = str(server or "").strip()
    if lang == "en":
        title = "%s %s" % (PREFIX, head_en)
        lines = ["Server: %s" % (server or "-"),
                 "Content: %s" % (content_en or head_en),
                 "Time: %s" % when]
    else:
        title = "%s %s" % (PREFIX, head_zh)
        lines = ["服务器：%s" % (server or "未命名"),
                 "内容：%s" % (content_zh or head_zh),
                 "时间：%s" % when]
    return title, "\n".join(lines)

class Notifier:
    def __init__(self, store, notify_mod, log, var_dir=None):
        self.store = store
        self.notify = notify_mod
        self.log = log
        # Where notify-log.json lives. Falling back to the store's var_dir keeps
        # existing call sites working without threading a new argument through.
        self.var_dir = str(var_dir or getattr(store, "var_dir", "") or "")
        self._last = {}
        self._armed = {}
        self._lock = threading.Lock()
        self._seen_servers = {}
        # 虚拟机上一轮的运行状态：{server_label: {vmid: {node, name, status}}}
        self._guest_states = {}
        self._guest_lock = threading.Lock()
        # 已经推送过停机的虚拟机：{server_label: {vmid: since_epoch}}，
        # 重新运行且开启「告警恢复」时据此补发一条恢复通知。
        self._guest_stop_notified = {}
        # 告警状态机：{server_label: {"alerts": {entity: {...}}, "auth": {...}}}。
        # 懒加载自 notify-state.json；进程重启后仍认得「这条告警之前推过」，
        # 恢复通知不会因为重启而丢失或重复。
        self._alert_states = None
        self._state_lock = threading.RLock()
        self._observe_lock = threading.Lock()

    def _load_alert_states(self):
        with self._state_lock:
            if self._alert_states is None:
                data = load_notify_state(self.var_dir)
                raw = data.get("alert_states")
                out = {}
                if isinstance(raw, dict):
                    for label, item in raw.items():
                        if not isinstance(item, dict):
                            continue
                        alerts = item.get("alerts") if isinstance(item.get("alerts"), dict) else {}
                        auth = item.get("auth") if isinstance(item.get("auth"), dict) else {}
                        if alerts or auth:
                            out[str(label)] = {"alerts": dict(alerts), "auth": dict(auth)}
                self._alert_states = out
            return self._alert_states

    def _save_alert_states(self):
        if not self.var_dir:
            return
        with NOTIFY_STATE_LOCK:
            state = load_notify_state(self.var_dir)
            with self._state_lock:
                state["alert_states"] = self._alert_states or {}
            save_notify_state(self.var_dir, state)

    def _in_maintenance(self, snap, now=None):
        """True when this server's maintenance window is active right now."""
        if store_mod is None:
            return False
        sid = str((snap.get("server") or {}).get("id") or "")
        if not sid:
            return False
        try:
            cfg = self.store.settings()
            wins = store_mod.maintenance_windows_map(cfg.get("maintenance_windows"))
            return store_mod.maintenance_active(wins.get(sid), now=now)
        except Exception:
            return False

    @staticmethod
    def _alert_identity(alert):
        """(collector key, event key, params) for one collector alert row."""
        alert = alert if isinstance(alert, dict) else {}
        ckey = str(alert.get("key") or "").strip()
        if not ckey:
            ckey = TITLE_TO_EVENT.get(alert.get("title") or "", "")
        event = COLLECTOR_TO_EVENT.get(ckey, ckey)
        params = alert.get("params") if isinstance(alert.get("params"), dict) else {}
        return ckey, event, params

    def _compose_alert(self, ckey, event, alert, label, lang, stamp):
        head = HEADLINE.get(event)
        zh_head = head[0] if head else (alert.get("title") or event)
        en_head = head[1] if head else (alert.get("title") or event)
        # 英文正文按 (key, params) 重新拼，不再把中文 detail 抄进英文段。
        # collector 的告警 key 与通知事件 key 不完全相同：存储水位是
        # storage_high，通知开关叫 storage_full。翻译表用的是 collector 的
        # key，这里必须把两者对上，否则英文段会退回中文原句。
        params = alert.get("params") if isinstance(alert.get("params"), dict) else {}
        detail_key = ckey
        if event == "sub_due":
            days = int(params.get("days") or 0)
            detail_key = "sub_due_expired" if days <= 0 else "sub_due_soon"
        zh_detail = detail_zh(detail_key, params, alert.get("detail") or "")
        en_detail = detail_en(detail_key, params, zh_detail)
        return alert_message(zh_head, en_head, label, zh_detail, en_detail, lang, stamp)

    def _compose_recovery(self, rec, label, lang, stamp, now):
        event = rec.get("event") or ""
        head = RECOVERED.get(event) or HEADLINE.get(event) or (event, event)
        secs = max(0, int(now) - int(rec.get("since") or now))
        dur_zh = format_duration(secs, "zh")
        dur_en = format_duration(secs, "en")
        return alert_message(
            "告警恢复", "Alert resolved", label,
            "%s（持续 %s）" % (head[0], dur_zh),
            "%s (lasted %s)" % (head[1], dur_en),
            lang, stamp)

    def _push_recovery(self, rec, label, lang, stamp, now, key=""):
        title, body = self._compose_recovery(rec, label, lang, stamp, now)
        sent = self.push("alert_recovered", title, body)
        if sent:
            self.log("alert %s recovered for %s (%s)" % (
                rec.get("event") or rec.get("ckey") or key, label,
                format_duration(int(now) - int(rec.get("since") or now), "en")))
        return sent

    def _enabled(self, event):
        cfg = self.store.settings()
        if not cfg.get("notify_enabled"):
            return False
        events = cfg.get("notify_events") or {}
        return bool(events.get(event))

    def _channels(self):
        cfg = self.store.settings()
        out = []
        for ch in cfg.get("notify_channels") or []:
            if ch.get("enabled") is False:
                continue
            # 渠道字段分两处存：早期版本把 url 放在顶层，现在的结构是
            # {type, name, config:{url, headers}}。只看顶层的话，
            # 每一个自定义 Webhook 渠道都会被静默跳过 —— 通知等于全哑了，
            # 而界面上渠道显示得好好的，完全看不出问题。
            ctype = str(ch.get("type") or "")
            cfg_inner = ch.get("config") if isinstance(ch.get("config"), dict) else {}
            url = str(ch.get("url") or cfg_inner.get("url") or "").strip()
            if ctype == "webhook" and not url:
                continue
            out.append(ch)
        return out

    def _unarm(self, key):
        """撤掉某个事件 key 的冷却。

        停机通知必须这样做：一台机器停机后用户开机、过一会又停了，
        如果冷却记录还留着，第二次停机就永远收不到通知 —— 而「又停了」
        恰恰是最该知道的事。恢复运行时撤防，等于重新布防。
        """
        with self._lock:
            self._last.pop(key, None)

    def _allowed(self, key):
        now = time.time()
        # 冷却秒数按「事件名」查，而 key 可能是 "event:label:vmid" 这种复合键
        # （停机通知就是这样）。直接拿复合键查表永远查不到，会一律落到 3600 秒。
        event = str(key or "").split(":", 1)[0]
        cooldown = COOLDOWN.get(event, 3600)
        with self._lock:
            last = self._last.get(key, 0)
            if now - last < cooldown:
                return False
            self._last[key] = now
            return True

    def push(self, event, title, body):
        """Send one message to every configured channel.

        Every attempt is written to the delivery log whether it succeeded or
        not, so the settings page can answer "did it go out" without anyone
        tailing the service log.
        """
        if self.notify is None:
            return 0
        channels = self._channels()
        if not channels:
            return 0
        sent = 0
        for ch in channels:
            ok = False
            detail = ""
            try:
                ok, detail = self.notify.send(ch, title, body)
            except Exception as e:
                # A channel that raises is a failure like any other; the record
                # must still say something went wrong for this destination.
                detail = "exception: %s" % (e,)
                self.log("notify %s failed: %s" % (ch.get("type"), e))
            if ok:
                sent += 1
            else:
                self.log("notify %s rejected: %s" % (ch.get("type"), detail))
            try:
                record_delivery(self.var_dir, ch, title, body, event, ok, detail)
            except Exception as e:  # noqa: BLE001 - logging must never break a push
                self.log("delivery record failed: %r" % (e,))
        self.log("notified [%s] to %d/%d channels" % (event, sent, len(channels)))
        return sent

    def observe(self, snap, server_name=""):
        """Feed one snapshot in; push whatever crossed a threshold.

        Called from the same refresh path the UI uses, so there is no extra
        polling traffic and the alerts a user sees are exactly the ones that
        were pushed.
        """
        if not self.store.settings().get("notify_enabled"):
            return
        label = server_name or (snap.get("server") or {}).get("name") or ""
        stamp = time.strftime("%Y-%m-%d %H:%M:%S")
        lang = self._ui_lang()
        now = time.time()
        meta = snap.get("meta") if isinstance(snap.get("meta"), dict) else {}
        auth_failed = bool(meta.get("auth_failed"))
        # A failed or stale snapshot is not evidence that anything recovered:
        # the alert list it carries is the last good one, or empty.
        trustworthy = (snap.get("ok") is not False and not snap.get("stale")
                       and not auth_failed)
        maintenance = self._in_maintenance(snap, now=now)

        with self._observe_lock:
            states = self._load_alert_states()
            entry = states.get(label)
            if entry is None:
                entry = {"alerts": {}, "auth": {}}
                states[label] = entry
            changed = False

            if auth_failed:
                if self._enabled("auth_failed"):
                    if self._allowed("auth_failed:%s" % label):
                        head = HEADLINE["auth_failed"]
                        title, body = alert_message(
                            head[0], head[1], label,
                            detail_zh("auth_failed", {"node": label}),
                            detail_en("auth_failed", {"node": label}),
                            lang, stamp)
                        sent = self.push("auth_failed", title, body)
                        if sent:
                            entry["auth"] = {"since": int(now), "notified": True}
                            changed = True
                        else:
                            self._unarm("auth_failed:%s" % label)
                # Alerts from a dead token are meaningless; leave their state
                # alone so they neither fire nor resolve on this snapshot.
                if changed:
                    self._save_alert_states()
                return

            if not trustworthy:
                # Stale/ok=false snapshot: keep the state untouched. Recovery
                # must only be declared from a fresh successful collection.
                return

            # ---- auth recovered ----
            auth = entry.get("auth") or {}
            if auth.get("notified"):
                entry["auth"] = {}
                changed = True
                if (not maintenance and self._enabled("alert_recovered")
                        and self._allowed("alert_recovered:%s:auth" % label)):
                    rec = {"event": "auth_failed", "since": auth.get("since") or now}
                    if self._push_recovery(rec, label, lang, stamp, now, "auth"):
                        self.log("alert auth_failed recovered for %s" % label)

            # ---- current alerts ----
            ignored = set((snap.get("alerts_ignored") or {}).keys())
            seen = set()
            muted_keys = set()
            for alert in snap.get("alerts") or []:
                if not isinstance(alert, dict):
                    continue
                ckey, event, params = self._alert_identity(alert)
                if not event:
                    continue
                # UI-only alerts (permission hint, lost quorum) have no push
                # event at all; tracking them would only grow the state file.
                if event not in HEADLINE:
                    continue
                entity = alert_entity(ckey, params)
                dedupe = "%s:%s:%s" % (event, label, entity)
                seen.add(entity)
                prev = entry["alerts"].get(entity)
                if prev is None:
                    prev = {"event": event, "ckey": ckey, "since": int(now),
                            "notified": False}
                    entry["alerts"][entity] = prev
                    changed = True
                else:
                    # keep the original start time; refresh the payload keys
                    if prev.get("event") != event or prev.get("ckey") != ckey:
                        prev["event"] = event
                        prev["ckey"] = ckey
                        changed = True
                if maintenance or not self._enabled(event):
                    # Silent window: the entity is still tracked so that after
                    # the window a still-present alert pushes normally, and a
                    # new alert never steals the cooldown during the window.
                    # Maintenance also clears the cooldown so the alert is not
                    # left muted after the window ends.
                    if maintenance:
                        self._unarm(dedupe)
                    if not self._enabled(event):
                        muted_keys.add(ckey)
                    continue
                if not self._allowed(dedupe):
                    continue
                title, body = self._compose_alert(ckey, event, alert, label, lang, stamp)
                sent = self.push(event, title, body)
                if sent:
                    if not prev.get("notified"):
                        prev["notified"] = True
                        changed = True
                else:
                    # no channel / every channel failed: give the next poll a
                    # fresh chance instead of sitting out the cooldown
                    self._unarm(dedupe)

            # ---- disappeared alerts -> recovery notices ----
            for entity in list(entry["alerts"].keys()):
                if entity in seen:
                    continue
                rec = entry["alerts"].pop(entity)
                changed = True
                if not rec.get("notified"):
                    continue              # never pushed -> nothing to recover
                if rec.get("ckey") in ignored:
                    # The user muted this kind of alert; it was not fixed.
                    self._unarm("%s:%s:%s" % (rec.get("event"), label, entity))
                    continue
                if (rec.get("ckey") in muted_keys
                        or not self._enabled(rec.get("event") or "")):
                    # Its notification type is switched off now, so it is
                    # silenced, not recovered.
                    self._unarm("%s:%s:%s" % (rec.get("event"), label, entity))
                    continue
                if maintenance:
                    continue
                if not self._enabled("alert_recovered"):
                    continue
                if not self._allowed("alert_recovered:%s:%s" % (label, entity)):
                    continue
                self._push_recovery(rec, label, lang, stamp, now, entity)

            if changed:
                self._save_alert_states()

        # 虚拟机停机：collector 只把「停机」当成状态字段，不产生告警行，
        # 所以这里自己比对前后两轮快照。
        if trustworthy:
            self._watch_guest_states(snap, label, maintenance=maintenance)

    def _watch_guest_states(self, snap, label, maintenance=False):
        """跟踪每台虚拟机的运行状态，从 running 变成 stopped 时推一条。

        collector 只把「停机」当成状态字段，不产生告警行，所以这里自己比对
        前后两轮快照。第一次见到某台虚拟机时只记录不推，否则刚打开面板就会
        把已经在停的机器全推一遍。
        """
        guests = snap.get("guests")
        if not isinstance(guests, list):
            return
        key = "guests:%s" % label
        current = {}
        for g in guests:
            vmid = g.get("vmid")
            if vmid is None:
                continue
            current[str(vmid)] = {
                "node": g.get("node") or "",
                "name": g.get("name") or "",
                "status": str(g.get("status") or "").lower(),
            }
        with self._guest_lock:
            previous = self._guest_states.get(key)
            self._guest_states[key] = current
        if previous is None:
            return                       # 首次见到：只建立基线，不推
        noted = self._guest_stop_notified.setdefault(label, {})
        for vmid, info in current.items():
            old = previous.get(vmid)
            if not old:
                continue                 # 新加入集群的虚拟机，不做判断
            status = info.get("status")
            dedupe = "guest_stopped:%s:%s" % (label, vmid)
            if old.get("status") == "running" and status == "stopped":
                if maintenance or not self._enabled("guest_stopped"):
                    continue
                before = self._last.get(dedupe, 0)
                if self.push_guest_stopped(info.get("node"), vmid, info.get("name"), label):
                    noted[vmid] = before or time.time()
            elif old.get("status") == "stopped" and status == "running":
                # 拉起来了：撤掉这台机器的冷却，下次再停还能推
                self._unarm(dedupe)
                since = noted.pop(vmid, None)
                if since is None:
                    continue
                if maintenance or not self._enabled("alert_recovered"):
                    continue
                if not self._allowed("alert_recovered:%s:guest:%s" % (label, vmid)):
                    continue
                stamp = time.strftime("%Y-%m-%d %H:%M:%S")
                now = time.time()
                rec = {"event": "guest_stopped", "since": int(since)}
                title, body = self._compose_recovery(
                    rec, label, self._ui_lang(), stamp, now)
                sent = self.push("alert_recovered", title, body)
                if sent:
                    self.log("alert guest_stopped recovered for %s/%s" % (label, vmid))

    def _ui_lang(self):
        """面板界面语言：推送给所有渠道共用一套。"""
        try:
            return normalize_lang((self.store.settings() or {}).get("lang"))
        except Exception:                      # noqa: BLE001 - 读不到就按默认中文
            return "zh"

    def push_update(self, info):
        """发现新版本时推一条；同一个版本只推一次，跨重启也不重复。

        这个事件以前只在 EVENTS 表里挂着，界面能勾选但没有任何发送方，
        勾了永远收不到。现在两条路径都会调到这里：前台「检查更新」与后台
        每小时轮询（后者才是重点——没人开面板时也得知道有新版本）。

        去重分两层：内存冷却挡住一小时一轮的重复；已推送的版本号另外落盘，
        否则进程升级/重启后内存清空，同一个版本会再推一次。
        只有真的至少送达一个渠道才记成「已推送」，全部失败时留待下次重试。
        """
        if not self._enabled("update_available"):
            return False
        latest = str((info or {}).get("latest") or "").strip()
        if not latest or not (info or {}).get("has_update"):
            return False
        if not self._allowed("update_available:%s" % latest):
            return False
        if load_notify_state(self.var_dir).get("last_update_notified") == latest:
            return False
        lang = self._ui_lang()
        stamp = time.strftime("%Y-%m-%d %H:%M:%S")
        current = str((info or {}).get("current") or "")
        # 版本更新也是同一套排版：服务器/内容/时间在这里换成
        # 当前版本/最新版本/时间/更新说明。notify 模块提供这套拼装，
        # 测试通知用的是同一份实现，两边格式不会走偏。
        title, body = self.notify.update_message(
            PREFIX, current, latest, (info or {}).get("notes") or "", lang, stamp)
        sent = self.push("update_available", title, body)
        if sent:
            with NOTIFY_STATE_LOCK:
                state = load_notify_state(self.var_dir)
                state["last_update_notified"] = latest
                save_notify_state(self.var_dir, state)
        else:
            # 一个渠道都没成功：把内存冷却也撤掉，否则 _allowed() 已经在放行时
            # 记了时间戳，接下来 24 小时都不再尝试 —— 用户刚把渠道配好、
            # 或者只是当时的网络抖了一下，这个版本的通知就再也收不到了。
            self._unarm("update_available:%s" % latest)
        return sent > 0

    def push_guest_stopped(self, node, vmid, name, server_name=""):
        """虚拟机停机。以前同样只有开关、没有发送方。"""
        if not self._enabled("guest_stopped"):
            return False
        label = server_name or node or ""
        if not self._allowed("guest_stopped:%s:%s" % (label, vmid)):
            return False
        lang = self._ui_lang()
        stamp = time.strftime("%Y-%m-%d %H:%M:%S")
        head = HEADLINE["guest_stopped"]
        params = {"node": node, "vmid": vmid, "name": name}
        title, body = alert_message(
            head[0], head[1], label,
            detail_zh("guest_stopped", params),
            detail_en("guest_stopped", params), lang, stamp)
        self.push("guest_stopped", title, body)
        return True

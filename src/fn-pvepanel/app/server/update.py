#!/usr/bin/env python3
"""update.py - does a newer build exist?

Three layers, tried in order, pure standard library:

  1. GitHub's REST API "releases/latest" - the richest answer (release notes
     plus the real asset sizes and download links).
  2. The releases Atom feed - not metered by the API quota. A home network
     shares one egress address and GitHub allows only 60 anonymous API calls
     per hour, so a 403 from step 1 is a normal detour rather than a failure.
  3. The "releases/expanded_assets/<tag>" HTML fragment - the only place the
     download links can still be read while the API refuses to talk.

Two invariants worth stating out loud:

  * A version is compared as **numbers**, never as text: 26.11.10 is newer
    than 26.11.9, and lexicographic comparison gets that backwards.
  * "Nothing published yet" is an answer, not an error. The repository may not
    exist yet, or may exist without a single release; GitHub reports both as
    HTTP 404, and both must leave this module quiet and returning a dict.
    A monitoring panel that throws inside its update check is worse than one
    that simply shows no update.

Caching keeps the hourly poll and every page load from spending the quota: a
successful answer is reused for SUCCESS_TTL seconds, a failed one for FAIL_TTL.
The success stamp is written only *after* the lookup came back - stamping on
entry would let a single offline minute swallow the next fifteen minutes of
retries.

Public interface:

    check(current, force=False, repo=DEFAULT_REPO) -> dict
    poll_loop(get_settings, log, stop_event, initial_delay=60, interval=3600)

check() never raises: every failure comes back as
{ok: False, has_update: False, reason: <code>, error: <text>}.
"""

import html as _html
import http.client
import json
import os
import re
import socket
import ssl
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

API_BASE = "https://api.github.com"
WEB_BASE = "https://github.com"
DEFAULT_REPO = "Smi13zZ/pvepanel"

SUCCESS_TTL = 900          # 15 min: a page load every refresh must be free
FAIL_TTL = 60              # 1 min: a rate-limited API should not be hammered
HTTP_TIMEOUT = 8.0
NOTES_MAX = 6000
MAX_ASSETS = 100

# Set by the embedding service (pvepanel.py) so the User-Agent names the build
# that is asking. Empty is fine: the header then says so honestly.
CURRENT_VERSION = ""

# The caches hold the last answer and when it was produced. "at" is only ever
# written after a completed lookup, which is the whole point of the design.
_CACHE = {"at": 0.0, "payload": None}
_FAIL = {"at": 0.0, "payload": None}
_LOCK = threading.RLock()
# One network lookup at a time: a background poll and a "check now" click
# landing together would otherwise spend two API calls on the same question.
_FETCH = threading.Lock()


def _noop(_msg):
    pass


_LOG = _noop


def set_logger(fn):
    """Install the service's log() so fallbacks and failures land in its log."""
    global _LOG
    _LOG = fn if callable(fn) else _noop


def set_version(version):
    """Tell the module which build is running.

    check() already takes the version as an argument, but poll_loop() only gets
    a settings dict, and the settings carry no build number. Setting it here
    keeps the background poll honest without making the caller thread a value
    through the settings store.
    """
    global CURRENT_VERSION
    CURRENT_VERSION = str(version or "").strip()


def _now():
    """Single clock source so tests can move time without sleeping."""
    return time.time()


def cached():
    """The newest answer already in memory, or {} when there is none.

    Exists so a caller that must not block (the page bootstrap) can show the
    last known state instead of paying for a network round trip. Returns the
    same shape check() does, flagged cached=True; it never touches the
    network.
    """
    with _LOCK:
        if _CACHE["payload"]:
            return _cached_copy(_CACHE["payload"])
        if _FAIL["payload"]:
            return _cached_copy(_FAIL["payload"])
    return {}


def reset():
    """Drop both caches: for tests, and after a repo switch."""
    with _LOCK:
        _CACHE["at"] = 0.0
        _CACHE["payload"] = None
        _FAIL["at"] = 0.0
        _FAIL["payload"] = None


# ------------------------------------------------------------------ versions

_NUM_RE = re.compile(r"\d+(?:\.\d+)*")


def version_tuple(value):
    """'v26.11.10' -> (26, 11, 10, 0) so plain tuple comparison orders builds.

    Only the leading dotted run of digits counts. A suffix such as '-beta1'
    must not silently turn a pre-release into a newer build, and a missing
    segment must compare as zero rather than shifting the rest.
    """
    m = _NUM_RE.search(str(value or ""))
    if not m:
        return (0, 0, 0, 0)
    parts = [int(p) for p in m.group(0).split(".")][:4]
    while len(parts) < 4:
        parts.append(0)
    return tuple(parts)


def is_newer(latest, current):
    """True only when both sides name a version and latest really sorts higher."""
    if not str(latest or "").strip() or not str(current or "").strip():
        return False
    return version_tuple(latest) > version_tuple(current)


# ------------------------------------------------------------------- errors

# Order matters: gaierror, timeout, refused and reset are all OSError subclasses,
# and a generic branch above them would swallow the distinction that makes the
# message actionable.
_WIRE_CODES = (
    (socket.gaierror, "netDns"),
    (socket.timeout, "netTimeout"),
    (TimeoutError, "netTimeout"),
    (ConnectionRefusedError, "netRefused"),
    (ConnectionResetError, "netReset"),
    (ConnectionAbortedError, "netReset"),
    (BrokenPipeError, "netReset"),
    (ssl.SSLError, "netTls"),
)


def _wire_code(exc):
    """Name the failure at the socket level, or empty when it is not one."""
    for kind, code in _WIRE_CODES:
        if isinstance(exc, kind):
            return code
    return ""


class CheckError(Exception):
    """One layer failed. reason is machine-readable, message is for humans.

    code is a second, finer machine token for the browser: the reasons above
    describe *which layer* gave up, while the code names *what actually went
    wrong* on the wire (DNS, refuse, TLS, rate limit). The bilingual UI has no
    translation for "network", so it needs the narrower one.
    """

    def __init__(self, reason, message, code=""):
        Exception.__init__(self, message)
        self.reason = reason
        self.message = message
        self.code = code or ""


# Strongest first: when two layers disagree about why, the more actionable
# reason wins. "no_release" outranks "not_found" on purpose - GitHub answers
# 404 for releases/latest both when the repository is missing *and* when it
# exists but has published nothing, so a feed that came back 200 and empty is
# the better evidence: it proves the repository is there.
_REASON_ORDER = ("no_release", "not_found", "rate_limited", "http",
                 "timeout", "network", "parse")

# One readable sentence per failure code, so the settings page can say
# something useful instead of echoing a machine token.
_FAIL_HINT = {
    "not_found": "仓库或发布页还不存在，暂时无法检查更新",
    "no_release": "仓库已就绪，但还没有发布任何版本",
    "rate_limited": "GitHub 接口限流（匿名每小时 60 次），稍后再试",
    "http": "GitHub 接口返回异常状态",
    "timeout": "连接 GitHub 超时",
    "network": "网络不可达，无法连接 GitHub",
    "parse": "发布信息解析失败",
}


def _pick_reason(pairs):
    for reason in _REASON_ORDER:
        for candidate, _msg in pairs:
            if candidate == reason:
                return reason
    return pairs[0][0] if pairs else "error"


# The fine-grained code the bilingual UI translates. Kept next to the reason
# table because the two describe the same answer at different resolutions: the
# reason is what the fallback chain reasoned on, the code is what the user sees.
_REASON_CODE = {
    "not_found": "gh404",
    "rate_limited": "gh403",
    "timeout": "netTimeout",
    "parse": "checkFailed",
    "http": "checkFailed",
    "no_release": "gh404",
    "network": "netDns",
}

def _code(exc):
    """The code a raising layer already decided on, if it did."""
    return getattr(exc, "code", "") or ""


def _pick_code(pairs, codes):
    """The code belonging to the strongest failure, mirroring _pick_reason.

    Ranked the same way so "which layer lost" and "what went wrong" always
    describe the same attempt - picking them independently could blame the DNS
    while the message quoted a rate limit.
    """
    best = _pick_reason(pairs)
    for (reason, _msg), code in zip(pairs, codes):
        if reason == best and code:
            return code
    for _reason, code in zip([p[0] for p in pairs], codes):
        if code:
            return code
    return ""


def _messages(pairs):
    seen = []
    for _candidate, msg in pairs:
        if msg and msg not in seen:
            seen.append(msg)
    return "；".join(seen)


def _describe(exc):
    if isinstance(exc, CheckError):
        return exc.reason, exc.message
    if isinstance(exc, urllib.error.HTTPError):
        code = int(getattr(exc, "code", 0) or 0)
        if code in (403, 429):
            # 403 means two different things; say which one applies.
            if _UPDATE_TOKEN:
                hint = ("HTTP %d（GitHub rejected the token: it may be invalid "
                        "or its quota is exhausted）" % code)
            else:
                hint = ("HTTP %d（GitHub rate limit: anonymous quota is counted "
                        "per egress IP, 60 per hour）" % code)
            return "rate_limited", hint
        if code == 404:
            return "not_found", "HTTP 404（仓库或发布不存在）"
        return "http", "HTTP %d" % code
    if isinstance(exc, (socket.timeout, TimeoutError)):
        return "timeout", "请求超时"
    return "error", str(exc) or exc.__class__.__name__


# --------------------------------------------------------------------- http

def _user_agent():
    version = str(CURRENT_VERSION or "").strip() or "unknown"
    return "fn-pvepanel/" + version


# --------------------------------------------------------------------- proxy

#: 更新相关的请求（查版本 + 下载安装包）单独走这层 opener。
#:
#: 为什么要这个：GitHub 在部分网络环境下直连不通，而系统级代理设置在 fpk 里
#: 既不能保证存在、也不该被一个面板应用去改。给用户一个只作用于本应用更新
#: 请求的代理开关，是唯一不越界的做法。
#:
#: 空值 = 直连。支持 http:// 与 socks5://；带认证就写成
#: http://user:pass@host:port，urllib 会自己处理。
_PROXY = {"url": ""}

#: 允许的代理协议。SOCKS 需要第三方库，标准库没有，所以不列在这里 ——
#: 填了会在 normalize_proxy 里被拒（当作直连），并给用户一句明确提示。
_PROXY_SCHEMES = ("http://", "https://")


def normalize_proxy(value):
    """把用户填的代理地址收敛成可直接用的形式；不合法返回空串（等于直连）。

    「没填空格」「填了个 host:port 忘了协议」这两种最容易发生，后者自动补
    http:// —— 否则 urllib 会把它当相对路径，报一个完全看不懂的错。
    SOCKS 需要第三方库，标准库不带，所以只认 http/https；填了 socks 会落到
    空串（直连），界面上的说明已经写清了支持哪些协议。
    """
    text = str(value or "").strip()
    if not text:
        return ""
    if "://" not in text:
        text = "http://" + text
    if not text.lower().startswith(_PROXY_SCHEMES):
        return ""
    return text


def proxy_unsupported(value):
    """填的值看起来是代理地址、但协议不受支持时返回 True（用于给出提示）。"""
    text = str(value or "").strip().lower()
    if not text:
        return False
    return "://" in text and not text.startswith(_PROXY_SCHEMES)


def set_proxy(value):
    """设置后续更新请求使用的代理；空串表示直连。返回收敛后的值。"""
    _PROXY["url"] = normalize_proxy(value)
    return _PROXY["url"]


def get_proxy():
    return _PROXY["url"]


# ------------------------------------------------------------- GitHub token ---
# Anonymous API quota is counted per egress IP: 60 requests per hour. A home
# connection shares that address with several devices, so the quota runs out and
# every version check falls back to the atom feed. A token raises the limit to
# 5,000 per hour, counted per token, and keeps us on the JSON API where the
# release body is the original Markdown.
_UPDATE_TOKEN = ""

#: Rate-limit snapshot from the last API response.
_RATE = {}


#: GitHub 的 token 只有这几种前缀。匿名请求被误填成代理地址之类的东西时，
#: 请求会带着一个必然 401 的 Authorization 头，而额度是记不到的 —— 界面
#: 上只剩「暂时读不到」。在这里挡下来，保存当场就报错，用户能立刻改。
_TOKEN_PREFIXES = ("ghp_", "gho_", "ghu_", "ghs_", "ghr_", "github_pat_")


class TokenFormatError(ValueError):
    """填进来的内容不像一个 GitHub token。"""

    def __init__(self, value):
        self.value = value
        super().__init__("tokenInvalid")


def looks_like_token(text):
    """长度与前缀都像才放行。

    不能只查前缀：`ghp_` 后面跟一两个字符也是错的，那种请求同样 401，
    白白多一轮排查。GitHub 的 token 最短也有 40 字符量级。
    """
    text = str(text or "").strip()
    if not text:
        return True                       # 空串＝回到匿名，合法
    if len(text) < 20:
        return False
    return text.startswith(_TOKEN_PREFIXES)


def set_token(token):
    """Injected at startup; an empty string goes back to anonymous.

    换 token 后把上一条额度记录清掉：那条是上一次请求（多半是匿名的）返回的，
    留着会让界面在拿到新额度之前继续显示旧的 60/小时。

    格式不像 GitHub token 时抛 TokenFormatError，调用方据此拒绝保存：
    存进去只会让每次检查都 401，问题被推迟到「额度怎么读不到」才暴露。
    """
    global _UPDATE_TOKEN
    text = str(token or "").strip()
    if not looks_like_token(text):
        raise TokenFormatError(text)
    _UPDATE_TOKEN = text
    _RATE.pop("limit", None)
    _RATE.pop("remaining", None)
    _RATE.pop("reset", None)
    _RATE.pop("authenticated", None)


def get_token():
    return _UPDATE_TOKEN


def _auth_headers(url):
    """Only ever send the token to api.github.com.

    This is the security boundary: the token must never travel to a proxy, a
    release download URL, or any third-party host.
    """
    if not _UPDATE_TOKEN:
        return {}
    if not str(url or "").lower().startswith("https://api.github.com/"):
        return {}
    return {"Authorization": "Bearer " + _UPDATE_TOKEN}


def _remember_rate(headers, authenticated=None):
    """Keep x-ratelimit-* so the UI can show how much quota is left.

    authenticated 跟着额度一起存：额度是「某一次请求」的返回，是否认证取决于
    那一次请求有没有带 token。原先 quota() 用「现在存没存 token」去标注上一次
    请求的额度，两者不同源 —— 刚填上 token 但那次请求走的是不占额度的订阅源时，
    界面会显示「剩余 43 / 60（已认证）」：limit 还是匿名那一档的 60。
    """
    if not headers:
        return
    try:
        limit = headers.get("x-ratelimit-limit")
        remaining = headers.get("x-ratelimit-remaining")
        reset = headers.get("x-ratelimit-reset")
    except AttributeError:
        return
    if limit is None and remaining is None:
        return
    try:
        _RATE.clear()
        if limit is not None:
            _RATE["limit"] = int(limit)
        if remaining is not None:
            _RATE["remaining"] = int(remaining)
        if reset is not None:
            _RATE["reset"] = int(reset)
        if authenticated is not None:
            _RATE["authenticated"] = bool(authenticated)
        _RATE.pop("auth_invalid", None)
    except (TypeError, ValueError):
        pass


def quota():
    """Current quota snapshot; empty dict when nothing has been checked yet."""
    out = dict(_RATE)
    if "authenticated" not in out:
        out["authenticated"] = bool(_UPDATE_TOKEN)
    return out


def _opener(url):
    """按当前代理配置造 opener。没配代理时返回 None，交给 urllib 默认行为。

    返回 None 而不是一个空 ProxyHandler：后者会顺手禁掉环境变量里的代理，
    在我们没配置的时候反而改变了默认行为。
    """
    proxy = _PROXY["url"]
    if not proxy:
        return None
    return urllib.request.build_opener(
        urllib.request.ProxyHandler({"http": proxy, "https": proxy}))


def _http_get(url, timeout, accept=None):
    """GET a URL as text, translating every failure into a CheckError.

    No layer above this one is allowed to see a bare urllib exception: the
    three-layer fallback is built on comparing reasons, not on sniffing types.
    """
    headers = {"User-Agent": _user_agent()}
    if accept:
        headers["Accept"] = accept
    auth = _auth_headers(url)
    headers.update(auth)
    # 这次请求到底带没带 token，要跟着返回的额度一起记下来（见 _remember_rate）
    authed = bool(auth)
    req = urllib.request.Request(url, headers=headers)
    opener = _opener(url)
    try:
        if opener is not None:
            resp = opener.open(req, timeout=timeout)
        elif url.lower().startswith("https"):
            resp = urllib.request.urlopen(
                req, timeout=timeout, context=ssl.create_default_context())
        else:
            resp = urllib.request.urlopen(req, timeout=timeout)
    except urllib.error.HTTPError as exc:
        # 403/429 的响应头里就带着额度（剩余 0、limit 60），这正是用户最需要
        # 看到那行数字的时候。原先只在成功路径记额度，一被限流就再也记不到，
        # 界面上「接口额度」那一整行直接消失 —— 看起来像功能没了。
        _remember_rate(getattr(exc, "headers", None), authed)
        code = int(getattr(exc, "code", 0) or 0)
        # 401 = token 无效/过期。要当成「限流那一类」处理（走降级、给出可操作
        # 的提示），否则会落进通用分支，界面只剩「接口返回了错误状态码」。
        if code == 401:
            # 401 的头里没有 x-ratelimit-*，额度是空的。留一个标记，界面才能说
            # 「Token 无效」而不是含糊的「暂时读不到」。
            _RATE["auth_invalid"] = True
            _RATE["authenticated"] = authed
            raise CheckError("rate_limited",
                             "HTTP 401（GitHub Token 无效或已过期）", code="gh401")
        if code in (403, 429):
            # 403 means two different things; say which one applies.
            if _UPDATE_TOKEN:
                hint = ("HTTP %d（GitHub rejected the token: it may be invalid "
                        "or its quota is exhausted）" % code)
            else:
                hint = ("HTTP %d（GitHub rate limit: anonymous quota is counted "
                        "per egress IP, 60 per hour）" % code)
            raise CheckError("rate_limited", hint, code="gh403")
        if code == 404:
            raise CheckError("not_found", "HTTP 404（仓库或发布不存在）",
                             code="gh404")
        raise CheckError("http", "HTTP %d" % code, code="checkFailed")
    except (socket.timeout, TimeoutError):
        raise CheckError("timeout", "请求超时", code="netTimeout")
    except urllib.error.URLError as exc:
        detail = getattr(exc, "reason", None) or exc
        if isinstance(detail, (socket.timeout, TimeoutError)):
            raise CheckError("timeout", "请求超时", code="netTimeout")
        # The code has to name the real cause: "the DNS is broken" and "nothing
        # answers on that port" are different repairs, and URLError hides which
        # one it was one attribute down.
        raise CheckError("network", "网络不可达：%s" % (detail,),
                         code=_wire_code(detail))
    except ssl.SSLError as exc:
        raise CheckError("network", "TLS 握手失败：%s" % (exc,), code="netTls")
    except (http.client.HTTPException, OSError) as exc:
        raise CheckError("network", "网络错误：%s" % (exc,),
                         code=_wire_code(exc))
    try:
        with resp:
            _remember_rate(getattr(resp, "headers", None), authed)
            body = resp.read()
    except (socket.timeout, TimeoutError):
        raise CheckError("timeout", "读取响应超时", code="netTimeout")
    except (http.client.HTTPException, OSError) as exc:
        raise CheckError("network", "读取响应失败：%s" % (exc,),
                         code=_wire_code(exc))
    return body.decode("utf-8", "replace")


# ------------------------------------------------------------------ parsing

def _strip_html(raw):
    """Atom carries escaped HTML - flatten it into readable plain text."""
    text = _html.unescape(raw or "")
    text = re.sub(r"<br\s*/?>", "\n", text, flags=re.I)
    text = re.sub(r"</(p|div|li|h[1-6]|tr|blockquote)>", "\n", text, flags=re.I)
    text = re.sub(r"<li[^>]*>", "· ", text, flags=re.I)
    text = re.sub(r"<[^>]+>", "", text)
    text = _html.unescape(text)
    return re.sub(r"\n{3,}", "\n\n", text).strip()



def _html_to_markdown(raw):
    """把订阅源里的 HTML 正文转回 Markdown，供面板渲染。

    与 _strip_html 的分工：那个是给推送用的纯文本（通知里不渲染标记，
    留着 ** 只会变成一堆符号）；面板是把正文当 Markdown 渲染的，
    摊平后加粗、列表全丢，只剩裸文本，协议头还会被前端认成链接。
    """
    text = _html.unescape(raw or "")
    # 行内 <br> 用「两个空格 + 换行」表示段内换行；直接写裸换行会与段间距
    # 混在一起，把列表项拆成两个段落。
    text = re.sub(r"[ \t]*<br\s*/?>[ \t]*\n?", "  \n", text, flags=re.I)
    text = re.sub(r"<h([1-6])[^>]*>(.*?)</h\1>",
                  lambda m: "\n" + "#" * int(m.group(1)) + " " + m.group(2).strip() + "\n",
                  text, flags=re.I | re.S)
    text = re.sub(r"<(strong|b)[^>]*>(.*?)</\1>", r"**\2**", text, flags=re.I | re.S)
    text = re.sub(r"<(em|i)[^>]*>(.*?)</\1>", r"*\2*", text, flags=re.I | re.S)
    text = re.sub(r"<code[^>]*>(.*?)</code>", r"`\1`", text, flags=re.I | re.S)
    # 列表项：结束后只留一个换行，不要空行 —— Markdown 里空行会结束整个列表
    text = re.sub(r"[ \t]*<li[^>]*>(.*?)</li>[ \t]*\n?", lambda m: "- " + m.group(1).strip() + "\n",
                  text, flags=re.I | re.S)
    # 列表容器自身不产生额外换行，否则会与项尾的换行叠加成空行
    text = re.sub(r"</(ul|ol)>[ \t]*\n?", "", text, flags=re.I)
    text = re.sub(r"<(ul|ol)[^>]*>[ \t]*\n?", "", text, flags=re.I)
    text = re.sub(r"</(p|div|h[1-6]|tr|blockquote)>[ \t]*\n?", "\n\n", text, flags=re.I)
    text = re.sub(r"<[^>]+>", "", text)
    text = _html.unescape(text)
    text = re.sub(r"(?<!  )[ \t]+\n", "\n", text)
    text = re.sub(r"  \n\n+", "  \n", text)
    text = re.sub(r"\n[ \t]*\n(?=[\s\S]*?\n[ \t]*\n)", "\n\n", text)
    return re.sub(r"\n{3,}", "\n\n", text).strip()

def _attr(tag, name):
    m = re.search(r'\b%s\s*=\s*"([^"]*)"' % re.escape(name), tag or "")
    return _html.unescape(m.group(1)) if m else ""


def _release_from_api(repo, api, timeout):
    raw = _http_get("%s/repos/%s/releases/latest" % (api, repo), timeout,
                    accept="application/vnd.github+json")
    try:
        rel = json.loads(raw)
    except ValueError:
        raise CheckError("parse", "接口返回的不是合法 JSON")
    if not isinstance(rel, dict):
        raise CheckError("parse", "接口返回的发布信息格式不对")
    tag = str(rel.get("tag_name") or rel.get("name") or "").strip()
    if not tag:
        raise CheckError("parse", "发布信息里没有版本号")
    assets = []
    for item in (rel.get("assets") or [])[:MAX_ASSETS]:
        if not isinstance(item, dict) or not item.get("browser_download_url"):
            continue
        try:
            size = int(item.get("size") or 0)
        except (TypeError, ValueError):
            size = 0
        assets.append({
            "name": str(item.get("name") or ""),
            "size": size,
            "url": str(item.get("browser_download_url") or ""),
        })
    return {
        "tag": tag,
        "name": str(rel.get("name") or tag),
        "notes": str(rel.get("body") or ""),
        "published_at": str(rel.get("published_at") or ""),
        "html_url": str(rel.get("html_url") or ""),
        "assets": assets,
        "source": "api",
    }


def _release_from_atom(repo, web, timeout):
    xml = _http_get("%s/%s/releases.atom" % (web, repo), timeout)
    entry = re.search(r"<entry>(.*?)</entry>", xml, re.S)
    if not entry:
        # A 200 feed without a single entry means the repository is there but
        # has published nothing yet - distinct from a 404 on the whole repo.
        raise CheckError("no_release", "发布订阅源里没有条目")
    block = entry.group(1)
    title_raw = re.search(r"<title>(.*?)</title>", block, re.S)
    title = _html.unescape(title_raw.group(1)) if title_raw else ""
    link_tag = ""
    for m in re.finditer(r"<link\b[^>]*>", block):
        if _attr(m.group(0), "rel") == "alternate":
            link_tag = m.group(0)
            break
    url = _attr(link_tag, "href")
    updated = re.search(r"<updated>(.*?)</updated>", block, re.S)
    content = re.search(r"<content[^>]*>(.*?)</content>", block, re.S)
    tag = ""
    m = re.search(r"/tag/([^/?#]+)", url)
    if m:
        tag = urllib.parse.unquote(m.group(1))
    if not tag:
        m = re.search(r"(v?\d+(?:\.\d+)+)", title)
        tag = m.group(1) if m else ""
    if not tag:
        raise CheckError("parse", "无法从发布订阅源识别版本号")
    return {
        "tag": tag,
        "name": _strip_html(title) or tag,
        "notes": _strip_html(content.group(1)) if content else "",
        # 面板按 Markdown 渲染，给它保留结构的那一份；推送仍用上面摊平的 notes
        "notes_md": _html_to_markdown(content.group(1)) if content else "",
        "published_at": updated.group(1) if updated else "",
        "html_url": url,
        "assets": [],
        "source": "atom",
    }


def _assets_from_html(repo, tag, web, timeout):
    """Read the download links out of the release page's asset fragment.

    That fragment is a plain HTML response: no API quota involved, which is
    exactly why it is the last resort when the API answers 403.
    """
    if not tag:
        return []
    page = _http_get("%s/%s/releases/expanded_assets/%s"
                     % (web, repo, urllib.parse.quote(tag, safe="")), timeout)
    out = []
    seen = set()
    # The visible name sits in a nested <span>, so take it from the URL itself.
    for href in re.findall(r'href="(/[^"]+/releases/download/[^"]+)"', page):
        href = _html.unescape(href)
        if href in seen:
            continue
        seen.add(href)
        name = urllib.parse.unquote(href.rsplit("/", 1)[-1])
        out.append({"name": name, "size": 0, "url": web + href})
        if len(out) >= MAX_ASSETS:
            break
    return out


# --------------------------------------------------------------------- check

def _blank(current, repo):
    cur = str(current or "").strip()
    if cur[:1] in ("v", "V"):
        cur = cur[1:]
    return {
        "ok": False,
        "current": cur,
        "latest": "",
        "has_update": False,
        "name": "",
        "notes": "",
        "notes_md": "",
        "published_at": "",
        "url": "",
        "html_url": "",
        "repo": repo,
        "assets": [],
        "source": "",
        # reason is the machine-readable code (not_found, rate_limited, ...);
        # detail is the sentence a human should read. The UI shows detail.
        "reason": "",
        # Language-neutral token for the bilingual UI; it translates this
        # instead of echoing detail, which is Chinese only.
        "error_code": "",
        "detail": "",
        "error": "",
        "cached": False,
        "checked": False,
        "checked_at": 0,
        # 额度快照在失败路径上也要有：token 无效（401）时的读不到，必须能被
        # 界面说出来，而不是整个字段消失、那一行跟着不见。
        "quota": quota(),
    }


def _freeze(payload):
    """An independent copy of a result dict, assets included.

    The cache hands the same answer to every caller. Without the nested copy a
    handler that sorted or trimmed info["assets"] in place would rewrite what
    the next request sees - and since a miss returns the freshly built dict,
    the caller and the cache would be sharing one list object.
    """
    out = dict(payload)
    out["assets"] = [dict(a) for a in (payload.get("assets") or [])]
    return out


def _cached_copy(payload):
    out = _freeze(payload)
    out["cached"] = True
    return out


def _resolve_base(explicit, env_name, fallback):
    value = str(explicit or os.environ.get(env_name) or fallback).strip()
    return value.rstrip("/") or fallback


def check(current="", force=False, repo=DEFAULT_REPO, *,
          api_base="", web_base="", timeout=HTTP_TIMEOUT, log=None):
    """Ask GitHub for the newest release and compare it with current.

    force=True skips both caches (the user pressed "check now"). api_base and
    web_base exist so the whole three-layer path can be exercised against a
    local fake server without touching the internet; the environment variables
    PVEPANEL_UPDATE_API_BASE and PVEPANEL_UPDATE_WEB_BASE do the same from
    outside the process.

    Always returns a dict. Never raises.
    """
    repo = str(repo or DEFAULT_REPO).strip().strip("/") or DEFAULT_REPO
    api = _resolve_base(api_base, "PVEPANEL_UPDATE_API_BASE", API_BASE)
    web = _resolve_base(web_base, "PVEPANEL_UPDATE_WEB_BASE", WEB_BASE)
    emit = log if callable(log) else _LOG

    def cached_hit():
        if force:
            return None
        stamp = _now()
        with _LOCK:
            if _CACHE["payload"] and stamp - _CACHE["at"] < SUCCESS_TTL:
                return _cached_copy(_CACHE["payload"])
            if _FAIL["payload"] and stamp - _FAIL["at"] < FAIL_TTL:
                return _cached_copy(_FAIL["payload"])
        return None

    hit = cached_hit()
    if hit is not None:
        return hit
    with _FETCH:
        # Another thread may have finished the same lookup while we queued.
        hit = cached_hit()
        if hit is not None:
            return hit
        return _lookup(current, repo, api, web, timeout, emit)


def _lookup(current, repo, api, web, timeout, emit):
    out = _blank(current, repo)
    rel = None
    errors = []
    # One code per layer, kept in step with the reason list. The strongest
    # layer wins in both, so reason and error_code can never disagree.
    codes = []

    def remember(exc):
        reason, message = _describe(exc)
        errors.append((reason, message))
        codes.append(_code(exc) or _wire_code(exc))
        return message

    try:
        rel = _release_from_api(repo, api, timeout)
    except Exception as exc:
        message = remember(exc)
        emit("版本检查：接口查询失败（%s），改走发布订阅源" % message)
    if rel is None:
        try:
            rel = _release_from_atom(repo, web, timeout)
        except Exception as exc:
            remember(exc)
            out["reason"] = _pick_reason(errors)
            out["error"] = _messages(errors)
            out["detail"] = _FAIL_HINT.get(out["reason"], out["error"])
            out["error_code"] = _pick_code(errors, codes) or _REASON_CODE.get(out["reason"], "")
            stamp = _now()
            out["checked"] = True
            out["checked_at"] = int(stamp)
            # 这一刻才取额度：_blank() 是在发请求之前造的，那时还没有 401，
            # 也就没有 auth_invalid。不刷新的话，token 无效这件事传不到界面。
            out["quota"] = quota()
            with _LOCK:
                _FAIL["at"] = stamp
                _FAIL["payload"] = _freeze(out)
            return out

    tag = str(rel.get("tag") or "").strip()
    latest = tag[1:] if tag[:1] in ("v", "V") else tag
    out["ok"] = True
    out["latest"] = latest or tag
    out["name"] = rel.get("name") or tag
    out["notes"] = str(rel.get("notes") or "")[:NOTES_MAX]
    # 面板优先用这一份（atom 路径才有），它保留了 Markdown 结构
    out["notes_md"] = str(rel.get("notes_md") or "")[:NOTES_MAX]
    out["published_at"] = rel.get("published_at") or ""
    out["html_url"] = rel.get("html_url") or ""
    out["url"] = out["html_url"]
    out["source"] = rel.get("source") or ""
    # Quota snapshot: the UI shows whether this is the anonymous 60/hour limit
    # or the token's 5,000/hour, and how much is left.
    out["quota"] = quota()
    assets = rel.get("assets") or []
    if not assets:
        try:
            assets = _assets_from_html(repo, tag or ("v" + (latest or "")),
                                       web, timeout)
        except Exception as exc:
            # The update itself is already known; a missing download link is
            # not a reason to hide it.
            emit("版本检查：下载列表不可用（%s）" % _describe(exc)[1])
    out["assets"] = assets or []
    out["has_update"] = is_newer(out["latest"], out["current"])
    if not out["current"]:
        out["reason"] = "unknown_current"
        out["error"] = "当前版本未知，无法判断是否有更新"
        out["error_code"] = "checkFailed"
        out["detail"] = out["error"]
    stamp = _now()
    out["checked"] = True
    out["checked_at"] = int(stamp)
    with _LOCK:
        # Stamped only now, with the lookup done: a failure must not extend
        # the life of the previous success, and vice versa.
        _CACHE["at"] = stamp
        _CACHE["payload"] = _freeze(out)
        _FAIL["at"] = 0.0
        _FAIL["payload"] = None
    return out


# ----------------------------------------------------------------- poll loop

def _current_from(cfg):
    """Which version are we running?

    Three sources, most specific first: an explicit key in the settings dict,
    the value passed to set_version(), then PVEPANEL_VERSION - which is the
    same environment variable the service itself reads its VERSION from, so
    the ordinary fpk process gets a correct answer with no wiring at all.
    """
    for key in ("current", "version"):
        value = str(cfg.get(key) or "").strip()
        if value:
            return value
    value = str(CURRENT_VERSION or "").strip()
    if value:
        return value
    value = str(os.environ.get("PVEPANEL_VERSION") or "").strip()
    # "0.0.0" is the service's own placeholder for "not deployed"; treating it
    # as a real version would report every release as an update.
    return "" if value == "0.0.0" else value


def poll_loop(get_settings, log, stop_event, initial_delay=60, interval=3600,
              *, notify=None):
    """Check for a new release from a background thread, forever.

    The panel must learn about a release even when nobody has the page open,
    which is why this exists at all. The first lookup waits initial_delay
    seconds so the HTTP service gets a chance to come up first, then it repeats
    every interval seconds.

    get_settings() is re-read on every round, so toggling update_check or
    switching update_repo takes effect without a restart. It may also carry
    update_api_base / update_web_base to point the check elsewhere. notify(),
    when given, is called with the result dict only when has_update becomes
    true for a release it has not announced yet, so a long-lived process does
    not repeat itself every hour.
    """
    emit = log if callable(log) else _noop
    if stop_event.wait(max(0.0, float(initial_delay))):
        return
    announced = ""
    while not stop_event.is_set():
        try:
            cfg = get_settings()
            if not isinstance(cfg, dict):
                cfg = {}
            # 自动检查固定开启：界面上已经没有这个开关了，这里再读一次
            # update_check 就会出现「页面说每小时自动查、实际早被关掉」的
            # 前后不一致。旧配置里的这个键不再影响行为。
            current = _current_from(cfg)
            info = check(current, force=False,
                         repo=cfg.get("update_repo") or DEFAULT_REPO,
                         api_base=cfg.get("update_api_base") or "",
                         web_base=cfg.get("update_web_base") or "",
                         log=emit)
            if not info.get("ok"):
                emit("版本检查失败（%s）：%s"
                     % (info.get("reason") or "error", info.get("error") or ""))
            elif info.get("has_update"):
                latest = info.get("latest") or ""
                if latest != announced:
                    announced = latest
                    emit("发现新版本 %s（当前 %s），来源 %s"
                         % (latest, current or "未知", info.get("source") or "?"))
                    if callable(notify):
                        try:
                            notify(info)
                        except Exception as exc:
                            emit("新版本通知回调失败：%r" % (exc,))
            elif info.get("latest") and info.get("latest") != announced:
                # One line per distinct remote version keeps the log
                # honest without an hourly heartbeat for years.
                announced = info.get("latest")
                emit("版本检查：当前 %s 已是最新（远端 %s）"
                     % (current or "未知", info.get("latest")))
        except Exception as exc:
            # Offline, rate limited, DNS down, disk full - the thread must
            # survive all of it. This is the only place that may swallow.
            try:
                emit("版本检查线程异常：%r" % (exc,))
            except Exception:
                pass
        if stop_event.wait(max(0.05, float(interval))):
            break
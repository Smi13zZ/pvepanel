/* pvepanel - Vue application shell */
(function () {
  "use strict";

  const { createApp } = Vue;
  const t = function (k, v) { return window.I18N.t(k, v); };

  function svg(body, size) {
    return '<svg viewBox="0 0 24 24" width="' + (size || 18) + '" height="' + (size || 18) +
      '" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" ' +
      'stroke-linejoin="round">' + body + "</svg>";
  }

  const ICONS = {
    dash: svg('<rect x="3" y="3" width="7" height="9" rx="1.5"/><rect x="14" y="3" width="7" height="5" rx="1.5"/><rect x="14" y="12" width="7" height="9" rx="1.5"/><rect x="3" y="16" width="7" height="5" rx="1.5"/>'),
    server: svg('<rect x="3" y="4" width="18" height="7" rx="2"/><rect x="3" y="13" width="18" height="7" rx="2"/><path d="M7 7.5h.01M7 16.5h.01"/>'),
    disk: svg('<rect x="2.5" y="5" width="19" height="6" rx="2"/><rect x="2.5" y="13" width="19" height="6" rx="2"/><path d="M6.5 8h.01M6.5 16h.01"/><path d="M17 8h2.5M17 16h2.5"/>'),
    storage: svg('<path d="M3 7c0-1.7 4-3 9-3s9 1.3 9 3-4 3-9 3-9-1.3-9-3z"/><path d="M3 7v5c0 1.7 4 3 9 3s9-1.3 9-3V7"/><path d="M3 12v5c0 1.7 4 3 9 3s9-1.3 9-3v-5"/>'),
    list: svg('<path d="M8 6h13M8 12h13M8 18h13M3 6h.01M3 12h.01M3 18h.01"/>'),
    gear: svg('<circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 0 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 0 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 0 1-2.83-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 0 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 0 1 2.83-2.83l.06.06A1.65 1.65 0 0 0 9 4.6a1.65 1.65 0 0 0 1-1.51V3a2 2 0 0 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 0 1 2.83 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 0 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z"/>'),
    cpu: svg('<rect x="6" y="6" width="12" height="12" rx="2"/><path d="M9 2v4M15 2v4M9 18v4M15 18v4M2 9h4M2 15h4M18 9h4M18 15h4"/>'),
    mem: svg('<rect x="2.5" y="7" width="19" height="10" rx="2"/><path d="M6 17v3M10 17v3M14 17v3M18 17v3"/><path d="M6.5 11h3M12 11h3"/>'),
    gauge: svg('<path d="M12 14a2 2 0 1 0 0-4 2 2 0 0 0 0 4z"/><path d="M13.4 10.6 19 5"/><path d="M4.5 18a9 9 0 1 1 15 0"/>'),
    refresh: svg('<path d="M20 11A8 8 0 0 0 6.3 6.3L4 8.5"/><path d="M4 4v4.5h4.5"/><path d="M4 13a8 8 0 0 0 13.7 4.7L20 15.5"/><path d="M20 20v-4.5h-4.5"/>'),
    menu: svg('<path d="M3 6h18M3 12h18M3 18h18"/>', 18),
    sun: svg('<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/>'),
    moon: svg('<path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z"/>'),
    monitor: svg('<rect x="2" y="3" width="20" height="14" rx="2"/><path d="M8 21h8M12 17v4"/>'),
    lang: svg('<path d="m5 8 6 6"/><path d="m4 14 6-6 2-3"/><path d="M2 5h12"/><path d="M7 2h1"/><path d="m22 22-5-10-5 10"/><path d="M14 18h6"/>'),
    globe: svg('<circle cx="12" cy="12" r="9"/><path d="M3 12h18"/><path d="M12 3a15 15 0 0 1 0 18a15 15 0 0 1 0-18z"/>', 14),
    collapse: svg('<rect x="3" y="3" width="18" height="18" rx="2"/><path d="M9 3v18"/><path d="m16 15-3-3 3-3"/>'),
    expand: svg('<rect x="3" y="3" width="18" height="18" rx="2"/><path d="M9 3v18"/><path d="m13 9 3 3-3 3"/>'),
    alert: svg('<path d="M12 9v4M12 17h.01"/><path d="M10.3 3.9 1.8 18a2 2 0 0 0 1.7 3h17a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0z"/>', 16),
    info: svg('<circle cx="12" cy="12" r="9"/><path d="M12 16v-4M12 8h.01"/>', 16),
    check: svg('<path d="M20 6L9 17l-5-5"/>', 16),
    close: svg('<path d="M18 6L6 18M6 6l12 12"/>', 16),
    shield: svg('<path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/>', 40),
    bell: svg('<path d="M18 8a6 6 0 0 0-12 0c0 7-3 9-3 9h18s-3-2-3-9"/><path d="M13.7 21a2 2 0 0 1-3.4 0"/>'),
    play: svg('<path d="M6 4l14 8-14 8z"/>', 15),
    reboot: svg('<path d="M3 12a9 9 0 1 0 3-6.7"/><path d="M3 4v5h5"/>', 15),
    power: svg('<path d="M12 3v9"/><path d="M6.4 6.4a8 8 0 1 0 11.2 0"/>', 15),
    square: svg('<rect x="6" y="6" width="12" height="12" rx="1.5" fill="currentColor" stroke="none"/>', 15),
    plus: svg('<path d="M12 5v14M5 12h14"/>', 16),
    download: svg('<path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><path d="m7 10 5 5 5-5"/><path d="M12 15V3"/>', 16),
    rocket: svg('<path d="M4.5 16.5c-1.5 1.26-2 5-2 5s3.74-.5 5-2c.71-.84.7-2.13-.09-2.91a2.18 2.18 0 0 0-2.91-.09z"/><path d="m12 15-3-3a22 22 0 0 1 2-3.95A12.88 12.88 0 0 1 22 2c0 2.72-.78 6.5-6 9a22.35 22.35 0 0 1-3.95 2z"/><path d="M9 12H4s.55-3.03 2-4c1.62-1.08 5 0 5 0"/><path d="M12 15v5s3.03-.55 4-2c1.08-1.62 0-5 0-5"/>'),
    folder: svg('<path d="M4 20a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2h5l2 3h7a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2z"/>', 16),
    arrowRight: svg('<path d="M5 12h14"/><path d="m13 6 6 6-6 6"/>', 20),
    spark: svg('<path d="M12 3l1.9 5.1L19 10l-5.1 1.9L12 17l-1.9-5.1L5 10l5.1-1.9z"/><path d="M18 15.5l.8 2.2 2.2.8-2.2.8-.8 2.2-.8-2.2-2.2-.8 2.2-.8z"/>', 20),
  };

  const THEMES = ["auto", "light", "dark"];
  const THEME_ICON = { auto: "monitor", light: "sun", dark: "moon" };
  /* 允许「不再提示」的告警类型。服务端有一份同样的白名单，而且服务端那份
     才是真正生效的：这里只决定要不要把按钮画出来。
     perm / no_quorum 刻意不在表里 —— 令牌错了或失去仲裁时整页数字都不可信，
     那种情况不该被静音掉。 */
  const IGNORABLE_ALERTS = [
    "backup_missing", "backup_failed", "storage_high", "disk_temp",
    "disk_health", "load_high", "mem_high", "node_offline", "sub_due",
  ];
  const THEME_KEY = { auto: "side.theme.auto", light: "side.theme.light", dark: "side.theme.dark" };
  const TASK_KEYS = {
    vzdump: "task.backup", qmstart: "task.startvm", qmstop: "task.stopvm",
    qmshutdown: "task.shutdownvm", qmcreate: "task.createvm", qmclone: "task.clonevm",
    qmmigrate: "task.migrate", qmsnapshot: "task.snapshot", qmdelsnapshot: "task.delsnapshot",
    vzstart: "task.startct", vzstop: "task.stopct", vzshutdown: "task.shutdownct",
    aptupdate: "task.aptupdate", pveupdate: "task.pveupdate",
    startall: "task.startall", stopall: "task.stopall",
  };

  /* Rows per page in the task table. The list is capped so the card cannot
     grow to a screenful; tasks beyond this are reachable through the pager. */
  const TASKS_PER_PAGE = 10;

  /* Delivery records: how many rows the card shows before it scrolls, and the
     gap between them (must match the CSS .nlog gap). */
  const NOTIFY_LOG_ROWS = 5;
  const NOTIFY_LOG_GAP = 8;

  /* Guest detail charts. The existing LineChart expects percentage-like values
     normalized to 1 for axis scaling; throughput comes in bytes per second, so
     it gets its own scale formatter and normalizes each point to a 0..1 share
     of the window peak before handing data to the shared chart. */
  const DETAIL_RANGES = [
    { v: "hour", label: "common.hour" }, { v: "day", label: "common.day" },
    { v: "week", label: "common.week" }, { v: "month", label: "common.month" },
    { v: "year", label: "common.year" },
  ];

  function fmtBps(v) {
    const n = Number(v) || 0;
    if (n >= 1048576) return (n / 1048576).toFixed(n >= 10485760 ? 0 : 1) + " MB/s";
    if (n >= 1024) return (n / 1024).toFixed(n >= 10240 ? 0 : 1) + " KB/s";
    return Math.round(n) + " B/s";
  }

  function fmtRateAxis(v) {
    if (v >= 1048576) return (v / 1048576).toFixed(v >= 10485760 ? 0 : 1) + "M";
    if (v >= 1024) return (v / 1024).toFixed(v >= 10240 ? 0 : 1) + "K";
    return String(Math.round(v));
  }

  function paintDetailChart(chart, pts, def, tf) {
    // LineChart scales the axis to the peak value, then draws v/top. Percent
    // series are already 0..100, so divide by 100 and keep the axis formatter.
    // Throughput is in bytes/s: normalise to the window peak and format the
    // axis back. Series that share a unit share one peak, so two lines on one
    // chart stay comparable.
    let peak = 0;
    if (!def.bytes) {
      peak = 100;
    } else {
      pts.forEach(function (p) {
        def.series.forEach(function (s) {
          const v = Number(p[s.key]);
          if (isFinite(v) && v > peak) peak = v;
        });
      });
      peak = peak || 1;
    }
    let hasData = false;
    const scaled = pts.map(function (p) {
      const row = { time: p.time };
      def.series.forEach(function (s) {
        const v = Number(p[s.key]);
        if (p[s.key] === null || p[s.key] === undefined || !isFinite(v)) return;
        row[s.key] = def.bytes ? v / peak : v / 100;
        hasData = true;
      });
      return row;
    });
    const series = def.series.map(function (s) {
      return { key: s.key, label: s.label, color: s.color };
    });
    const fmt = def.bytes
      ? function (v) { return fmtRateAxis(v * peak); }
      : function (v) { return (v * 100).toFixed(v < 0.1 ? 2 : 1) + "%"; };
    chart.setData(scaled, series, fmt, tf,
                  hasData ? "" : t("detail.noData"));
  }

  const app = createApp({
    data() {
      return {
        loaded: false, busy: false, saving: false,
        // 顶栏刷新按钮的旋转状态。必须在 data() 里声明：未声明的属性不是
        // 响应式的，改了 class 也不会重绘。
        refreshSpin: false,
        view: "dash", setTab: "servers",
        collapsed: false, navOpen: false,
        theme: "auto", lang: "zh",
        appVersion: "0.0.0",
        settings: { notify_events: {} },
        servers: [], activeId: "",
        notify: { types: {}, channels: [], available: false },
        updateInfo: {}, updateChecking: false,
        // 更新代理：界面草稿。保存后由后端收敛过的值回填。
        updateProxy: "",
        updateToken: "",
        updateTokenSaving: false, updateProxySaving: false,
        snapshot: null,
        FMT: window.FMT,
        toasts: [], diag: {}, logLines: [], diagnosing: false,
        lastError: "", errorAt: 0,
        gfilter: "all", gsearch: "",
        acting: null, testingServer: null,
        /* 正在提交忽略状态的告警，形如 "<server>:<key>"。防连点，
           也让按钮能显示成处理中。 */
        ignoringAlert: "",
        serverForm: null, channelForm: null, confirmState: null,
        pickerOpen: null,
        testing: null,
        timer: null,
        timeframe: "hour",
        taskTab: "tasks", taskPage: 1,

        // ---- one-click update ----
        updateInstalling: false,
        updateInstallVersion: "",
        updateInstallDetail: "",
        updateProgressDone: 0,
        updateProgressTotal: 0,
        // Shown as red text inside the update card...
        updateError: "",
        /* 安装日志尾部：服务端每次轮询都带着。只在失败时展示 —— 升级途中
           这堆输出用户看不懂也帮不上忙，失败时是唯一能说清卡在哪步的证据。 */
        updateInstallLog: "",
        // ...and this one as a bar on every page: an update started from the
        // dashboard failing while the operator is elsewhere must not be silent.
        updateFailText: "",
        updatePollTimer: null,
        updateBaseline: "",
        // Server-side attempt counter. The failure state never clears on its
        // own, so a retry has to be able to tell "this is last run's corpse"
        // from "this run died" - otherwise the first poll after the click
        // reports the old reason and closes the overlay while the download is
        // still running.
        updateAttempt: 0,
        /* 阶段单调性只在同一轮尝试内成立：attempt 变了就整体重置。 */
        updateMonoAttempt: -1,
        /* 自动重试刷新超过 10 次后放出的自救按钮 */
        updateReloadReady: false,
        updateIgnoreAttempt: 0,
        updateRollbackReady: false,
        updateSawActive: false,
        updatePeakPct: 0,
        // 顶部横幅是否还显示：关掉就本次不再提示，与更新页的状态互相独立
        updateBanner: true,

        // ---- maintenance ----
        maint: { ok: true, directory: "", enabled: false, interval_hours: 24,
                 retention_days: 7, last_success: 0, next_run: 0,
                 last_error: "", backups: [] },
        autoForm: { auto_backup_enabled: false, auto_backup_interval_hours: 24, auto_backup_retention_days: 7 },
        maintBusy: false,
        backupFile: null,

        // ---- delivery records ----
        // One row per push attempt. Kept next to the channels so a webhook that
        // silently rejects every message is visible instead of guesswork.
        notifyLog: [],
        notifyLogTotal: 0,
        notifyLogMax: 200,
        notifyLogLoading: false,
        notifyLogFilter: "all",
        clearingNotifyLog: false,
        notifyLogHeight: 0,

        // ---- storage ----
        // items/total/updates come straight from the API; the page never computes
        // disk usage itself, it only decides how to label what it was handed.
        storage: { ok: true, items: [], total: 0, var_dir: "", updates: [],
                   updates_keep: 2, current_version: "" },
        storageLoading: false,
        storageBusy: "",

        // ---- fleet (read-only overview across all servers) ----
        fleet: { cards: [], fetched_at: 0 },
        fleetLoading: false,
        fleetLoaded: false,

        // ---- guest detail drawer ----
        // detail: { guest, node, type, vmid, data, loading, error, tf }
        detail: null,
        detailTf: "hour",

        // ---- backup coverage ----
        bcover: null,
        bcoverLoading: false,

        // ---- package updates popover ----
        updateNode: null,

        // ---- maintenance window drafts, keyed by server id ----
        mwinDraft: {},
      };
    },

    computed: {
      navItems() {
        return [
          { id: "dash", key: "nav.dash", icon: "dash" },
          { id: "fleet", key: "nav.fleet", icon: "server" },
          { id: "guests", key: "nav.guests", icon: "server" },
          { id: "storage", key: "nav.storage", icon: "storage" },
          { id: "disks", key: "nav.disks", icon: "disk" },
          { id: "tasks", key: "nav.tasks", icon: "list" },
          { id: "settings", key: "nav.settings", icon: "gear" },
        ];
      },
      pageTitle() {
        const item = this.navItems.find((n) => n.id === this.view);
        return item ? t(item.key) : "PVEpanel";
      },
      setSections() {
        return [
          { id: "servers", label: t("set.servers") },
          { id: "notify", label: t("set.notify") },
          { id: "maint", label: t("maint.title") },
          { id: "storage", label: t("storage.tab") },
          { id: "update", label: t("update.title") },
          { id: "ui", label: t("set.theme") },
        ];
      },
      themeOptions() {
        return THEMES.map((v) => ({ v: v, label: t(THEME_KEY[v]) }));
      },
      themeIcon() { return THEME_ICON[this.theme] || "monitor"; },
      themeTooltip() { return t("side.theme") + ": " + t(THEME_KEY[this.theme]); },
      activeServer() {
        return this.servers.find((s) => s.id === this.activeId) || null;
      },
      activeServerName() {
        const s = this.activeServer;
        return s ? (s.name || s.host) : t("top.noServer");
      },
      activeAddr() {
        const s = this.activeServer;
        return s ? (s.host + ":" + s.port) : "";
      },
      meta() { return (this.snapshot && this.snapshot.meta) || {}; },
      authFailed() { return !!(this.meta && this.meta.auth_failed); },
      stale() { return !!(this.snapshot && this.snapshot.stale); },
      staleAge() {
        const ts = (this.meta && this.meta.fetched_at) || 0;
        return ts ? window.FMT.fmtAgo(ts) : "";
      },
      cluster() {
        const c = (this.snapshot && this.snapshot.cluster) || { nodes: [], quorate: null, name: "" };
        const online = (c.nodes || []).filter(function (n) { return n.online; }).length;
        return {
          name: c.name, quorate: c.quorate === undefined ? null : c.quorate,
          onlineCount: online, total: (c.nodes || []).length,
        };
      },
      nodes() { return (this.snapshot && this.snapshot.nodes) || []; },
      node() { return this.nodes.length ? this.nodes[0] : null; },
      updateNew() { return !!(this.updateInfo && this.updateInfo.has_update); },
      /* The updater reports a machine-readable reason; the panel turns it into
         a sentence. "not_found" must not read as "up to date" - those mean
         different things to whoever is looking at the page. */
      updateHeadline() {
        const info = this.updateInfo || {};
        if (info.has_update) return t("update.newTitle");
        const table = window.I18N.STRINGS[this.lang] || {};
        if (info.reason && table["update.reason." + info.reason] !== undefined) {
          return t("update.reason." + info.reason);
        }
        return info.checked ? t("update.upTitle") : t("update.neverChecked");
      },
      updateDetail() {
        const info = this.updateInfo || {};
        const table = window.I18N.STRINGS[this.lang] || {};
        if (info.has_update) return t("update.newSub");
        /* error_code 优先：服务端的中文句子回显到英文界面上就是中文，
           而 code 由界面按当前语言翻译。 */
        const byCode = this.updateCodeText(info.error_code || "");
        if (byCode) return byCode;
        if (info.reason) {
          const key = "update.detail." + info.reason;
          if (table[key] !== undefined) return t(key);
          return info.detail || info.error || "";
        }
        if (info.checked) return t("update.detail.ok");
        return "";
      },
      /* 配额那一行：后端从 x-ratelimit-* 抓到 quota，写清是匿名还是带 token */
      quotaText() {
        const q = (this.updateInfo && this.updateInfo.quota) || {};
        /* GitHub 回 401 时响应头里没有 x-ratelimit-*，额度必然是空的。
           这是唯一能行动的一种：告诉用户去把 Token 重填一遍，而不是
           「暂时读不到」（那句听着像等一会儿就好）。 */
        if (q.auth_invalid) return this.t("update.quotaAuthInvalid");
        /* 没拿到额度数字时也不能整行消失：这一行是「token 有没有生效」的
           唯一线索，消失会让人以为功能没了。 */
        if (q.limit === undefined && q.remaining === undefined) {
          if (q.authenticated === undefined) return "";
          return this.t("update.quotaUnknown", {
            mode: q.authenticated ? this.t("update.quotaAuthed") : this.t("update.quotaAnon"),
          });
        }
        return this.t("update.quotaLine", {
          remaining: q.remaining === undefined ? "—" : q.remaining,
          limit: q.limit === undefined ? "—" : q.limit,
          mode: q.authenticated ? this.t("update.quotaAuthed") : this.t("update.quotaAnon"),
        });
      },
      updateProgressKnown() {
        return this.updateProgressTotal > 0;
      },
      /* Release 正文是 Markdown，渲染成 HTML 再交给 v-html。MD.render 会先把
         整段转义再套标签，所以正文里塞 <script> 或 javascript: 链接也执行不了。
         md.js 没加载上时退回纯文本：宁可排版丢失，也不能把原文当 HTML 插入。 */
      updateNotesHtml() {
        // 优先 notes_md：走发布订阅源兜底时，notes 是给推送用的摊平文本
        // （加粗、列表标记都被去掉了），拿它渲染等于丢了排版。
        const raw = (this.updateInfo &&
          (this.updateInfo.notes_md || this.updateInfo.notes)) || "";
        if (!raw) return "";
        if (window.MD) return window.MD.render(raw);
        return String(raw)
          .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
          .replace(/\r?\n/g, "<br>");
      },
      /* The server reports an instantaneous snapshot, so the computed value can
         go backwards between two polls (a retry restarts the counter). The
         watcher below latches the peak; the bar only ever grows. */
      updateProgressPct() {
        const total = Number(this.updateProgressTotal) || 0;
        if (!total) return 0;
        return Math.min(100, Math.round((Number(this.updateProgressDone) || 0) / total * 100));
      },
      /* Labels come from i18n, not from the API: the server sends a key plus a
         Chinese fallback, so an English UI stays English. A key with no
         translation yet falls back to whatever the server called it. */
      storageItems() {
        const self = this;
        return ((this.storage && this.storage.items) || []).map(function (it) {
          const key = "storage.item." + it.key;
          const translated = window.I18N.STRINGS[self.lang] || {};
          return Object.assign({}, it, {
            label: translated[key] !== undefined ? t(key) : (it.label || it.key),
          });
        });
      },
      storageUpdates() { return (this.storage && this.storage.updates) || []; },
      /* How much a given cleanup would actually free. The running version's
         package is protected by the server, so counting it here would promise
         space that never comes back. */
      storageReclaim() {
        const self = this;
        const byKey = {};
        const items = (self.storage && self.storage.items) || [];
        items.forEach(function (it) { byKey[it.key] = Number(it.bytes) || 0; });
        let updates = byKey.updates || 0;
        const cur = (self.storage && self.storage.current_version) || "";
        if (cur) {
          ((self.storage && self.storage.updates) || []).forEach(function (u) {
            if (u && !u.partial && String(u.name || "").indexOf(cur) >= 0) {
              updates = Math.max(0, updates - (Number(u.bytes) || 0));
            }
          });
        }
        const logs = (byKey.panel_log || 0) + (byKey.panel_log1 || 0) + (byKey.update_log || 0);
        return { updates: updates, logs: logs, all: updates + logs };
      },
      guests() { return (this.snapshot && this.snapshot.guests) || []; },
      guestCount() { return this.guests.filter(function (g) { return !g.template; }).length; },
      runningCount() { return this.guests.filter(function (g) { return g.status === "running"; }).length; },
      filteredGuests() {
        const q = (this.gsearch || "").trim().toLowerCase();
        return this.guests.filter((g) => {
          if (this.gfilter === "running" && g.status !== "running") return false;
          if (this.gfilter === "stopped" && g.status === "running") return false;
          if (!q) return true;
          return String(g.name || "").toLowerCase().indexOf(q) >= 0 || String(g.vmid).indexOf(q) >= 0;
        });
      },
      storages() { return (this.snapshot && this.snapshot.storages) || []; },
      disks() {
        const smart = (this.snapshot && this.snapshot.smart) || [];
        const list = (this.snapshot && this.snapshot.disks) || [];
        return list.map(function (d) {
          const s = smart.find(function (x) { return x.devpath === d.devpath && x.node === d.node; });
          if (!s) return d;
          return Object.assign({}, d, {
            temp: s.temp, health: s.health || d.health,
            wearout: s.wearout !== undefined && s.wearout !== null ? s.wearout : d.wearout,
          });
        });
      },
      tasks() { return (this.snapshot && this.snapshot.tasks) || []; },
      taskPages() {
        return Math.max(1, Math.ceil(this.tasks.length / TASKS_PER_PAGE));
      },
      pagedTasks() {
        const start = (this.taskPage - 1) * TASKS_PER_PAGE;
        return this.tasks.slice(start, start + TASKS_PER_PAGE);
      },
      services() { return (this.snapshot && this.snapshot.services) || []; },
      alerts() { return (this.snapshot && this.snapshot.alerts) || []; },
      /* 被忽略的告警：服务端已经滤掉不显示，但把计数带回来。
         没有这个计数，「已忽略」和「已修好」在界面上长得一模一样。 */
      ignoredAlerts() {
        const m = (this.snapshot && this.snapshot.alerts_ignored) || {};
        return Object.keys(m).map(function (k) {
          return { key: k, count: m[k] };
        });
      },
      alertErrors() { return this.alerts.filter(function (a) { return a.level === "err"; }).length; },
      backupGaps() { return (this.snapshot && this.snapshot.backup_gaps) || []; },
      subs() { return (this.snapshot && this.snapshot.subs) || {}; },
      pveVersion() {
        const fp = (this.snapshot && this.snapshot.fingerprint) || {};
        return fp.version || "";
      },
      haSummary() {
        const ha = (this.snapshot && this.snapshot.ha) || {};
        const res = ha.resources || [];
        if (!res.length) return ha.quorate === null || ha.quorate === undefined
          ? t("dash.noHa") : t("dash.haNone");
        const up = res.filter(function (x) { return x.status === "started"; }).length;
        return up + "/" + res.length;
      },
      bootText() {
        const n = this.node;
        if (!n) return "—";
        const mode = n.bootmode === "efi" ? "UEFI" : (n.bootmode || "—");
        const sb = n.secureboot === 1 ? " · SecureBoot" : "";
        return mode + sb;
      },
      loadOne() {
        const n = this.node;
        if (!n || !n.loadavg || !n.loadavg.length) return "—";
        return Number(n.loadavg[0]).toFixed(2);
      },
      loadText() {
        const n = this.node;
        if (!n || !n.loadavg || !n.loadavg.length) return "—";
        return n.loadavg.map(function (x) { return Number(x).toFixed(2); }).join(" / ");
      },
      loadPct() {
        const n = this.node;
        if (!n || !n.loadavg || !n.loadavg.length || !n.maxcpu) return 0;
        return Math.min(100, (Number(n.loadavg[0]) / Number(n.maxcpu)) * 100);
      },
      loadTone() {
        const n = this.node;
        if (!n || !n.maxcpu) return "";
        const r = Number((n.loadavg || [0])[0]) / Number(n.maxcpu);
        const warn = Number(this.settings.load_warn) || 0.85;
        return r >= warn * 1.15 ? "err" : r >= warn ? "warn" : "";
      },
      timeframes() {
        return [
          { v: "hour", label: t("common.hour") }, { v: "day", label: t("common.day") },
          { v: "week", label: t("common.week") }, { v: "month", label: t("common.month") },
          { v: "year", label: t("common.year") },
        ];
      },
      tfSpanText() { return t("dash.chartSpan." + this.timeframe); },
      nodeSeries() {
        return [
          { key: "cpu", label: t("dash.cpu"), color: CHART.cssVar("--accent-bar", "#2563eb") },
          { key: "memused", label: t("dash.mem"), color: CHART.cssVar("--ul", "#d97706") },
        ];
      },
      channels() { return (this.notify && this.notify.channels) || []; },
      notifyLogShown() {
        const f = this.notifyLogFilter;
        if (f === "ok") return this.notifyLog.filter(function (r) { return r.ok; });
        if (f === "fail") return this.notifyLog.filter(function (r) { return !r.ok; });
        return this.notifyLog;
      },
      notifyLogFailed() {
        return this.notifyLog.filter(function (r) { return !r.ok; }).length;
      },
      channelTypes() { return (this.notify && this.notify.types) || {}; },
      channelFields() {
        const form = this.channelForm;
        if (!form) return [];
        const meta = this.channelTypes[form.type] || {};
        const names = meta.fields || [];
        const secrets = meta.secrets || [];
        const lang = this.lang;
        const labels = meta["labels_i18n"] || {};
        const hints = meta["hints_i18n"] || {};
        return names.map(function (name) {
          const lab = labels[name] || {};
          const hint = hints[name] || {};
          return {
            key: name,
            label: lab[lang] || lab.zh || name,
            hint: hint[lang] || hint.zh || "",
            secret: secrets.indexOf(name) >= 0,
          };
        });
      },
      connTone() {
        if (!this.servers.length) return "";
        if (this.authFailed) return "err";
        if (this.meta && this.meta.reason) return "err";
        return this.snapshot && this.snapshot.ok ? "on" : "warn";
      },
      connText() {
        if (!this.servers.length) return t("top.noServer");
        if (this.authFailed) return t("top.authFailed");
        if (this.meta && this.meta.reason) return t("top.disconnected");
        return this.snapshot && this.snapshot.ok ? t("top.connected") : t("top.connecting");
      },
      connTitle() {
        if (!this.servers.length) return t("top.noServer");
        if (this.authFailed) return t("top.authFailed");
        const errs = (this.snapshot && this.snapshot.errors) || [];
        return errs.length ? errs.join("; ") : t("top.connected");
      },
      isMobile() {
        return typeof window !== "undefined" && window.innerWidth <= 900;
      },
      detailRanges() {
        return DETAIL_RANGES.map(function (r) { return { v: r.v, label: t(r.label) }; });
      },
      detailCharts() {
        // Colours read at render time so a theme switch repaints correctly.
        const lang = this.lang; // register dependency so a language switch repaints labels
        const blue = (window.CHART && CHART.cssVar("--accent-bar", "#2563eb")) || "#2563eb";
        const amber = (window.CHART && CHART.cssVar("--ul", "#d97706")) || "#d97706";
        const green = "#16a34a";
        const violet = "#8b5cf6";
        return [
          { ref: "dChartCpu", bytes: false,
            series: [{ key: "cpu", label: t("detail.cpu"), color: blue }] },
          { ref: "dChartMem", bytes: false,
            series: [{ key: "mem_pct", label: t("detail.mem"), color: amber }] },
          { ref: "dChartDisk", bytes: true,
            series: [{ key: "diskread", label: t("detail.diskread"), color: green },
                     { key: "diskwrite", label: t("detail.diskwrite"), color: amber }] },
          { ref: "dChartNet", bytes: true,
            series: [{ key: "netin", label: t("detail.netin"), color: violet },
                     { key: "netout", label: t("detail.netout"), color: green }] },
        ];
      },
    },

    methods: {
      ic(name) { return ICONS[name] || ""; },
      t(key, vars) { return t(key, vars); },
      ratio(a, b) { return window.FMT.pct((Number(a) || 0) / (Number(b) || 1)); },
      toneFor(a, b) {
        const r = (Number(a) || 0) / (Number(b) || 1);
        return r >= 0.9 ? "err" : r >= 0.85 ? "warn" : "";
      },
      stateText(s) {
        return { running: t("guest.stateRunning"), stopped: t("guest.stateStopped"),
                 paused: t("guest.statePaused") }[s] || t("guest.stateUnknown");
      },
      /* PVE reports "N/A" for a disk it cannot probe (typical for virtio and
         for controllers without SMART passthrough). Printing that raw gives
         "N/A%" or a bare sentinel next to a real percentage; a dash plus a
         tooltip is honest and does not look like a rendering bug. */
      wearText(v) {
        if (v === null || v === undefined || v === '') return "—";
        const s = String(v).trim();
        if (/^(n\/a|na|unknown|-)$/i.test(s)) return "—";
        const n = Number(s);
        if (!isFinite(n)) return "—";
        return n + "%";
      },
      alertTitle(al) {
        if (al.key && window.I18N.STRINGS[this.lang]["alert.title." + al.key] !== undefined) {
          return t("alert.title." + al.key);
        }
        return al.title || "";
      },
      alertText(al) {
        if (al.key) {
          const key = "alert." + al.key;
          const table = window.I18N.STRINGS[this.lang] || {};
          if (table[key] !== undefined) return t(key, al.params || {});
        }
        return al.detail || "";
      },
      /* 这条告警能不能被用户忽略。服务端有同一份白名单；这里只用来决定
         要不要画出那个按钮，真正的拦截在服务端。 */
      canIgnore(al) {
        return !!al.key && IGNORABLE_ALERTS.indexOf(al.key) >= 0;
      },
      isIgnored(key) {
        const cur = (this.settings && this.settings.ignored_alerts) || {};
        return (cur[this.activeId] || []).indexOf(key) >= 0;
      },
      /* 被忽略告警的短名称：复用告警标题那套词条，没有就用 key 本身，
         绝不显示空白按钮（空白按钮比显示英文 key 更让人困惑）。 */
      alertKeyLabel(key) {
        const k = "alert.title." + key;
        const table = window.I18N.STRINGS[this.lang] || {};
        return table[k] !== undefined ? t(k) : key;
      },
      taskLabel(type) {
        const key = TASK_KEYS[type];
        return key ? t(key) : (type || t("task.generic"));
      },
      taskStateText(tk) {
        const st = window.FMT.taskState(tk);
        return st.tone === "ok" ? t("task.ok") : st.tone === "err" ? t("task.fail") : t("task.running");
      },
      subText(s) {
        if (!s) return "—";
        const map = { active: t("task.valid"), expired: t("task.expired"),
                      notfound: t("task.noSubState"), new: t("task.newSub") };
        const label = map[String(s.status || "").toLowerCase()] || s.status || "—";
        return label + " · " + t("task.due") + " " + (s.nextduedate || "—");
      },
      chTypeLabel(type) {
        const meta = this.channelTypes[type] || {};
        return (meta.label && (meta.label[this.lang] || meta.label.zh)) || type;
      },
      backupLabel(name) {
        // pvepanel-backup-20261106-021500.json -> 2026-11-06 02:15:00
        const m = /(\d{4})(\d{2})(\d{2})-(\d{2})(\d{2})(\d{2})/.exec(String(name || ""));
        if (!m) return name;
        return m[1] + "-" + m[2] + "-" + m[3] + " " + m[4] + ":" + m[5] + ":" + m[6];
      },

      // ---- navigation / theme / language ----

      go(id) {
        this.view = id;
        this.navOpen = false;
        // Canvas elements are recreated when a view is re-shown (the templates
        // sit behind v-if), so the cached chart must be re-bound and repainted.
        this.$nextTick(() => { this.drawNodeChart(); this.drawRings(); });
        if (id === "settings") {
          this.loadLog();
          this.checkUpdate(false);
          if (this.setTab === "maint") this.loadMaint();
          if (this.setTab === "storage") this.loadStorage();
          if (this.setTab === "notify") this.loadNotifyLog();
        }
        if (id === "dash") this.$nextTick(this.drawNodeChart);
        if (id === "storage") this.$nextTick(this.drawRings);
        if (id === "fleet") this.loadFleet();
        if (id === "disks") this.loadBCover();
      },

      // ---- fleet ----
      async loadFleet(silent) {
        if (!silent) this.fleetLoading = true;
        try {
          const r = await API.fleet();
          if (this.view !== "fleet") return;
          this.fleet = r;
          this.fleetLoaded = true;
        } catch (e) {
          if (!silent) this.toast(this.errText(e, "nav.fleet"), "err");
        } finally {
          this.fleetLoading = false;
        }
      },

      async openFleetCard(card) {
        if (!card || !card.id) return;
        if (card.id !== this.activeId) {
          this.activeId = card.id;
          try { await API.setActive(card.id); } catch (e) { /* switch below re-reads */ }
          this.snapshot = null;
        }
        this.go("dash");
        this.refresh(true);
      },

      fleetAgo(ts) {
        if (!ts) return t("fleet.never");
        return t("fleet.lastOk", { t: window.FMT.fmtAgo(ts) });
      },

      // ---- guest detail ----
      // Read-only drawer. Opening it never touches the main poll: the data is
      // fetched once on open, on an explicit refresh, or when the range changes.
      async openGuest(g) {
        if (!g) return;
        this.detail = {
          guest: g, node: g.node, type: g.type || "qemu", vmid: g.vmid,
          tf: this.detailTf || "hour", data: null, loading: true, error: "",
        };
        await this.loadDetail();
      },

      async loadDetail(force) {
        const d = this.detail;
        if (!d) return;
        const seq = (this._detailSeq || 0) + 1;
        this._detailSeq = seq;
        d.loading = true;
        d.error = "";
        const q = [
          "server=" + encodeURIComponent(this.activeId || ""),
          "node=" + encodeURIComponent(d.node || ""),
          "type=" + encodeURIComponent(d.type || "qemu"),
          "vmid=" + encodeURIComponent(d.vmid),
          "tf=" + encodeURIComponent(d.tf || "hour"),
        ];
        if (force) q.push("force=1");
        try {
          const r = await API.guestDetail(q.join("&"));
          // Ignore an answer for a drawer that has been closed, switched, or
          // superseded by a newer request (e.g. a fast range change).
          if (this.detail !== d || this._detailSeq !== seq) return;
          if (r && r.ok === false) {
            d.error = r.error || t("detail.error");
            d.data = null;
          } else {
            d.data = r;
          }
        } catch (e) {
          if (this.detail === d && this._detailSeq === seq) d.error = String(e.message || e);
        } finally {
          if (this.detail === d && this._detailSeq === seq) {
            d.loading = false;
            this.drawDetailCharts();
          }
        }
      },

      closeDetail() {
        this.detail = null;
      },

      async setDetailTf(tf) {
        if (!this.detail) return;
        this.detailTf = tf;
        this.detail.tf = tf;
        await this.loadDetail(false);
      },

      detailRrd(keys) {
        const d = this.detail;
        if (!d || !d.data || !Array.isArray(d.data.rrd)) return [];
        const list = Array.isArray(keys) ? keys : [keys];
        return d.data.rrd.filter(function (p) {
          return list.some(function (k) {
            const v = p[k];
            return v !== null && v !== undefined && isFinite(Number(v));
          });
        });
      },

      detailHasData(def) {
        const keys = def.series.map(function (s) { return s.key; });
        return this.detailRrd(keys).length > 0;
      },

      drawDetailCharts() {
        const d = this.detail;
        if (!d || !d.data) return;
        this.$nextTick(() => {
          const self = this;
          const defs = this.detailCharts;
          defs.forEach(function (def) {
            const el = self.$refs[def.ref];
            const canvas = Array.isArray(el) ? el[0] : el;
            if (!canvas || !canvas.isConnected) return;
            if (!self._detailCharts) self._detailCharts = {};
            let chart = self._detailCharts[def.ref];
            if (!chart || chart.canvas !== canvas) {
              chart = new CHART.LineChart(canvas);
              self._detailCharts[def.ref] = chart;
            }
            const keys = def.series.map(function (s) { return s.key; });
            paintDetailChart(chart, self.priceKeyPoints(self.detailRrd(keys)), def, d.tf);
          });
        });
      },

      // RRD gives cumulative byte counters for disk/network. The curve a person
      // reads is throughput: the delta between samples divided by elapsed time.
      // Counters reset when the guest restarts; a negative delta becomes 0
      // rather than a downward spike.
      priceKeyPoints(pts) {
        const out = [];
        for (let i = 0; i < pts.length; i++) {
          const cur = pts[i];
          const prev = out.length ? pts[i - 1] : null;
          const row = { time: cur.time };
          ["cpu", "mem_pct"].forEach(function (k) {
            if (cur[k] !== null && cur[k] !== undefined) row[k] = cur[k];
          });
          ["diskread", "diskwrite", "netin", "netout"].forEach(function (k) {
            let v = cur[k];
            if (v === null || v === undefined) return;
            if (prev && prev[k] !== null && prev[k] !== undefined) {
              const dt = Number(cur.time) - Number(prev.time);
              const dv = Number(v) - Number(prev[k]);
              row[k] = dt > 0 && dv >= 0 ? dv / dt : 0;
            } else {
              row[k] = 0;
            }
          });
          out.push(row);
        }
        return out;
      },

      detailCf(key) {
        const cfg = this.detail && this.detail.data && this.detail.data.config;
        if (!cfg) return "—";
        let v = cfg[key];
        if (v === null || v === undefined || v === "") return "—";
        if (v === true) return t("detail.yes");
        if (v === false) return t("detail.no");
        return String(v);
      },

      backupTone(b) {
        if (!b) return "";
        if (!b.status) return "run";
        return b.ok ? (b.warn ? "warn" : "ok") : "fail";
      },

      detailTaskTone(tk) {
        const st = window.FMT.taskState(tk);
        return st.tone;
      },

      detailLatestBackup() {
        const arr = (this.detail && this.detail.data && this.detail.data.backups) || [];
        return arr.length ? arr[0] : null;
      },

      detailLatestOkBackup() {
        const arr = (this.detail && this.detail.data && this.detail.data.backups) || [];
        for (let i = 0; i < arr.length; i++) if (arr[i].ok) return arr[i];
        return null;
      },

      // ---- backup coverage ----
      async loadBCover() {
        // A second call for a different server (or a deep link that fires
        // before bootstrap has the activeId) must not be dropped just because
        // an earlier request is still in flight: the sequence guard below
        // discards the stale answer instead.
        if (this.bcoverLoading && this._bcoverWant === this.activeId) return;
        this.bcoverLoading = true;
        const seq = (this._bcoverSeq || 0) + 1;
        this._bcoverSeq = seq;
        const want = this.activeId;
        this._bcoverWant = want;
        try {
          const r = await API.backupCoverage(want);
          // A late answer for a server we already switched away from must not
          // repaint the new server's page with the old one's backups.
          if (this._bcoverSeq !== seq || want !== this.activeId || this.view !== "disks") return;
          this.bcover = r;
        } catch (e) {
          if (this._bcoverSeq !== seq || want !== this.activeId || this.view !== "disks") return;
          this.bcover = { ok: false, error: String(e.message || e), guests: [], summary: {} };
        } finally {
          if (this._bcoverSeq === seq) { this.bcoverLoading = false; this._bcoverWant = null; }
        }
      },

      bcoverTone(g) {
        return g.status === "ok" ? "running" : g.status === "stale" ? "paused" : "stopped";
      },

      bcoverAge(g) {
        if (!g || !g.last_ok) return "—";
        if (g.age_days === 0) return t("bcover.today");
        return t("bcover.days", { n: g.age_days });
      },

      bcoverRunTone(r) {
        if (!r.status) return "run";
        return r.ok ? (r.warn ? "warn" : "ok") : "fail";
      },

      bcoverRunLabel(r) {
        if (!r.status) return t("bcover.taskRun");
        if (r.ok && r.warn) return t("bcover.taskWarn");
        return r.ok ? t("bcover.taskOk") : t("bcover.taskFail");
      },

      bcoverSetWarnDays() {
        const n = Math.max(1, Math.min(3650, Number(this.settings.backup_warn_days) || 7));
        this.settings.backup_warn_days = n;
        this.saveSettings({ backup_warn_days: n }).then(() => this.loadBCover());
      },

      // ---- node package updates ----
      toggleUpdateNode(node) {
        this.updateNode = this.updateNode === node ? null : node;
      },

      nodeUpdates(node) {
        const u = (this.snapshot && this.snapshot.updates) || {};
        return u[node] || null;
      },

      // ---- maintenance windows ----
      ensureMwinDrafts() {
        const all = (this.settings && this.settings.maintenance_windows) || {};
        const out = {};
        const self = this;
        this.servers.forEach(function (s) {
          const w = all[s.id] || {};
          out[s.id] = {
            enabled: !!w.enabled,
            start: w.start || "23:00", end: w.end || "01:00",
            days: Array.isArray(w.days) && w.days.length ? w.days.slice() : [1, 2, 3, 4, 5, 6, 7],
            until: w.until || "",
          };
        });
        this.mwinDraft = out;
      },

      toggleMwinDay(sid, day) {
        const w = this.mwinDraft[sid];
        if (!w) return;
        const i = w.days.indexOf(day);
        if (i >= 0) w.days.splice(i, 1);
        else w.days.push(day);
        w.days.sort();
      },

      async saveMwin(sid) {
        const w = this.mwinDraft[sid];
        if (!w) return;
        const hm = /^([01]\d|2[0-3]):[0-5]\d$/;
        if (!hm.test(w.start) || !hm.test(w.end)) {
          this.toast(t("mwin.badTime"), "err");
          return;
        }
        if (!w.days.length) {
          this.toast(t("mwin.needDay"), "err");
          return;
        }
        const all = Object.assign({}, this.settings.maintenance_windows || {});
        all[sid] = { enabled: !!w.enabled, start: w.start, end: w.end,
                     days: w.days.slice(), until: w.until || "" };
        this.saving = true;
        try {
          const r = await API.saveSettings({ maintenance_windows: all });
          this.settings = Object.assign(this.settings, r.settings || {});
          this.ensureMwinDrafts();
          this.toast(t("mwin.saved"));
          this.refresh(false);
        } catch (e) {
          this.toast(this.errText(e, "mwin.title"), "err");
        } finally {
          this.saving = false;
        }
      },

      mwinDayLabel(d) { return t("mwin.day." + d); },

      mwinBannerText() {
        const m = (this.snapshot && this.snapshot.maintenance) || {};
        return t("mwin.banner", { t: m.ends || m.end || "—" });
      },

      setTaskTab(id) {
        this.taskTab = id;
        this.taskPage = 1;
      },

      cycleTheme() {
        const i = THEMES.indexOf(this.theme);
        this.setTheme(THEMES[(i + 1) % THEMES.length]);
      },

      setTheme(v) {
        this.theme = THEMES.indexOf(v) >= 0 ? v : "auto";
        this.applyTheme();
        try { localStorage.setItem("pvepanel.theme", this.theme); } catch (e) {}
        this.saveSettings({ theme: this.theme }, true);
        this.$nextTick(() => { this.drawNodeChart(); this.drawRings(); });
      },

      applyTheme() {
        let th = this.theme;
        if (th === "auto") {
          th = window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches
            ? "dark" : "light";
        }
        document.documentElement.setAttribute("data-theme", th);
      },

      toggleLang() {
        this.setLang(this.lang === "zh" ? "en" : "zh");
      },

      setLang(lang) {
        this.lang = lang === "en" ? "en" : "zh";
        window.I18N.setLang(this.lang);
        try { localStorage.setItem("pvepanel.lang", this.lang); } catch (e) {}
        this.saveSettings({ lang: this.lang }, true);
        this.$nextTick(() => { this.drawNodeChart(); this.drawRings(); });
      },

      /* 网络层异常的文案：fetch 抛出来的是浏览器自己的英文串（「Failed to
         fetch」/「NetworkError when attempting to fetch resource」），直接丢给
         用户既不是中文也看不出跟谁有关。升级期间面板被卸载重装，这类失败属于
         计划内，先静默；其余情况统一说「网络不可达」，真的原因留在控制台。 */
      netErrText(e) {
        if (e && e.code) return e.message || t("err.network");
        return t("err.network");
      },

      /* 升级遮罩存在时不弹轮询错误：这期间的失败是 uninstall→install 的空窗，
         不是故障。原先每 5–10 秒的 snapshot 轮询会在右下角连弹十条
         「Failed to fetch」，把遮罩里唯一有用的那句话淹掉。 */
      quietPollError(e) {
        if (this.updateInstalling) return;
        this.toast(this.netErrText(e), "err");
      },

      /* 失败文案一律「对象 + 动作 + 失败」，不把后端原文当整句甩给用户。
         后端 message 是中文，英文界面不能原样漏出去 —— 与 Fail2ban 的
         localizeErr 同一个立场：中文界面用原话（更具体），英文界面只留本地模板。 */
      errText(e, actionKey) {
        const what = t(actionKey);
        /* 只认 message 字段和字符串本体：直接 String(e) 会把没有 message 的
           错误对象变成 "[object Object]"，那不是给用户看的东西。 */
        let msg = "";
        if (e && typeof e.message === "string") msg = e.message;
        else if (typeof e === "string") msg = e;
        if (this.lang !== "en" && msg) return t("err.withReason", { what: what, msg: msg });
        return t("err.plain", { what: what });
      },

      /* 停留时长按「读得完」算，不按「成功/失败」算。
         200ms/字 = 300 字/分的保守阅读速度；base 保证短句也有基本可读时间；
         封顶 9 秒 —— 再长就不该靠一闪而过的提示，要留在页面上。
         原先这里是写死的 3600，结果 61 字的文案和 3 字的「已保存」给了一样久。 */
      toastDwell(msg, tone) {
        const n = String(msg || "").length;
        const base = tone === "err" ? 3200 : 2600;
        return Math.min(9000, Math.max(base, n * 200));
      },

      toast(msg, tone) {
        const item = { msg: msg, tone: tone || "" };
        this.toasts.push(item);
        setTimeout(() => {
          const i = this.toasts.indexOf(item);
          if (i >= 0) this.toasts.splice(i, 1);
        }, this.toastDwell(msg, tone));
      },

      // ---- data ----

      async bootstrap(force) {
        try {
          const r = await API.bootstrap(force, this.activeId, this.timeframe);
          this.appVersion = r.app.version;
          this.settings = Object.assign(this.settings, r.settings || {});
          // 代理与 Token 输入框都跟着已保存的值走：换浏览器打开也能看到当前
          // 生效的地址、以及 Token 到底存没存上。只回填代理会让 Token 框永远
          // 是空的，用户以为没保存成功，只能反复重填。
          this.updateProxy = (r.settings && r.settings.update_proxy) || "";
          this.updateToken = (r.settings && r.settings.update_token) || "";
          this.servers = r.servers || [];
          this.activeId = (r.settings && r.settings.active) || (this.servers[0] && this.servers[0].id) || "";
          this.ensureMwinDrafts();
          if (r.notify) this.notify = r.notify;
          if (r.update) this.updateInfo = r.update;
          this.applySnapshot(r.snapshot);
          this.loaded = true;
          // The first paint happens here, not in refresh(): bootstrap fills the
          // data but never touched the canvas, so the chart stayed blank until
          // something else (a timeframe click, a resize) happened to redraw it.
          this.$nextTick(() => { this.drawNodeChart(); this.drawRings(); });
          // Deep links (?view=disks / ?view=fleet) load their data here: the
          // early call in mounted() ran before bootstrap had an activeId to
          // ask for, and must not be the only one.
          if (this.view === "fleet") this.loadFleet();
          if (this.view === "disks") this.loadBCover();
        } catch (e) {
          this.quietPollError(e);
          this.loaded = true;
        }
      },

      async refresh(force) {
        if (this.busy) return;
        /* 升级期间面板正在被卸载重装，这些轮询注定失败。直接不发起，
           免得把遮罩底下的页面刷成错误态、还往右下角堆提示。 */
        if (this.updateInstalling) return;
        this.busy = true;
        /* 顶栏刷新按钮的旋转反馈：请求和「至少转 SPIN_MIN 毫秒」并行跑，
           谁慢等谁。PVE 采集本身常要几百毫秒到几秒，那种情况下旋转会一直
           持续到数据回来，正是该有的样子。 */
        const SPIN_MIN = 600;
        const spinStart = Date.now();
        this.refreshSpin = true;
        try {
          const r = force
            ? await API.refresh(this.activeId, this.timeframe)
            : await API.snapshotUrl("./api/snapshot?tf=" + encodeURIComponent(this.timeframe) +
                (this.activeId ? "&server=" + encodeURIComponent(this.activeId) : ""));
          this.applySnapshot(r.snapshot || r);
        } catch (e) {
          this.quietPollError(e);
        } finally {
          /* 只有「用户点的那一次」需要保证最短可见时长；自动轮询不闪这一下，
             否则整页每隔 10 秒就转一圈，反而成了噪声。 */
          if (force) {
            const waited = Date.now() - spinStart;
            if (waited < SPIN_MIN) {
              await new Promise((r) => setTimeout(r, SPIN_MIN - waited));
            }
          }
          this.refreshSpin = false;
          this.busy = false;
          this.$nextTick(() => { this.drawNodeChart(); this.drawRings(); });
        }
      },

      applySnapshot(snap) {
        if (!snap) return;
        // A failed poll must not wipe the screen. Previously every response
        // replaced the snapshot wholesale, so one transient failure showed an
        // empty panel until the next poll succeeded - the data appeared to
        // "vanish and come back". Keep rendering the last good payload and
        // only surface the error, unless there never was a good payload.
        const failed = snap.ok === false;
        const havePrev = !!(this.snapshot && this.snapshot.ok !== false);
        if (failed && havePrev && !snap.stale) {
          this.lastError = (snap.errors && snap.errors[0]) || String((snap.meta || {}).reason || "");
          this.errorAt = Date.now();
          if (this.meta && this.meta.auth_failed) this.stopPolling();
          else this.startPolling();
          return;
        }
        const prevLen = this.tasks.length;
        this.snapshot = snap;
        if (this.detail && snap.guests) {
          const fresh = snap.guests.find((x) => x.node === this.detail.node &&
                                               x.vmid === this.detail.vmid &&
                                               x.type === this.detail.type);
          if (fresh) this.detail.guest = fresh;
        }
        if (snap.timeframe) this.timeframe = snap.timeframe;
        // keep the pager inside range when the task list shrinks
        if (this.taskPage > this.taskPages) this.taskPage = this.taskPages;
        if (prevLen !== this.tasks.length) this.taskPage = 1;
        this.$nextTick(() => this.drawNodeChart());
        if (!failed) { this.lastError = ""; this.errorAt = 0; }
        if (this.meta && this.meta.auth_failed) this.stopPolling();
        else this.startPolling();
      },

      startPolling() {
        this.stopPolling();
        const iv = Math.max(5, Number(this.settings.refresh) || 10) * 1000;
        this.timer = setInterval(() => this.refresh(false), iv);
      },
      stopPolling() {
        if (this.timer) { clearInterval(this.timer); this.timer = null; }
      },

      pickTf(v) {
        this.timeframe = v;
        this.refresh(true);
      },

      // ---- servers ----

      switchServer(id) {
        if (!id || id === this.activeId) { this.pickerOpen = null; return; }
        this.closeDetail();
        this.bcover = null;
        this.updateNode = null;
        this.activeId = id;
        this.pickerOpen = null;
        API.setActive(id).catch(function () {});
        this.snapshot = null;
        if (this.view === "disks") this.loadBCover();
        this.refresh(true);
      },

      pickServer() { this.pickerOpen = true; },

      openServerForm(srv) {
        this.serverForm = srv
          ? { id: srv.id, name: srv.name, host: srv.host, port: srv.port,
              token: "", verify_tls: !!srv.verify_tls, token_set: !!srv.token_set }
          : { id: "", name: "", host: "", port: 8006, token: "",
              verify_tls: false, token_set: false };
      },

      /* Test one endpoint without touching the active one: the settings page
         has to be able to check a server before switching to it. */
      async testServer(srv) {
        if (this.testingServer) return;
        this.testingServer = srv.id;
        try {
          const r = await API.testServer({ id: srv.id });
          this.toast(r.ok ? t("set.testOk") : t("set.testFail", { msg: r.error || "?" }),
                     r.ok ? "" : "err");
        } catch (e) {
          this.toast(t("set.testFail", { msg: String(e.message || e) }), "err");
        } finally {
          this.testingServer = null;
        }
      },

      async saveServer() {
        const form = this.serverForm;
        if (!form || !form.host) { this.toast(t("set.addr"), "err"); return; }
        this.saving = true;
        try {
          // Only fields that were actually edited are sent: the token input
          // starts empty, and an empty token means "keep the stored one".
          const patch = {
            id: form.id || undefined, name: form.name, host: form.host,
            port: form.port, verify_tls: form.verify_tls,
          };
          if (form.token) patch.token = form.token;
          const r = await API.saveServer(patch);
          this.servers = r.servers || [];
          if (!form.id && r.server) {
            this.activeId = r.server.id;
            API.setActive(r.server.id).catch(function () {});
          }
          this.serverForm = null;
          this.toast(t("set.serverSaved"));
          await this.refresh(true);
        } catch (e) {
          this.toast(this.errText(e, "act.saveServer"), "err");
        } finally {
          this.saving = false;
        }
      },

      removeServer(srv) {
        this.confirmState = {
          title: t("set.delete"),
          body: t("set.deleteConfirm", { name: srv.name || srv.host }),
          danger: true,
          ok: async () => {
            this.confirmState = null;
            try {
              const r = await API.deleteServer(srv.id);
              this.servers = r.servers || [];
              this.activeId = (r.settings && r.settings.active) ||
                (this.servers[0] && this.servers[0].id) || "";
              this.toast(t("common.deleted"));
              this.snapshot = null;
              await this.refresh(true);
            } catch (e) {
              this.toast(this.errText(e, "act.deleteServer"), "err");
            }
          },
        };
      },

      // ---- guest actions ----

      guestAction(g, action) {
        if (this.acting) return;
        const run = async () => {
          this.confirmState = null;
          this.acting = g.vmid;
          try {
            await API.guestAction({
              server: this.activeId, node: g.node, vmid: g.vmid,
              type: g.type, action: action,
            });
            this.toast(t("guest.done", { action: t("guest." + action), name: g.name }));
            // A power action takes a moment on the PVE side (qemu stop/shutdown
            // can hold for several seconds). Refresh twice so the row settles
            // on the real state instead of flashing "still running".
            setTimeout(() => this.refresh(true), 2500);
            setTimeout(() => this.refresh(true), 8000);
          } catch (e) {
            const msg = String(e.message || e);
            this.toast(msg.indexOf("403") >= 0 || msg.indexOf("permission") >= 0
              ? t("guest.noPerm") : t("guest.failed", { msg: msg }), "err");
          } finally {
            this.acting = null;
          }
        };
        const isStop = action === "stop";
        this.confirmState = {
          title: t("guest." + action),
          body: t("guest.confirm", { name: g.name, action: t("guest." + action) }) +
                (isStop ? " " + t("guest.confirmStop") : ""),
          danger: isStop,
          ok: run,
        };
      },

      // ---- settings ----

      // 通知区的开关是「一勾就存」：勾上/取消立刻落到后端。
      // 之前用 v-model 只改本地值，没有提交入口以外的触发点，
      // 用户勾了「启用通知」页面看着是选中的，后端仍是 false，推送自然不来。
      async saveNotifyFlag(key, val) {
        const patch = {};
        patch[key] = val;
        // 本地先改，开关立刻跟手；失败再按后端返回值纠正
        if (key === 'notify_enabled') this.settings.notify_enabled = val;
        try {
          const r = await API.saveSettings(patch);
          this.settings = Object.assign(this.settings, r.settings || {});
          this.toast(t("set.notifySwitchSaved"));
        } catch (e) {
          this.toast(this.errText(e, "act.saveNotifySwitch"), "err");
          try {
            const r2 = await API.settings();
            if (r2 && r2.settings) this.settings = Object.assign(this.settings, r2.settings);
          } catch (e2) { /* 读不回就保持现状，至少提示过失败 */ }
        }
      },

      // 单个事件开关：拷贝一份 events 再改，避免直接改到响应式对象上的同一引用
      async saveNotifyEvent(key, val) {
        const events = Object.assign({}, this.settings.notify_events);
        events[key] = val;
        this.settings.notify_events = events;
        try {
          const r = await API.saveSettings({ notify_events: events });
          this.settings = Object.assign(this.settings, r.settings || {});
          this.toast(t("set.notifyEventSaved"));
        } catch (e) {
          this.toast(this.errText(e, "act.saveNotifyEvents"), "err");
        }
      },

      // 单条告警的「不再提示 / 恢复提示」。
      // 只提交 (server, key, ignore) 三个字段：整份 settings 里带着打码后的
      // 渠道密钥，整份回传会把 __SET__ 当成新密钥存进去 —— 这种事在本项目
      // 已经真实发生过一次，所以这里宁可多一条窄接口。
      async toggleIgnoreAlert(key, ignore) {
        if (!this.activeId || !key) return;
        const busyKey = this.activeId + ":" + key;
        if (this.ignoringAlert === busyKey) return;
        this.ignoringAlert = busyKey;
        try {
          const r = await API.ignoreAlert(this.activeId, key, ignore);
          this.settings = Object.assign(this.settings, r.settings || {});
          this.toast(t(ignore ? "alert.ignored" : "alert.unignored"));
          // 立刻重算一次快照：服务端已按新忽略表过滤，不主动拉的话这条要等
          // 下一轮轮询才消失/出现，看起来像点了没反应。
          await this.refresh(true);
        } catch (e) {
          this.toast(this.errText(e, "act.saveAlertIgnore"), "err");
        } finally {
          this.ignoringAlert = "";
        }
      },

      async saveSettings(patch, silent) {
        const body = patch || {
          storage_warn: this.settings.storage_warn,
          temp_warn: this.settings.temp_warn,
          temp_crit: this.settings.temp_crit,
          load_warn: this.settings.load_warn,
          mem_warn: this.settings.mem_warn,
          refresh: this.settings.refresh,
          notify_enabled: this.settings.notify_enabled,
          notify_events: this.settings.notify_events,
          update_check: this.settings.update_check,
        };
        this.saving = true;
        try {
          const r = await API.saveSettings(body);
          this.settings = Object.assign(this.settings, r.settings || {});
          if (r.servers) this.servers = r.servers;
          if (!silent) this.toast(t("set.settingsSaved"));
          if (patch && patch.refresh) this.startPolling();
        } catch (e) {
          this.toast(this.errText(e, "act.saveSettings"), "err");
        } finally {
          this.saving = false;
        }
      },

      // ---- 更新代理 ----
      // 只作用于「查版本」与「下载安装包」两条出网路径，不影响面板访问 PVE。
      async saveUpdateProxy() {
        if (this.updateProxySaving) return;
        this.updateProxySaving = true;
        try {
          const r = await API.saveSettings({ update_proxy: this.updateProxy });
          this.settings = Object.assign(this.settings, r.settings || {});
          // 后端会把地址收敛（补 http://、丢掉不支持的协议），以它返回的为准，
          // 否则用户看到的和实际生效的不一致。
          this.updateProxy = (r.settings && r.settings.update_proxy) || "";
          const warn = (r.settings && r.settings.update_proxy_warning) || "";
          if (warn) {
            // 填了不支持的协议被忽略：必须说出来，否则用户以为代理生效了。
            this.toast(t("update.code." + warn), "err");
          } else if (this.updateProxy) {
            this.toast(t("update.proxySaved"));
          } else {
            this.toast(t("update.proxyCleared"));
          }
        } catch (e) {
          this.toast(this.errText(e, "act.saveProxy"), "err");
        } finally {
          this.updateProxySaving = false;
        }
      },

      async clearUpdateProxy() {
        this.updateProxy = "";
        await this.saveUpdateProxy();
      },

      // ---- GitHub Token ----
      // 匿名额度按出口 IP 计（60/小时），带 token 是 5000/小时、按 token 计。
      // 只影响 API 请求；token 只发给 api.github.com，不带去代理或下载地址。
      async saveUpdateToken() {
        if (this.updateTokenSaving) return;
        this.updateTokenSaving = true;
        try {
          const r = await API.saveSettings({ update_token: this.updateToken });
          this.settings = Object.assign(this.settings, r.settings || {});
          // 后端会去掉首尾空白（粘过来的 token 常带换行），以返回值回填输入框。
          this.updateToken = (r.settings && r.settings.update_token) || "";
          this.toast(t(this.updateToken ? "update.tokenSaved" : "update.tokenCleared"));
          // 换了 token，配额也变了：强制重查一次让显示跟上。
          this.checkUpdate(true);
        } catch (e) {
          /* 后端拒绝保存时会回一个语言中立的码；直接显示码用户看不懂，
             显示中文又没法跟着界面语言走。按码翻译一次，认不出来才回落原文。 */
          const msg = String(e.message || e);
          this.toast(msg === "tokenInvalid" ? t("update.tokenInvalid") : msg, "err");
        } finally {
          this.updateTokenSaving = false;
        }
      },

      async clearUpdateToken() {
        this.updateToken = "";
        await this.saveUpdateToken();
      },

      async runDiagnose() {
        if (this.diagnosing) return;
        this.diagnosing = true;
        this.diag = {};
        try {
          const r = await API.diagnose(this.activeId);
          this.diag = r.result || {};
        } catch (e) {
          this.diag = { steps: [{ name: t("set.conn"), ok: false, detail: String(e.message || e) }] };
        } finally {
          this.diagnosing = false;
        }
      },

      async loadLog() {
        try {
          const r = await API.log(200);
          this.logLines = r.lines || [];
        } catch (e) { /* log is best-effort */ }
      },

      // ---- notifications ----

      openChannelForm(ch) {
        if (ch) {
          this.channelForm = {
            id: ch.id, type: ch.type, name: ch.name,
            enabled: ch.enabled !== false,
            config: Object.assign({}, ch.config || {}),
          };
        } else {
          const first = Object.keys(this.channelTypes)[0] || "bark";
          this.channelForm = {
            id: "", type: first, name: this.chTypeLabel(first),
            enabled: true, config: {},
          };
        }
        this.onChannelType();
      },

      onChannelType() {
        const form = this.channelForm;
        if (!form) return;
        const meta = this.channelTypes[form.type] || {};
        if (!form.name) form.name = this.chTypeLabel(form.type);
        if (!form.config) form.config = {};
        (meta.fields || []).forEach(function (name) {
          if (form.config[name] === undefined) form.config[name] = "";
        });
      },

      async saveChannel() {
        const form = this.channelForm;
        if (!form) return;
        this.saving = true;
        try {
          // Secrets arrive masked; the server merges them field by field, so a
          // blank input keeps whatever is already stored.
          const r = await API.saveChannel({
            id: form.id || undefined, type: form.type, name: form.name,
            enabled: form.enabled !== false, config: form.config || {},
          });
          if (r.notify) this.notify = r.notify;
          this.channelForm = null;
          this.toast(t("set.channelSaved"));
        } catch (e) {
          this.toast(this.errText(e, "act.saveChannel"), "err");
        } finally {
          this.saving = false;
        }
      },

      removeChannel(ch) {
        this.confirmState = {
          title: t("set.delete"),
          body: t("set.deleteConfirm", { name: ch.name || ch.type }),
          danger: true,
          ok: async () => {
            this.confirmState = null;
            try {
              const r = await API.deleteChannel(ch.id);
              if (r.notify) this.notify = r.notify;
              this.toast(t("common.deleted"));
            } catch (e) {
              this.toast(this.errText(e, "act.deleteChannel"), "err");
            }
          },
        };
      },

      async testChannel(ch) {
        if (this.testing) return;
        this.testing = ch.id;
        try {
          const r = await API.testChannel(ch);
          this.toast(r.ok ? t("set.pushSent") : (r.detail || r.error || t("guest.failed", { msg: "?" })),
                     r.ok ? "" : "err");
        } catch (e) {
          this.toast(this.errText(e, "act.testChannel"), "err");
        } finally {
          this.testing = null;
          // The test is a delivery like any other, so it just became a new row.
          this.loadNotifyLog();
        }
      },

      // ---- update ----

      async checkUpdate(force) {
        if (force) this.updateChecking = true;
        try {
          const r = await API.checkUpdate(force);
          this.updateInfo = r || {};
          if (r && r.has_update) this.updateBaseline = this.appVersion;
          if (force && r) {
            this.toast(r.has_update ? t("update.found", { v: r.latest }) : t("update.none"));
          }
        } catch (e) {
          if (force) this.toast(t("update.fail", { msg: String(e.message || e) }), "err");
        } finally {
          this.updateChecking = false;
        }
      },

      /* 服务端只下发语言中立的状态，句子由界面按当前语言拼。
         错误优先按 code 翻译，取不到才回落到服务端的中文 detail —— 英文界面
         不能冒出中文句子。 */
      updateCodeText(code, arg) {
        if (!code) return "";
        const table = window.I18N.STRINGS[this.lang] || {};
        const key = "update.code." + code;
        return table[key] !== undefined ? t(key, { v: arg || "" }) : "";
      },

      /* 统一的失败收尾：设置页红字 + 任意页面可见的失败条。 */
      failInstall(code, arg, fallback) {
        const text = this.updateCodeText(code, arg) || fallback || "";
        this.updateError = t("update.installFailed", { v: text });
        this.updateFailText = this.updateError;
        this.updateInstallDetail = "";
      },

      dismissUpdateBanner() {
        this.updateBanner = false;
      },

      dismissUpdateFail() {
        this.updateFailText = "";
      },

      openUpdateSection() {
        this.setTab = "update";
        this.go("settings");
      },

      /* 只读一次状态，用于页面加载时判断「有没有回滚包可退」。更新页初始显示
         的这句提示必须和真实状态一致，不能等到出错才去问。 */
      async loadUpdateState() {
        try {
          const st = await API.updateStatus();
          if (st && typeof st.rollback === "boolean") {
            this.updateRollbackReady = st.rollback;
          }
          if (st && typeof st.attempt === "number") {
            this.updateAttempt = st.attempt;
          }
        } catch (e) {
          // 读不到就不显示那句提示，别猜
        }
      },

      /* 点「一键更新」先弹站内确认框：下载 + 卸载重装会打断正在用的页面，
         直接开始等于不给用户反悔的机会。 */
      installUpdate() {
        if (this.updateInstalling) return;
        if (!this.updateInfo || !this.updateInfo.has_update) {
          this.toast(t("update.upTitle"));
          return;
        }
        const latest = this.updateInfo.latest;
        this.confirmState = {
          title: t("update.oneClick"),
          body: t("update.confirm", { v: latest }),
          okText: t("update.oneClick"),
          // 与其它确认框保持同一套按钮层级：破坏性/不可逆的动作走 danger 样式
          danger: true,
          ok: async () => {
            this.confirmState = null;
            await this.runInstall();
          },
        };
      },

      /* 真正开始安装。
       *
       * 下载发生在 POST 里，所以轮询必须先起来再 await 那个请求，否则整段下载
       * 期间进度条一直停在零。遮罩随后一直留着，因为安装会把这个页面背后的
       * 服务停掉。 */
      async runInstall() {
        if (this.updateInstalling) return;
        this.updateError = "";
        this.updateFailText = "";
        this.updateInstallLog = "";
        this.updateInstallVersion = (this.updateInfo && this.updateInfo.latest) || "";
        this.updateInstallDetail = t("update.checking");
        this.updateProgressDone = 0;
        this.updateProgressTotal = 0;
        this.updatePeakPct = 0;
        this.updateInstalling = true;
        this.updateSawActive = false;
        this.updateBaseline = this.appVersion;

        /* 上一轮的失败状态还在服务端存着（它不会自己回 idle），而新一轮的请求
           要先跑完版本检查才改阶段。先单独读一次编号当基线：页面刚打开时内存
           里还没有任何编号，靠安装请求的返回值又太晚（它要等整个下载结束）。 */
        this.updateIgnoreAttempt = this.updateAttempt || 0;
        try {
          const base = await API.updateStatus();
          if (base && typeof base.attempt === "number") {
            this.updateIgnoreAttempt = base.attempt;
            this.updateAttempt = base.attempt;
          }
          if (base && typeof base.rollback === "boolean") {
            this.updateRollbackReady = base.rollback;
          }
        } catch (e) {
          // 读不到就退回内存里的值，不能因此挡住更新
        }

        this.pollUpdateProgress();
        try {
          const r = await API.installUpdate();
          if (!r || r.ok === false) {
            throw this.updateRefusal(r);
          }
          if (typeof r.attempt === "number") this.updateAttempt = r.attempt;
          this.updateRollbackReady = !!r.rollback;
          /* 这里不再另起一条 /api/health 轮询：遮罩本身已经在跟 update_status，
             它带着 attempt / phase / current，版本一变化就会收尾。两个通道同时
             写同一个 updateInstallDetail，谁最后写谁显示 —— 服务停掉的瞬间
             health 那条把「安装包已就绪」覆盖成「准备中…」，看起来像卡住了。 */
        } catch (e) {
          this.updateInstalling = false;
          this.stopUpdatePolling();
          if (e && e.code !== undefined) {
            this.failInstall(e.code, e.arg, e.message);
          } else {
            this.failInstall("", "", this.netErrText(e));
          }
          this.toast(this.updateError, "err");
        }
      },

      /* 服务端拒绝时下发的是语言中立的 code，界面自己翻译。 */
      updateRefusal(res) {
        const err = new Error((res && (res.error || res.detail)) || "install failed");
        err.code = (res && res.code) || "";
        err.arg = (res && res.latest) || "";
        return err;
      },

      /* 服务端进度是瞬时快照，两次轮询之间可能差几十个百分点。显示值只增不减，
         避免进度条回头跳。阶段文案一律本地拼，detail 只在失败时才有意义。 */
      applyUpdateState(st) {
        if (!st) return;
        /* 三条收敛规则，缺一条界面就会被旧快照打回去：
           1. 阶段只允许前进（checking < downloading < verifying < installing）
           2. total 只增不减，且只在 downloading 分支内累积
           3. 单调性只在同一 attempt 内成立，attempt 变了整体重置 */
        const ORDER = { checking: 0, downloading: 1, verifying: 2, installing: 3 };
        const rawPhase = String(st.phase || "");
        const attempt = typeof st.attempt === "number" ? st.attempt : 0;
        if (attempt !== this.updateMonoAttempt) {
          this.updateMonoAttempt = attempt;
          this.updateProgressDone = 0;
          this.updateProgressTotal = 0;
          this.updatePeakPct = 0;
          this._updateMonoPhase = "";
        }
        const prevRank = ORDER[this._updateMonoPhase];
        const nextRank = ORDER[rawPhase];
        if (prevRank !== undefined && nextRank !== undefined && nextRank < prevRank) {
          return;
        }
        if (nextRank !== undefined) this._updateMonoPhase = rawPhase;

        const done = Number(st.done) || 0;
        const total = Number(st.total) || 0;
        if (done > this.updateProgressDone) this.updateProgressDone = done;
        if (rawPhase === "downloading") {
          if (total > this.updateProgressTotal) this.updateProgressTotal = total;
        } else if (rawPhase) {
          /* 校验/安装阶段没有可测总量：清零让进度区退回「准备中」，
             不假装还有一个百分比在走。这是有意为之，不算「减少」。 */
          this.updateProgressTotal = 0;
        }
        if (typeof st.rollback === "boolean") this.updateRollbackReady = st.rollback;
        if (rawPhase === "checking") {
          this.updateInstallDetail = t("update.checking");
        } else if (rawPhase === "downloading") {
          this.updateInstallDetail = t("update.downloading");
        } else if (rawPhase === "verifying") {
          this.updateInstallDetail = t("update.verifying");
        } else if (rawPhase === "installing") {
          this.updateInstallDetail = t("update.restarting");
        }
        if (rawPhase === "downloading" || rawPhase === "verifying" || rawPhase === "installing") {
          this.updateSawActive = true;
        }
      },

      pollUpdateProgress() {
        this.stopUpdatePolling();
        const self = this;
        let misses = 0;
        const tick = async () => {
          try {
            const st = await API.updateStatus();
            misses = 0;
            if (!st) {
              self.updatePollTimer = setTimeout(tick, 400);
              return;
            }
            if (typeof st.attempt === "number") self.updateAttempt = st.attempt;
            /* 安装日志尾部每次都收下，但只在失败时展示（模板按 updateError 判断）。 */
            if (typeof st.log === "string") self.updateInstallLog = st.log;
            if (st.phase === "failed") {
              /* 服务端不会自己回 idle。编号没变就说明这条死信属于上一轮，
                 等这一轮真正开始。 */
              if (typeof st.attempt === "number" &&
                  st.attempt <= self.updateIgnoreAttempt) {
                self.updatePollTimer = setTimeout(tick, 400);
                return;
              }
              self.updateInstalling = false;
              self.failInstall(st.code || "", st.arg || "", st.detail || "");
              return;
            }
            /* 新版本已上线：面板报告的版本号不再是安装前那个。 */
            if (st.current && self.updateBaseline &&
                st.current !== self.updateBaseline) {
              self.finishUpdate(st.current);
              return;
            }
            /* 升级中途面板被换掉、新版本却没起来时，脚本会装回旧包再启动。
               于是回到这里的是「同一个版本 + 全新的 idle」，而内存里
               updateInstalling 还是 true，原先会一直轮询下去。 */
            if (st.phase === "idle" && self.updateSawActive) {
              const tail = String(st.log || "");
              const rolled = /rolling back/.test(tail);
              self.updateInstalling = false;
              self.failInstall("", "",
                t(rolled ? "update.rolledBack" : "update.installTimeout"));
              return;
            }
            self.applyUpdateState(st);
          } catch (e) {
            /* 面板被卸载/重启期间接口会连续失败若干次，这是升级的正常过程，
               只要它还会回来就继续等。 */
            misses += 1;
            if (misses > 180) {
              self.updateInstalling = false;
              self.failInstall("", "", t("update.installTimeout"));
              return;
            }
          }
          self.updatePollTimer = setTimeout(tick, 400);
        };
        this.updatePollTimer = setTimeout(tick, 0);
      },

      stopUpdatePolling() {
        if (this.updatePollTimer) {
          clearTimeout(this.updatePollTimer);
          this.updatePollTimer = null;
        }
      },

      /* 装好了：遮罩里的阶段文字换成完成结论，1.5 秒后整体重新加载。
         面板在升级过程中被卸载重装，前端内存状态（版本号、设置、路由）都还是
         旧的，只刷新数据不够。

         这里不再弹 toast：遮罩上那行已经把「已更新到 vX，正在刷新…」写全了，
         右下角再飘一条同样的话是重复，而且遮罩一关它就失去上下文。 */
      finishUpdate(version) {
        const self = this;
        /* 这里的两个计数器是字节数，不是百分比：写 100/100 会让界面显示成
           「100 B / 100 B」。下载结束后真实总量本来就在，保持不动；下载阶段没
           拿到总量的情况下 total 就是 0，进度区退回「准备中」，不编数字。 */
        this.updateInstallDetail = t("update.done", { v: version || "" });
        setTimeout(function () {
          self.updateInstalling = false;
          self.reloadWhenBack(0);
        }, 1500);
      },

      /* 装完后的自动刷新要等面板真的回来再刷。
         升级脚本是「停服务 → 卸载 → 安装 → 启动」，成功结论出现的那一刻服务
         往往正要停：这时立刻 location.reload() 等于主动撞进离线空窗。

         也不能把「刷新页面」当成唯一手段：手机 App 的 webview 会静默拦下
         location.reload()（不报错、不跳转，try/catch 兜不住），而「立即重新
         加载」按钮只在探测**失败**时才出现。探测成功但刷新被拦，正好落进两者
         之间 —— 既没刷新也没有按钮，遮罩停在「已更新到 vX，正在刷新…」。
         所以探到面板回来后先做一件不依赖跳转的事，再尝试刷新。 */
      reloadWhenBack(attempt) {
        const self = this;
        const n = Number(attempt) || 0;
        /* 3 秒上限：面板还在重启时连接可能一直挂着不返回，没有上限就永远
           走不到 catch，退避重试和「立即重新加载」都出不来。 */
        API.updateStatus({ timeout: 3000 }).then(function () {
          self.settleUpdateInPlace();
          try { location.reload(); } catch (e) { /* ignore */ }
        }).catch(function () {
          if (n >= 4) self.updateReloadReady = true;
          if (n >= 100) { try { location.reload(); } catch (e) { /* ignore */ } return; }
          setTimeout(function () { self.reloadWhenBack(n + 1); }, 800);
        });
      },

      /* 刷新被拦时的兜底：收起遮罩、把数据换成新进程的。
         全是普通接口调用，不依赖任何浏览器跳转能力，一定能做到。
         bootstrap 内部自带 try/catch（失败走 quietPollError），不会 reject。 */
      settleUpdateInPlace() {
        this.updateInstalling = false;
        this.updateReloadReady = false;
        this.bootstrap();
      },

      reloadNow() {
        try { location.reload(); } catch (e) { /* ignore */ }
      },

      // ---- maintenance ----

      async loadMaint() {
        try {
          const r = await API.backupStatus();
          this.maint = Object.assign(this.maint, r || {});
          if (!this.maint.backups) this.maint.backups = [];
          this.autoForm.auto_backup_enabled = !!this.maint.enabled;
          this.autoForm.auto_backup_interval_hours = Number(this.maint.interval_hours) || 24;
          this.autoForm.auto_backup_retention_days = Number(this.maint.retention_days) || 7;
        } catch (e) {
          this.quietPollError(e);
        }
      },

      /* The downloaded copy is redacted: it leaves the device, so it must not
         carry the PVE tokens. The on-device automatic backups are the ones that
         keep them, because a restore that needed every token retyped would not
         be a backup. */
      async exportBackup() {
        try {
          await API.backupExport();
          this.toast(t("backup.exported"));
        } catch (e) {
          this.toast(this.errText(e, "act.exportConfig"), "err");
        }
      },

      async exportToFolder() {
        if (this.maintBusy) return;
        this.maintBusy = true;
        try {
          const r = await API.backupToFolder();
          this.toast(t("backup.exportedTo", { path: r.path || "?" }));
          await this.loadMaint();
        } catch (e) {
          this.toast(this.errText(e, "act.writeBackupDir"), "err");
        } finally {
          this.maintBusy = false;
        }
      },

      onPickBackup(ev) {
        const f = (ev.target.files || [])[0];
        this.backupFile = f || null;
      },

      doImport() {
        const file = this.backupFile;
        if (!file) return;
        this.confirmState = {
          title: t("backup.import"),
          body: t("backup.importWarning"),
          danger: true,
          ok: async () => {
            this.confirmState = null;
            this.maintBusy = true;
            try {
              const text = await file.text();
              const r = await API.backupImport(text);
              this.toast(t("backup.done", { n: (r.restored && r.restored.servers) || 0 }));
              this.backupFile = null;
              await this.bootstrap(true);
              await this.loadMaint();
            } catch (e) {
              this.toast(t("backup.importFail", { msg: String(e.message || e) }), "err");
            } finally {
              this.maintBusy = false;
            }
          },
        };
      },

      async saveAuto() {
        if (this.maintBusy) return;
        this.maintBusy = true;
        try {
          await this.saveSettings({
            auto_backup_enabled: !!this.autoForm.auto_backup_enabled,
            auto_backup_interval_hours: Number(this.autoForm.auto_backup_interval_hours) || 24,
            auto_backup_retention_days: Number(this.autoForm.auto_backup_retention_days) || 7,
          }, true);
          this.toast(t("set.autoBackupSaved"));
          await this.loadMaint();
        } catch (e) {
          this.toast(this.errText(e, "act.saveAutoBackup"), "err");
        } finally {
          this.maintBusy = false;
        }
      },

      async runBackupNow() {
        if (this.maintBusy) return;
        this.maintBusy = true;
        try {
          const r = await API.backupRun();
          this.toast(t("backup.runDone", { name: r.name || "?" }));
          await this.loadMaint();
        } catch (e) {
          this.toast(this.errText(e, "act.runBackup"), "err");
        } finally {
          this.maintBusy = false;
        }
      },

      askRestore(b) {
        this.confirmState = {
          title: t("backup.restore"),
          body: t("backup.restoreConfirm"),
          danger: true,
          ok: async () => {
            this.confirmState = null;
            this.maintBusy = true;
            try {
              const r = await API.backupRestore(b.name);
              this.toast(t("backup.done", { n: (r.restored && r.restored.servers) || 0 }));
              await this.bootstrap(true);
              await this.loadMaint();
            } catch (e) {
              this.toast(t("backup.importFail", { msg: String(e.message || e) }), "err");
            } finally {
              this.maintBusy = false;
            }
          },
        };
      },

      askDeleteBackup(b) {
        this.confirmState = {
          title: t("backup.delete"),
          body: t("backup.deleteConfirm", { name: b.name }),
          danger: true,
          ok: async () => {
            this.confirmState = null;
            try {
              await API.backupDelete(b.name);
              this.toast(t("backup.deleted"));
              await this.loadMaint();
            } catch (e) {
              this.toast(this.errText(e, "act.deleteBackup"), "err");
            }
          },
        };
      },

      // ---- storage ----

      async loadStorage() {
        this.storageLoading = true;
        try {
          const r = await API.storage();
          this.storage = Object.assign(this.storage, r || {});
          if (!Array.isArray(this.storage.items)) this.storage.items = [];
          if (!Array.isArray(this.storage.updates)) this.storage.updates = [];
        } catch (e) {
          this.toast(this.errText(e, "act.loadStorage"), "err");
        } finally {
          this.storageLoading = false;
        }
      },

      /* Confirm before deleting anything, and say how much it would free.
         target = updates (cached packages) / logs / all. */
      askCleanup(target) {
        const self = this;
        const titles = {
          updates: "storage.cleanUpdates",
          logs: "storage.cleanLogs",
          all: "storage.cleanAll",
        };
        const bodies = {
          updates: "storage.cleanUpdatesText",
          logs: "storage.cleanLogsText",
          all: "storage.cleanAllText",
        };
        const freed = (this.storageReclaim[target] || 0);
        this.confirmState = {
          title: t(titles[target] || titles.all),
          body: t(bodies[target] || bodies.all, { v: window.FMT.fmtBytes(freed) }),
          danger: target === "all",
          ok: async () => {
            self.confirmState = null;
            await self.runCleanup(target);
          },
        };
      },

      async runCleanup(target) {
        if (this.storageBusy) return;
        this.storageBusy = target;
        try {
          const keep = Number(this.storage && this.storage.updates_keep) || 2;
          const r = await API.storageCleanup(target, keep);
          this.toast(t("storage.cleaned", { v: window.FMT.fmtBytes((r && r.freed) || 0) }));
          await this.loadStorage();
          // the log page caches what it fetched; those files just changed
          this.logLines = [];
          this.loadLog();
        } catch (e) {
          // 409 means a download is running: that is a state, not a failure
          const code = (e && e.code) || "";
          if (code === "busy") {
            this.toast(t("storage.cleanBusy"), "err");
          } else {
            const text = this.updateCodeText(code, "") || String((e && e.message) || e);
            this.toast(t("storage.cleanFailed", { msg: text }), "err");
          }
        } finally {
          this.storageBusy = "";
        }
      },

      // ---- delivery records ----

      async loadNotifyLog() {
        if (this.notifyLogLoading) return;
        this.notifyLogLoading = true;
        try {
          const r = await API.notifyLog(120);
          this.notifyLog = (r && r.records) || [];
          this.notifyLogTotal = r && r.total !== undefined ? r.total : this.notifyLog.length;
          if (r && r.max) this.notifyLogMax = r.max;
        } catch (e) {
          // keep whatever is already on screen: a failed refresh must not wipe
          // the history the operator is reading
        } finally {
          this.notifyLogLoading = false;
          this.$nextTick(this.measureNotifyLog);
        }
      },

      /* Lock the list to the height of its first few rows so a long history
         scrolls inside the card instead of pushing the section down the page. */
      measureNotifyLog() {
        const box = this.$refs.notifyLogList;
        if (!box) return;
        const rows = Array.prototype.slice.call(box.children, 0, NOTIFY_LOG_ROWS);
        if (!rows.length) {
          this.notifyLogHeight = 0;
          return;
        }
        let h = 0;
        rows.forEach(function (row) { h += row.getBoundingClientRect().height; });
        h += NOTIFY_LOG_GAP * (rows.length - 1);
        this.notifyLogHeight = Math.ceil(h);
      },

      notifyEventLabel(event) {
        const key = "notifyLog.event." + (event || "manual");
        const table = window.I18N.STRINGS[this.lang] || {};
        return table[key] !== undefined ? t(key) : (event || "");
      },

      askClearNotifyLog() {
        if (!this.notifyLog.length) return;
        const self = this;
        this.confirmState = {
          title: t("notifyLog.clear"),
          body: t("notifyLog.clearConfirm"),
          danger: true,
          ok: async () => {
            self.confirmState = null;
            self.clearingNotifyLog = true;
            try {
              await API.clearNotifyLog();
              self.notifyLog = [];
              self.notifyLogTotal = 0;
              self.toast(t("notifyLog.cleared"));
            } catch (e) {
              self.toast(self.errText(e, "act.clearNotifyLog"), "err");
            } finally {
              self.clearingNotifyLog = false;
            }
          },
        };
      },

      // ---- canvas ----

      drawNodeChart() {
        const el = this.$refs.nodeChart;
        if (!el || !el.isConnected) return;
        if (!this._chart) this._chart = new CHART.LineChart(el);
        this._chart.attach(el);
        const pts = (this.snapshot && this.snapshot.rrd) || [];
        this._chart.setData(pts, this.nodeSeries, function (v) {
          return (Number(v) || 0).toFixed(1) + "%";
        }, this.timeframe, t("common.chartEmpty"));
      },

      drawRings() {
        if (this.view !== "storage") return;
        const self = this;
        this.storages.forEach(function (s) {
          const key = "ring-" + s.node + "-" + s.storage;
          const el = self.$refs[key];
          const canvas = Array.isArray(el) ? el[0] : el;
          if (!canvas || !canvas.isConnected) return;
          CHART.drawRing(canvas, s.frac, "",
                         s.frac >= 0.9 ? "err" : s.frac >= 0.85 ? "warn" : "");
        });
      },
    },

    watch: {
      setTab(id) {
        if (id === "maint") this.loadMaint();
        if (id === "storage") this.loadStorage();
        if (id === "notify") this.loadNotifyLog();
        if (id === "update") { this.checkUpdate(false); this.loadUpdateState(); }
      },
      notifyLogFilter() { this.$nextTick(this.measureNotifyLog); },
      lang() {
        this.$nextTick(() => {
          this.measureNotifyLog(); this.drawNodeChart(); this.drawRings(); this.drawDetailCharts();
        });
      },
      updateProgressPct(v) {
        if (v > this.updatePeakPct) this.updatePeakPct = v;
      },
    },

    mounted() {
      try {
        const th = localStorage.getItem("pvepanel.theme");
        if (th && THEMES.indexOf(th) >= 0) this.theme = th;
        const lg = localStorage.getItem("pvepanel.lang");
        if (lg === "en" || lg === "zh") this.lang = lg;
      } catch (e) {}
      window.I18N.setLang(this.lang);
      this.applyTheme();
      this.navOpen = false;

      // The view can be chosen from the URL so screenshots and deep links land
      // on a specific page; the panel itself has no router.
      try {
        const q = new URLSearchParams(window.location.search);
        const v = q.get("view");
        if (v && this.navItems.some(function (n) { return n.id === v; })) this.view = v;
        const tab = q.get("tab");
        if (tab && ["servers", "notify", "maint", "storage", "update", "ui"].indexOf(tab) >= 0) {
          this.view = "settings";
          this.setTab = tab;
        }
        const th = q.get("theme");
        if (th && THEMES.indexOf(th) >= 0) { this.theme = th; this.applyTheme(); }
        const lg = q.get("lang");
        if (lg === "en" || lg === "zh") { this.lang = lg; window.I18N.setLang(lg); }
        const s = q.get("server");
        if (s) this.activeId = s;
        // timeframe is deep-linkable too: the chart's tick spacing differs per
        // range, so a bug report about the axis needs to name the range.
        const tf = q.get("tf");
        if (tf && ["hour", "day", "week", "month", "year"].indexOf(tf) >= 0) this.timeframe = tf;
      } catch (e) {}

      this.bootstrap(false).then(() => {
        // bootstrap 只在服务端缓存里已有结果时才带回 update，全新鲜启动时是空的。
        // 启动后补一次检查，否则「有新版本」的横幅要等用户先点进设置页才会出现。
        if (!this.updateInfo || this.updateInfo.checked === undefined) {
          this.checkUpdate(false);
        }
      });
      if (this.view === "settings") {
        this.loadLog();
        this.ensureMwinDrafts();
        if (this.setTab === "maint") this.loadMaint();
        if (this.setTab === "storage") this.loadStorage();
        if (this.setTab === "notify") this.loadNotifyLog();
      }
      if (this.view === "fleet") this.loadFleet();
      if (this.view === "disks") this.loadBCover();
      window.addEventListener("keydown", (ev) => {
        if (ev.key === "Escape" && this.detail) this.closeDetail();
      });

      if (window.matchMedia) {
        const mq = window.matchMedia("(prefers-color-scheme: dark)");
        if (mq.addEventListener) {
          mq.addEventListener("change", () => {
            if (this.theme === "auto") { this.applyTheme(); this.drawNodeChart(); }
          });
        }
      }
      window.addEventListener("resize", () => {
        this.drawNodeChart(); this.drawRings(); this.drawDetailCharts();
      });
    },
  });

  app.mount("#app");
})();

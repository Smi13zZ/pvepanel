/* pvepanel - thin wrapper over the local panel API.
 *
 * Every call is same-origin and relative. That is not a style preference: the
 * desktop entry opens this page inside an iframe mounted at
 * /cgi/ThirdParty/fn-pvepanel/index.cgi/, so an absolute path would escape the
 * mount point and land on the NAS itself.
 */
(function () {
  "use strict";

  function req(path, opts) {
    opts = opts || {};
    const init = {
      method: opts.method || "GET",
      headers: { "Accept": "application/json" },
      cache: "no-store",
    };
    /* 超时：升级收尾的探测必须设。面板停服那段时间，TCP 连接可能既不返回
       也不立刻 RST，fetch 会一直挂着；reloadWhenBack 靠 catch 推进退避重试，
       挂住就等于永远不重试，遮罩停在「已更新到 vX」不再动，看着就是卡死。 */
    const timeoutMs = Number(opts.timeout) || 0;
    if (timeoutMs > 0 && typeof AbortController === "function") {
      const ctrl = new AbortController();
      init.signal = ctrl.signal;
      setTimeout(function () { try { ctrl.abort(); } catch (e) { /* ignore */ } }, timeoutMs);
    }
    if (opts.body !== undefined) {
      init.headers["Content-Type"] = "application/json";
      init.body = JSON.stringify(opts.body);
    }
    return fetch(path, init).then(function (r) {
      return r.json().catch(function () {
        throw new Error("服务返回了非 JSON 内容（HTTP " + r.status + "）");
      }).then(function (doc) {
        if (!r.ok) {
          /* 服务端下发的 code 是语言中立的，界面据此自己翻译；status 也带上，
             调用方要区分 409 这类「状态不是失败」的情况时不必去解析文案。 */
          const err = new Error(doc.error || ("HTTP " + r.status));
          err.code = doc.code || "";
          err.status = r.status;
          throw err;
        }
        return doc;
      });
    });
  }

  function post(path, body) {
    return req(path, { method: "POST", body: body || {} });
  }

  /* Binary download that has to survive the WebView: the anchor's download
   * attribute is ignored by the fnOS phone app, so the blob goes through
   * createObjectURL. application/octet-stream (not json) is what makes the
   * Android WebView treat the response as a file instead of rendering it. */
  function download(path, filename) {
    return fetch(path, { cache: "no-store" }).then(function (r) {
      if (!r.ok) throw new Error("HTTP " + r.status);
      return r.blob();
    }).then(function (blob) {
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = filename;
      a.rel = "noopener";
      document.body.appendChild(a);
      a.click();
      setTimeout(function () {
        document.body.removeChild(a);
        URL.revokeObjectURL(url);
      }, 0);
    });
  }

  window.API = {
    bootstrap: function (force, server, tf) {
      const q = [];
      if (force) q.push("force=1");
      if (server) q.push("server=" + encodeURIComponent(server));
      if (tf) q.push("tf=" + encodeURIComponent(tf));
      return req("./api/bootstrap" + (q.length ? "?" + q.join("&") : ""));
    },
    snapshot: function (force, tf) {
      return req("./api/snapshot" + (force ? "?force=1" : ""));
    },
    snapshotUrl: function (url) { return req(url); },
    settings: function () { return req("./api/settings"); },
    saveSettings: function (patch) { return post("./api/settings", patch); },
    saveServer: function (rec) { return post("./api/server", rec); },
    deleteServer: function (id) { return post("./api/server/delete", { id: id }); },
    setActive: function (id) { return post("./api/active", { id: id }); },
    testServer: function (payload) { return post("./api/server/test", payload); },
    guestAction: function (payload) { return post("./api/guest/action", payload); },
    /* 只改一条告警的忽略状态。故意不传整份 settings：这份草稿里带着其它
       分区（包括打码后的密钥），整份回传会把标记当成新值存进去。 */
    ignoreAlert: function (server, key, ignore) {
      return post("./api/alerts/ignore", { server: server, key: key, ignore: !!ignore });
    },
    notify: function () { return req("./api/notify"); },
    notifyLog: function (limit) {
      return req("./api/notify/log" + (limit ? "?limit=" + limit : ""));
    },
    clearNotifyLog: function () {
      return req("./api/notify/log", { method: "DELETE" }).then(function (doc) {
        if (!doc.ok) throw new Error(doc.error || "清空失败");
        return doc;
      });
    },
    saveChannel: function (ch) { return post("./api/notify/channel", ch); },
    deleteChannel: function (id) { return post("./api/notify/channel", { id: id, _delete: true }); },
    testChannel: function (ch) { return post("./api/notify/test", ch); },

    checkUpdate: function (force) {
      return force ? post("./api/update/check", { force: true })
                   : req("./api/update/check");
    },
    installUpdate: function () { return post("./api/update/install", {}); },
    /* opts 可选：升级收尾的探测要带 timeout，见 req() 里的说明。 */
    updateStatus: function (opts) { return req("./api/update/status", opts); },

    storage: function () { return req("./api/storage"); },
    storageCleanup: function (target, keep) {
      return post("./api/storage/cleanup", { target: target, keep: keep });
    },

    backupStatus: function () { return req("./api/backup/status"); },
    fleet: function () { return req("./api/fleet"); },
    guestDetail: function (q) {
      return req("./api/guest/detail?" + q, { timeout: 30000 });
    },
    backupCoverage: function (server) {
      return req("./api/backup/coverage" + (server ? "?server=" + encodeURIComponent(server) : ""),
                 { timeout: 60000 });
    },
    backupExport: function () { return download("./api/backup/export", "pvepanel-backup.json"); },
    backupToFolder: function () { return post("./api/backup/to-folder", {}); },
    backupRun: function () { return post("./api/backup/run", {}); },
    backupRestore: function (name) { return post("./api/backup/restore", { name: name }); },
    backupDelete: function (name) { return post("./api/backup/delete", { name: name }); },
    backupImport: function (text) {
      return fetch("./api/backup/import", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: text,
      }).then(function (r) {
        return r.json().catch(function () { throw new Error("HTTP " + r.status); })
          .then(function (doc) {
            if (!r.ok || doc.ok === false) throw new Error(doc.error || ("HTTP " + r.status));
            return doc;
          });
      });
    },

    diagnose: function (server) {
      return req("./api/diagnose" + (server ? "?server=" + encodeURIComponent(server) : ""));
    },
    log: function (lines) { return req("./api/log?lines=" + (lines || 200)); },
    refresh: function (server, tf) {
      const q = [];
      if (server) q.push("server=" + encodeURIComponent(server));
      if (tf) q.push("tf=" + encodeURIComponent(tf));
      return post("./api/refresh" + (q.length ? "?" + q.join("&") : ""), {});
    },
  };
})();

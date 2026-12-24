/* pvepanel - dependency-free canvas charts (RRD line, usage ring, sparkline) */
(function () {
  "use strict";

  function cssVar(name, fallback) {
    const v = getComputedStyle(document.documentElement).getPropertyValue(name);
    return (v && v.trim()) || fallback;
  }

  /* devicePixelRatio handling has to run on every draw: the canvas is sized by
     CSS, and a theme switch or a window resize changes that. */
  function fitCanvas(canvas, minH) {
    const dpr = window.devicePixelRatio || 1;
    const rect = canvas.getBoundingClientRect();
    const w = Math.max(1, Math.floor(rect.width));
    const h = Math.max(1, Math.floor(rect.height || minH || 160));
    if (canvas.width !== Math.floor(w * dpr) || canvas.height !== Math.floor(h * dpr)) {
      canvas.width = Math.floor(w * dpr);
      canvas.height = Math.floor(h * dpr);
    }
    const ctx = canvas.getContext("2d");
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, w, h);
    return { ctx: ctx, w: w, h: h };
  }

  function hexA(color, a) {
    const m = /^#([0-9a-f]{6})$/i.exec(color);
    if (!m) return color;
    const n = parseInt(m[1], 16);
    return "rgba(" + ((n >> 16) & 255) + "," + ((n >> 8) & 255) + "," + (n & 255) + "," + a + ")";
  }

  function chartWord(key, zh, en) {
    try {
      if (window.I18N && typeof window.I18N.t === "function" && window.I18N.STRINGS) {
        const v = window.I18N.t(key);
        if (v && v !== key) return v;
      }
    } catch (e) {}
    const lang = (window.I18N && window.I18N.getLang && window.I18N.getLang()) || "zh";
    return lang === "en" ? en : zh;
  }

  /* ------------------------------------------------------------------ *
   * Y axis
   *
   * Every gridline must print a round number. Pick the smallest step from
   * {1, 2, 2.5, 5} x 10^k such that the peak needs 1..4 intervals:
   *   90%     -> 0 / 25 / 50 / 75 / 100%
   *   53%     -> 0 / 20 / 40 / 60%
   *   100.4%  -> capped at 100 (a percentage beyond 100 is rounding noise)
   * Throughput uses binary units (B / KiB / MiB) so the axis and the
   * "KB/s · MB/s" readouts agree.
   * ------------------------------------------------------------------ */
  const NICE_STEPS = [1, 2, 2.5, 5];

  function axisFor(peak, kind) {
    const binary = kind === "rate";
    if (!(peak > 0)) {
      if (binary) return { top: 4 * 1024, n: 4, step: 1024, factor: 1024, unit: "K" };
      return { top: 1, n: 4, step: 0.25, factor: 1, unit: "%" };
    }
    let factor = 1, unit = binary ? "" : "%";
    if (binary) {
      if (peak >= 1048576) { factor = 1048576; unit = "M"; }
      else if (peak >= 1024) { factor = 1024; unit = "K"; }
    }
    const p = binary ? peak / factor : Math.min(100, peak);
    const startExp = Math.floor(Math.log10(p / 4)) - 1;
    for (let e = startExp; e <= startExp + 6; e++) {
      const base = Math.pow(10, e);
      for (let i = 0; i < NICE_STEPS.length; i++) {
        const st = NICE_STEPS[i] * base;
        const n = Math.ceil(p / st - 1e-9);
        if (n >= 1 && n <= 4) {
          return { top: n * st * factor, n: n, step: st * factor, factor: factor, unit: unit };
        }
      }
    }
    return { top: p * factor, n: 4, step: p * factor / 4, factor: factor, unit: unit };
  }

  function decimalsFor(step) {
    for (let d = 0; d <= 4; d++) {
      const s = step * Math.pow(10, d);
      if (Math.abs(s - Math.round(s)) < 1e-6) return d;
    }
    return 4;
  }

  function axisLabel(v, ax) {
    if (v === 0) return ax.unit === "%" ? "0%" : "0";
    const dec = ax.unit === "%" ? decimalsFor(ax.step) : decimalsFor(ax.step / ax.factor);
    const x = ax.unit === "%" ? v : v / ax.factor;
    // trim trailing zeroes so one axis can read 0 / 0.25 / 0.5 / 0.75 / 1%
    const s = parseFloat(x.toFixed(dec)).toString();
    return s + ax.unit;
  }

  /* ------------------------------------------------------------------ *
   * Time axis
   *
   * Ticks are real calendar boundaries (whole 10 minutes, whole hours, local
   * midnights, first days of months), evenly spaced, and chosen so that the
   * LAST tick sits on the end of the window: a year view always reaches its
   * December, a week view its last day. When the plot is too narrow for the
   * next finer step the step grows (10 -> 15 -> 30 min, 5 -> 10 -> 14 days,
   * 2 -> 3 -> 6 months), never the other way around, so the right edge of
   * the chart never ends up without a date.
   *
   * The Date object does the stepping, so DST changes and months of unequal
   * length cannot drift the labels.
   * ------------------------------------------------------------------ */
  const X_GAP = 18; // minimum clear space between two labels, px

  function pad2(n) { return String(n).padStart(2, "0"); }

  function tickText(ts, kind) {
    const d = new Date(ts * 1000);
    if (kind === "hm") return pad2(d.getHours()) + ":" + pad2(d.getMinutes());
    if (kind === "md") return pad2(d.getMonth() + 1) + "-" + pad2(d.getDate());
    return d.getFullYear() + "-" + pad2(d.getMonth() + 1);
  }

  function hourBoundaries(t0, t1, stepMin) {
    const out = [];
    const d = new Date(t0 * 1000);
    const ms = stepMin * 60000;
    // First boundary strictly after t0: a tick sitting exactly on the left
    // edge would have to have its centred label nudged inward.
    d.setTime(Math.floor(d.getTime() / ms) * ms + ms);
    for (let i = 0; i < 800 && d.getTime() / 1000 <= t1 + 1; i++) {
      if (d.getTime() / 1000 >= t0) out.push(Math.floor(d.getTime() / 1000));
      d.setTime(d.getTime() + ms);
    }
    return out;
  }

  function dayHourBoundaries(t0, t1, stepHours) {
    const out = [];
    const d = new Date(t0 * 1000);
    d.setMinutes(0, 0, 0);
    d.setHours(Math.ceil(d.getHours() / stepHours) * stepHours);
    for (let i = 0; i < 80 && d.getTime() / 1000 <= t1 + 1; i++) {
      if (d.getTime() / 1000 >= t0) out.push(Math.floor(d.getTime() / 1000));
      d.setHours(d.getHours() + stepHours);
    }
    return out;
  }

  function dayBoundaries(t0, t1) {
    const out = [];
    const d = new Date(t0 * 1000);
    d.setHours(0, 0, 0, 0);
    if (Math.floor(d.getTime() / 1000) < t0) d.setDate(d.getDate() + 1);
    for (let i = 0; i < 500 && d.getTime() / 1000 <= t1 + 1; i++) {
      out.push(Math.floor(d.getTime() / 1000));
      d.setDate(d.getDate() + 1);
    }
    return out;
  }

  function monthBoundaries(t0, t1) {
    const out = [];
    const d = new Date(t0 * 1000);
    d.setDate(1);
    d.setHours(0, 0, 0, 0);
    if (Math.floor(d.getTime() / 1000) < t0) d.setMonth(d.getMonth() + 1);
    for (let i = 0; i < 240 && d.getTime() / 1000 <= t1 + 1; i++) {
      out.push(Math.floor(d.getTime() / 1000));
      d.setMonth(d.getMonth() + 1);
    }
    return out;
  }

  /* Returns [{t, x, label, w}] with x relative to the left of the plot area. */
  function xTicks(tf, t0, t1, gw, measure) {
    const xOf = function (t) { return ((t - t0) / Math.max(1, t1 - t0)) * gw; };
    function arrange(list, kind) {
      return list.map(function (t) {
        const s = tickText(t, kind);
        return { t: t, x: xOf(t), label: s, w: measure(s) };
      });
    }
    function fits(arr) {
      if (arr.length < 2 || arr.length > 7) return false;
      for (let i = 1; i < arr.length; i++) {
        const a = arr[i - 1], b = arr[i];
        if (b.x - a.x < (a.w + b.w) / 2 + X_GAP) return false;
      }
      return true;
    }
    let fallback = null, fallbackKind = "hm";
    function attempt(list, kind) {
      if (!list || !list.length) return null;
      const arr = arrange(list, kind);
      if (!fallback) { fallback = arr; fallbackKind = kind; } // finest list wins as last resort
      return fits(arr) ? arr : null;
    }

    if (tf === "hour") {
      for (const m of [10, 15, 30, 60]) {
        const got = attempt(hourBoundaries(t0, t1, m), "hm");
        if (got) return got;
      }
    } else if (tf === "day") {
      for (const h of [2, 3, 4, 6, 8, 12]) {
        const got = attempt(dayHourBoundaries(t0, t1, h), "hm");
        if (got) return got;
      }
    } else if (tf === "week" || tf === "month") {
      const days = dayBoundaries(t0, t1);
      const strides = tf === "week" ? [1, 2, 3, 7] : [1, 2, 3, 4, 5, 7, 10, 14];
      for (const s of strides) {
        const list = [];
        // count back from the window's last day so that day is always labelled
        for (let i = days.length - 1; i >= 0; i -= s) list.unshift(days[i]);
        const got = attempt(list, "md");
        if (got) return got;
      }
    } else {
      const months = monthBoundaries(t0, t1);
      for (const s of [1, 2, 3, 4, 6]) {
        const list = [];
        // count back from the window's last month so December stays labelled
        for (let i = months.length - 1; i >= 0; i -= s) list.unshift(months[i]);
        const got = attempt(list, "ym");
        if (got) return got;
      }
    }
    return fallback || [];
  }

  /* ------------------------------------------------------------------ *
   * RRD line chart
   *
   * PVE hands back rrddata as [{time, ...series}]. Buckets without a sample
   * are null; they are gaps, not zeroes: the line breaks there and the x
   * window stays the full RRD window (so the axis never shrinks to the span
   * that happens to have data).
   *
   * series: [{key, label, color}] - color is a CSS custom property name
   * ("--accent-bar") or a hex string; resolved on every draw so a theme
   * switch repaints in the new palette.
   * ------------------------------------------------------------------ */
  function LineChart(canvas) {
    this.canvas = canvas;
    this.points = [];
    this.series = [];
    this.tf = "hour";
    this.kind = "pct"; // "pct" (0..100) | "rate" (bytes/s)
    this.emptyLabel = "";
    this.noHistory = "";
  }

  /* The canvas element is recreated whenever the view switches (templates sit
     behind v-if), while the chart object is cached for the app's lifetime.
     Without re-binding, draw() keeps painting the detached element. */
  LineChart.prototype.attach = function (canvas) {
    if (canvas && canvas !== this.canvas) this.canvas = canvas;
    this.draw();
  };

  LineChart.prototype.setData = function (points, series, opts) {
    opts = opts || {};
    this.points = points || [];
    this.series = series || [];
    if (opts.tf) this.tf = opts.tf;
    this.kind = opts.kind === "rate" ? "rate" : "pct";
    this.emptyLabel = opts.emptyLabel || "";
    this.noHistory = opts.noHistory || chartWord("chart.noHistory", "无历史数据", "No history");
    this.draw();
  };

  function resolveColor(c) {
    if (typeof c === "string" && /^#[0-9a-f]{6}$/i.test(c)) return c;
    return cssVar(c, "#888888");
  }

  function isFiniteValue(v) {
    return v !== null && v !== undefined && v !== "" && isFinite(Number(v));
  }

  LineChart.prototype.draw = function () {
    if (!this.canvas || !this.canvas.isConnected) return;
    const c = fitCanvas(this.canvas);
    const ctx = c.ctx, W = c.w, H = c.h;
    if (!W || !H) return;

    const padL = 46, padR = 12, padT = 10, padB = 24;
    const gw = Math.max(1, W - padL - padR);
    const gh = Math.max(1, H - padT - padB);

    const border = cssVar("--border-soft", "#efefef");
    const faint = cssVar("--faint", "#a3a3a3");
    const mono = cssVar("--mono", "monospace");
    const sans = cssVar("--sans", "sans-serif");
    const dark = document.documentElement.getAttribute("data-theme") === "dark";

    const pts = this.points || [];
    const series = (this.series || []).map(function (s) {
      return { key: s.key, label: s.label, color: resolveColor(s.color) };
    });

    /* One chart, one set of axes. Draw the empty state on the bare canvas when
       there is not even a time range to build an axis from. */
    function emptyState() {
      ctx.fillStyle = faint;
      ctx.textAlign = "center";
      ctx.textBaseline = "middle";
      ctx.font = "12px " + sans;
      ctx.fillText(this.emptyLabel || "", padL + gw / 2, padT + gh / 2);
    }

    if (pts.length < 2) {
      emptyState.call(this);
      return;
    }

    const t0 = Number(pts[0].time);
    const t1 = Number(pts[pts.length - 1].time);
    const span = Math.max(1, t1 - t0);
    const xOf = function (t) { return padL + ((Number(t) - t0) / span) * gw; };

    let peak = 0, anyData = false, firstIdx = -1;
    pts.forEach(function (p, i) {
      for (let k = 0; k < series.length; k++) {
        const v = p[series[k].key];
        if (!isFiniteValue(v)) continue;
        const nv = Number(v);
        if (nv > peak) peak = nv;
        if (!anyData) firstIdx = i;
        anyData = true;
      }
    });

    const ax = axisFor(peak, this.kind);
    const top = ax.top;

    /* Leading all-null span: the RRD window reaches back further than the
       records do (PVE started collecting mid-year). Keep the slot visible and
       say what it is, instead of painting zeros there. */
    if (firstIdx > 0) {
      const xEnd = xOf(pts[firstIdx].time);
      const bw = Math.max(0, xEnd - padL);
      ctx.save();
      ctx.beginPath();
      ctx.rect(padL, padT, bw, gh);
      ctx.clip();
      ctx.fillStyle = dark ? "rgba(255,255,255,0.025)" : "rgba(0,0,0,0.022)";
      ctx.fillRect(padL, padT, bw, gh);
      ctx.strokeStyle = dark ? "rgba(255,255,255,0.04)" : "rgba(0,0,0,0.035)";
      ctx.lineWidth = 1;
      for (let x = padL - gh; x < xEnd + 2; x += 11) {
        ctx.beginPath();
        ctx.moveTo(x, padT + gh);
        ctx.lineTo(x + gh, padT);
        ctx.stroke();
      }
      ctx.restore();
      if (bw > 84) {
        ctx.save();
        ctx.font = "10.5px " + sans;
        ctx.fillStyle = faint;
        ctx.textAlign = "center";
        ctx.textBaseline = "middle";
        ctx.fillText(this.noHistory, padL + bw / 2, padT + gh / 2);
        ctx.restore();
      }
      ctx.save();
      ctx.strokeStyle = border;
      ctx.setLineDash([3, 3]);
      ctx.beginPath();
      ctx.moveTo(Math.round(xEnd) + 0.5, padT);
      ctx.lineTo(Math.round(xEnd) + 0.5, padT + gh);
      ctx.stroke();
      ctx.restore();
    }

    /* y grid + labels: round numbers only */
    ctx.font = "10px " + mono;
    ctx.textBaseline = "middle";
    for (let i = 0; i <= ax.n; i++) {
      const y = padT + (gh * i) / ax.n;
      ctx.strokeStyle = border;
      ctx.lineWidth = 1;
      ctx.beginPath();
      ctx.moveTo(padL, Math.round(y) + 0.5);
      ctx.lineTo(padL + gw, Math.round(y) + 0.5);
      ctx.stroke();
      ctx.fillStyle = faint;
      ctx.textAlign = "right";
      ctx.fillText(axisLabel(top * (1 - i / ax.n), ax), padL - 8, y);
    }

    /* x ticks: calendar boundaries, evenly spaced, reaching the end of the window */
    const ticks = xTicks(this.tf, t0, t1, gw, function (s) { return ctx.measureText(s).width; });
    ticks.forEach(function (k) {
      const px = padL + k.x;
      ctx.strokeStyle = border;
      ctx.lineWidth = 1;
      ctx.beginPath();
      ctx.moveTo(Math.round(px) + 0.5, padT);
      ctx.lineTo(Math.round(px) + 0.5, padT + gh);
      ctx.stroke();
      // centred on its gridline; nudged inward only if it would leave the canvas
      let lx = px;
      if (lx - k.w / 2 < 2) lx = k.w / 2 + 2;
      if (lx + k.w / 2 > W - 2) lx = W - 2 - k.w / 2;
      ctx.fillStyle = faint;
      ctx.textAlign = "center";
      ctx.fillText(k.label, lx, H - 9);
    });

    if (!anyData) {
      emptyState.call(this);
      return;
    }

    /* series lines: break the run at every null bucket */
    const yOf = function (v) { return padT + gh - Math.min(1, Math.max(0, v / top)) * gh; };
    series.forEach(function (s) {
      const runs = [];
      let cur = [];
      pts.forEach(function (p) {
        const v = p[s.key];
        if (!isFiniteValue(v)) {
          if (cur.length) { runs.push(cur); cur = []; }
          return;
        }
        cur.push({ x: xOf(p.time), y: yOf(Number(v)) });
      });
      if (cur.length) runs.push(cur);

      runs.forEach(function (run) {
        if (run.length < 2) return;
        ctx.save();
        ctx.beginPath();
        ctx.moveTo(run[0].x, run[0].y);
        for (let i = 1; i < run.length; i++) {
          const p0 = run[i - 1], p1 = run[i];
          const cx = (p0.x + p1.x) / 2;
          ctx.bezierCurveTo(cx, p0.y, cx, p1.y, p1.x, p1.y);
        }
        ctx.strokeStyle = s.color;
        ctx.lineWidth = 1.6;
        ctx.lineJoin = "round";
        ctx.lineCap = "round";
        ctx.stroke();

        ctx.lineTo(run[run.length - 1].x, padT + gh);
        ctx.lineTo(run[0].x, padT + gh);
        ctx.closePath();
        const grad = ctx.createLinearGradient(0, padT, 0, padT + gh);
        grad.addColorStop(0, hexA(s.color, 0.22));
        grad.addColorStop(1, hexA(s.color, 0.01));
        ctx.fillStyle = grad;
        ctx.fill();
        ctx.restore();
      });
    });
  };

  /* ------------------------------------------------------------------ *
   * Usage ring - one value, 0..1. The number sits in the middle.
   * ------------------------------------------------------------------ */
  function drawRing(canvas, value, label, tone) {
    if (!canvas || !canvas.isConnected) return;
    const c = fitCanvas(canvas);
    const ctx = c.ctx, W = c.w, H = c.h;
    const cx = W / 2, cy = H / 2;
    const rOut = Math.max(12, Math.min(W, H) / 2 - 3);
    const width = Math.max(6, rOut * 0.22);
    const rMid = rOut - width / 2;

    ctx.beginPath();
    ctx.arc(cx, cy, rMid, 0, Math.PI * 2);
    ctx.strokeStyle = cssVar("--muted", "#f5f5f5");
    ctx.lineWidth = width;
    ctx.stroke();

    const v = Math.max(0, Math.min(1, Number(value) || 0));
    if (v > 0) {
      const color = tone === "err" ? cssVar("--danger", "#e7000b")
        : tone === "warn" ? cssVar("--warn", "#f59e0b")
        : cssVar("--accent-bar", "#2563eb");
      ctx.beginPath();
      ctx.arc(cx, cy, rMid, -Math.PI / 2, -Math.PI / 2 + v * Math.PI * 2);
      ctx.strokeStyle = color;
      ctx.lineWidth = width;
      ctx.lineCap = "round";
      ctx.stroke();
    }

    ctx.fillStyle = cssVar("--text", "#0a0a0a");
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.font = "600 " + Math.max(13, Math.round(rOut / 2.6)) + "px " + cssVar("--sans", "sans-serif");
    ctx.fillText(Math.round(v * 100) + "%", cx, cy - (label ? 5 : 0));
    if (label) {
      ctx.fillStyle = cssVar("--faint", "#a3a3a3");
      ctx.font = "10px " + cssVar("--sans", "sans-serif");
      ctx.fillText(label, cx, cy + Math.max(9, Math.round(rOut / 4)));
    }
  }

  window.CHART = {
    LineChart: LineChart, drawRing: drawRing, cssVar: cssVar, hexA: hexA,
    axisFor: axisFor, axisLabel: axisLabel, tickText: tickText, xTicks: xTicks,
  };
})();

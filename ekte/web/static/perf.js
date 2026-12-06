/* ekte web UI — the performance panel (live during an audit, and in reports).
 *
 * Plain browser global, no modules; load after /lang.js. Exposes
 * window.EktePerf with:
 *   - Live(host)              live panel fed by the audit stream:
 *                               .reset({probeTotal, hasBaseline})
 *                               .add(records)   RequestRecord dicts (numbers only)
 *                               .render()       re-draw (e.g. after a language switch)
 *                               .stop()         the audit ended: the time axis
 *                                               stops at the last request
 *   - section(performance)    HTML for a report's `performance` block ("" if none)
 *   - wireSection(root, perf) hook up its metric tabs + tooltips inside `root`
 *   - chart(records, metric[, opts])
 *                             the timeline SVG (x = seconds since audit start,
 *                             up to where the last request ended: no rounded-up
 *                             axis end, see timeAxis);
 *                             records with a server-computed `trend` (running
 *                             median of the endpoint's last 5 successful
 *                             requests, ekte/perf/trend.py) also get a thin
 *                             line per endpoint behind the dots, inside its
 *                             p25–p75 band (`trend_band`); opts.scale "probe"
 *                             focuses the y-axis on the performance probe
 *
 * Y-range: "Full range" (0 to the slowest request) or "Probe focus", one fixed
 * range per audit taken from the first probe requests (see probeRange); the
 * requests above it sit as triangles on the top edge. The live panel focuses
 * on the probe automatically while it runs; a report starts on the full
 * range. Choosing one with the switch above the chart stops the automatic
 * change until "Back to automatic".
 *
 * Motion (chartmotion.js, if loaded): the live chart sweeps in when it is
 * first drawn or shows another metric (as a report's chart does when it is
 * opened or switches metric, and as every line chart of the UI does: the band
 * grows out of its line), then only new requests pop in. While the audit
 * runs, its time axis creeps on with the clock between requests (see creep()).
 * When an axis changes, the requests slide to their new place and the lines
 * and bands morph (EkteMotion.rescale). Nothing moves under reduced motion or
 * with the header's motion switch off: the axis then ends at the last request
 * and changes only when one lands.
 *
 * Colors follow the categorical order validated for the reports: target is
 * slot 1 (blue), baseline slot 2 (orange); a failed request at the relay is a
 * red cross, one on the network path or inside ekte (not the relay's, #94) a
 * grey diamond, and an attempt that never counts (repeated, or ekte's
 * param_retry) a smaller, thinner grey mark of its class's shape (#172), each
 * with its own legend entry, so identity is never carried by color alone.
 *
 * Theming: every colour in the injected CSS is a --zp-* custom property whose
 * default (declared with zero specificity, see CSS below) is a neutral built-in look.
 * A page restyles the panel by setting those properties on .zp-section,
 * .zp-live and .zp-tip (the tooltip lives on <body>), e.g. /static/perf.css.
 *
 * Accessibility: the metric tabs are an ARIA tablist (arrow keys, Home, End);
 * each chart has a summary as its accessible name, and a data table with what
 * the hover tooltips show (visually hidden with the built-in styles until focused).
 */
(function () {
  "use strict";

  var T = function (zh, en) {
    return window.EKTE_LANG ? window.EKTE_LANG.t(zh, en) : en;
  };
  // English-keyed lookup without a Chinese variant (CN keeps the English
  // statistics shorthand, e.g. the "min / mean / max" column heads).
  var tr = function (en) {
    return window.EKTE_LANG && window.EKTE_LANG.tr ? window.EKTE_LANG.tr(en) : en;
  };
  // Backend notes are fixed English sentences with translations in every
  // language, CN included; server() translates backend text in every language.
  var note = function (s) {
    return window.EKTE_LANG ? window.EKTE_LANG.server(s) : s;
  };
  function esc(s) {
    return String(s == null ? "" : s).replace(/[&<>"]/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c];
    });
  }
  // Fill "{name}" placeholders of an already translated template (fmt.js,
  // as on every page: numbers grouped in the UI locale, issue 229).
  function fill(s, vals) { return window.EkteFmt.fill(s, vals); }
  function loc() {
    return window.EKTE_LANG && window.EKTE_LANG.locale ? window.EKTE_LANG.locale() : undefined;
  }
  // Number formatting goes through one cached Intl.NumberFormat per locale and
  // digit count: Number#toLocaleString builds a new formatter on every call,
  // which dominated large live tables. The formatters come from
  // EKTE_LANG.intl (lang.js); loaded without it, this script keeps a small
  // cache of its own. The output is the same as v.toLocaleString(locale,
  // options) (that is how the spec defines it); when Intl is missing, or for
  // a non-number, that call is still what runs.
  var fmts = {};
  var digitOpts = {}; // one options object per digit count
  function numberFormat(locale, opts) {
    var Z = window.EKTE_LANG;
    if (Z && Z.intl) return Z.intl(Intl.NumberFormat, opts, locale);
    // undefined (the browser default) and "" (an error) must not share a key
    var key = (locale === undefined ? "" : "=" + locale) + "|" + (opts ? opts.maximumFractionDigits : "");
    return fmts[key] || (fmts[key] = new Intl.NumberFormat(locale, opts));
  }
  function format(v, digits) {
    var locale = loc();
    var opts = digits == null ? undefined
      : digitOpts[digits] || (digitOpts[digits] = { minimumFractionDigits: digits, maximumFractionDigits: digits });
    if (typeof v !== "number" || typeof Intl === "undefined" || !Intl.NumberFormat)
      return opts ? v.toLocaleString(locale, opts) : v.toLocaleString(locale);
    return numberFormat(locale, opts).format(v);
  }
  function fixed(v, digits) {
    return format(v, digits);
  }
  function num(v, unit) {
    if (v == null || isNaN(v)) return "—";
    if (unit === "ratio") return window.EkteFmt.unit(v, "ratio");
    var a = Math.abs(v);
    if (v === 0 || a >= 100) return format(Math.round(v));
    return fixed(v, a >= 10 ? 1 : 2);
  }
  function int(v) {
    return v == null ? "—" : format(Number(v));
  }
  function endpointName(r) {
    return r.endpoint === "baseline" ? T("基线", "baseline") : T("目标", "target");
  }
  function phaseName(p) {
    return p === "probe" ? T("性能探测", "probe") : p === "passive" ? T("常规检测", "audit")
      : p === "probe_batch" ? T("批量探测", "batch probe")
      : p === "probe_docs" ? T("文档数探测", "document-count probe") : String(p || "—");
  }
  // The calls of a non-chat surface (ekte/config.py SURFACE_OPS): embedding
  // and rerank calls return no tokens and never stream.
  function isSurfaceCall(r) { return r.op === "embed" || r.op === "rerank"; }
  // The calls the charts show: completion calls, or a non-chat audit's
  // embedding/rerank calls (a chat report has none of those).
  function isCall(r) { return r.op === "complete" || isSurfaceCall(r); }
  // a request that could have streamed but did not (non-chat calls never stream)
  function unstreamed(r) { return !r.stream && !isSurfaceCall(r); }
  // A non-chat audit's performance: latency only, no tokens out, no streaming.
  function isEmbed(perf) {
    var recs = (perf && perf.requests) || [];
    return recs.some(isSurfaceCall) && !recs.some(function (r) { return r.op === "complete"; });
  }

  var METRICS = [
    { id: "latency", zh: "延迟", en: "Latency", unit: "ms", get: function (r) { return r.duration_ms; } },
    { id: "ttft", zh: "首 token 时间", en: "TTFT", unit: "ms", get: function (r) { return r.ttft_ms; } },
    {
      id: "tps", zh: "解码速度", en: "Decode speed", unit: "tok/s",
      get: function (r) { return r.decode_tps_local != null ? r.decode_tps_local : r.decode_tps_reported; },
    },
    { id: "itl", zh: "块间延迟", en: "Inter-chunk latency", unit: "ms", get: function (r) { return r.itl_mean_ms; } },
  ];
  function metric(id) {
    for (var i = 0; i < METRICS.length; i++) if (METRICS[i].id === id) return METRICS[i];
    return METRICS[0];
  }

  // Stat rows of a report endpoint block: [key, zh, en, unit].
  var ROWS = [
    ["latency_ms", "延迟", "Latency", "ms"],
    ["ttft_ms", "首 token 时间", "Time to first token", "ms"],
    ["decode_tps_reported", "解码速度（usage）", "Decode speed (usage)", "tok/s"],
    ["decode_tps_local", "解码速度（本地计数）", "Decode speed (local count)", "tok/s"],
    ["e2e_tps_reported", "端到端速度（usage）", "End-to-end speed (usage)", "tok/s"],
    ["e2e_tps_local", "端到端速度（本地计数）", "End-to-end speed (local count)", "tok/s"],
    ["itl_ms", "块间延迟", "Inter-chunk latency", "ms"],
    ["itl_jitter_ms", "块间抖动", "Inter-chunk jitter", "ms"],
    ["server_ms", "服务端时间（发送→首个输出）", "Server time (sent → first output)", "ms"],
    ["relay_processing_ms", "中转站自报处理时间", "Relay-reported processing", "ms"],
    ["network_rtt_ms", "网络往返（GET /models）", "Network round trip (GET /models)", "ms"],
    ["connect_ms", "TCP 连接", "TCP connect", "ms"],
    ["tls_ms", "TLS 握手", "TLS handshake", "ms"],
  ];
  var COLS = ["count", "min", "mean", "p50", "p75", "p90", "p95", "p99", "max", "stdev"];
  var COMPARE = {
    latency_p50: ["延迟 p50", "Latency p50"],
    latency_p90: ["延迟 p90", "Latency p90"],
    ttft_p50: ["TTFT p50", "TTFT p50"],
    ttft_p90: ["TTFT p90", "TTFT p90"],
    decode_tps_reported_p50: ["解码速度 p50（usage）", "Decode speed p50 (usage)"],
    decode_tps_local_p50: ["解码速度 p50（本地）", "Decode speed p50 (local)"],
    e2e_tps_local_p50: ["端到端速度 p50（本地）", "End-to-end speed p50 (local)"],
    itl_p50: ["块间延迟 p50", "Inter-chunk latency p50"],
    server_p50: ["服务端时间 p50", "Server time p50"],
    network_rtt_p50: ["网络往返 p50", "Network round trip p50"],
    error_rate: ["错误率", "Error rate"],
  };

  // Same floors as ekte/utils/stats.py: a percentile needs this many samples.
  var FLOOR = { p50: 1, p75: 4, p90: 10, p95: 20, p99: 100 };
  function pct(sorted, p) {
    if (!sorted.length) return null;
    var rank = (p / 100) * (sorted.length - 1), lo = Math.floor(rank), hi = Math.ceil(rank);
    return lo === hi ? sorted[lo] : sorted[lo] * (1 - (rank - lo)) + sorted[hi] * (rank - lo);
  }
  function p50(values) {
    var s = values.filter(function (v) { return v != null; }).sort(function (a, b) { return a - b; });
    return pct(s, 50);
  }

  // A tight axis: the smallest 1/2/2.5/5 x 10^n tick step that covers `v` in at
  // most 6 intervals, and the maximum rounded up to the next multiple of it
  // (510 -> 0..600 by 100, not 0..1000). Same as nice_axis in ekte/report/performance.py.
  function niceAxis(v) {
    if (!(v > 0)) return { max: 1, step: 0.25, n: 4 };
    var base = Math.pow(10, Math.floor(Math.log10(v / 6)));
    var steps = [1, 2, 2.5, 5, 10]; // v / 6 < 10 * base, so the last one always fits
    for (var i = 0; ; i++) {
      var step = steps[i] * base, n = Math.ceil(v / step - 1e-9);
      if (n <= 6) return { max: n * step, step: step, n: n };
    }
  }

  // ---- x-axis: the audit's time ----------------------------------------- //
  // The plot ends where the last request ended (a running live chart: now),
  // not at a rounded-up maximum, so it grows by exactly the time each request
  // adds. niceAxis only picks the tick step; a tick whose label would not fit
  // before the right edge is left out. Same as time_axis / time_ticks in
  // ekte/report/performance.py.
  function timeAxis(end) {
    var max = end > 0 ? end : 1;
    return { max: max, step: niceAxis(max).step };
  }
  var TICK_HALF = 3.3; // half a tick label's width per character (11px tabular digits)
  function timeTicks(xa, x, right) {
    var out = [];
    for (var j = 0; ; j++) {
      var s = xa.step * j;
      if (s > xa.max + 1e-9) break;
      var label = num(s) + " s", px = x(s);
      if (j && px + label.length * TICK_HALF > right) break;
      out.push({ label: label, x: px, anchor: j ? "middle" : "start" });
    }
    return out;
  }
  function timeTicksHtml(ticks) {
    return ticks.map(function (t) {
      return '<text class="zp-tick" x="' + t.x.toFixed(1) + '" y="' + (H - MB + 16) + '" text-anchor="' + t.anchor + '">' +
        t.label + "</text>";
    }).join("");
  }

  // ---- y-range: the full range, or focused on the performance probe ------ //
  // Probe focus has one fixed range per audit, from the first CALIB probe
  // requests (both endpoints, successful and uncached, in recorded order):
  // p75 + 3 × (p75 − p25), at least 1.5 × p75, on a nice axis. CALIB is the
  // running median's window (ekte/perf/trend.py); until that many probe
  // requests are in, the range is provisional.
  var CALIB = 5;
  function probeRange(records, m) {
    var v = (records || []).filter(function (r) {
      return isCall(r) && r.phase === "probe" && r.ok && !r.cached && m.get(r) != null;
    }).slice(0, CALIB).map(m.get).sort(function (a, b) { return a - b; });
    if (!v.length) return null;
    var lo = pct(v, 25), hi = pct(v, 75);
    return { top: Math.max(hi + 3 * (hi - lo), 1.5 * hi), n: v.length };
  }
  // What the chart shows: the user's choice (null: automatic), else `auto`;
  // probe focus falls back to the full range while this metric has no probe
  // values (non-streamed calls have no TTFT, for one).
  function scaleState(records, metricId, user, auto) {
    var range = probeRange(records, metric(metricId));
    var eff = user || auto;
    if (eff === "probe" && !range) eff = "full";
    return { eff: eff, user: user, range: range };
  }
  function hasProbe(records) {
    return (records || []).some(function (r) { return isCall(r) && r.phase === "probe"; });
  }

  // ---- timeline chart ------------------------------------------------- //
  var W = 720, H = 230, ML = 52, MR = 12, MT = 10, MB = 30;
  var MT_FOCUS = 26; // probe focus: room above the plot for the off-range triangles
  // opts.open keeps the data-table toggle expanded across re-renders;
  // opts.scale "probe" focuses the y-axis on the probe.
  function chart(records, metricId, opts) {
    var c = chartSvg(records, metricId, opts && opts.scale);
    return c.empty ? c.html : c.html + dataTable(c.calls, c.m, opts && opts.open, false, opts && opts.pid ? opts.pid + "-data" : null);
  }
  // The SVG alone (or the "no samples" note): {html, empty, calls, m, over,
  // top, xMax, yMax, last} (top: a focused range's maximum; over: how many
  // requests sit above it, as triangles on the top edge; xMax / yMax: the
  // axes' ends; last: where the last request ended, in seconds).
  // Its data table is dataTable(calls, m, open); the live panel keeps that
  // one in place. `now` (seconds since the audit started) extends the x-axis
  // of a running audit past its last request.
  function chartSvg(records, metricId, scale, now) {
    var m = metric(metricId);
    var calls = (records || []).filter(isCall);
    var pts = calls.filter(function (r) { return r.ok && m.get(r) != null; });
    var failed = calls.filter(function (r) { return !r.ok; });
    if (!pts.length && !failed.length)
      return { html: '<div class="zp-empty">' + esc(T("暂无数据", "No samples yet")) + "</div>", empty: true, calls: calls, m: m, over: 0 };
    var end = 1;
    calls.forEach(function (r) { end = Math.max(end, (r.start_ms + (r.duration_ms || 0)) / 1000); });
    var last = end; // where the last request ended
    if (now > end) end = now;
    var xa = timeAxis(end), xMax = xa.max;
    var range = scale === "probe" ? probeRange(records, m) : null, mt = range ? MT_FOCUS : MT;
    var ya = niceAxis(range ? range.top : Math.max.apply(null, pts.map(m.get).concat([1])) * 1.05), yMax = ya.max;
    var pw = W - ML - MR, ph = H - mt - MB;
    var x = function (s) { return ML + (s / xMax) * pw; };
    var y = function (v) { return mt + ph - (v / yMax) * ph; };
    var above = function (r) { return range && m.get(r) > yMax; };
    var over = pts.filter(above).length;
    var o = ['<svg class="zp-chart" viewBox="0 0 ' + W + " " + H + '" role="img" aria-label="' +
      esc(summary(m, pts, failed, range && { max: yMax, over: over })) + '">'];
    for (var i = 0; i <= ya.n; i++) {
      var v = ya.step * i, yy = y(v).toFixed(1);
      o.push('<line class="zp-grid" x1="' + ML + '" x2="' + (W - MR) + '" y1="' + yy + '" y2="' + yy + '"/>');
      o.push('<text class="zp-tick" x="' + (ML - 6) + '" y="' + (+yy + 4) + '" text-anchor="end">' + num(v) + "</text>");
    }
    o.push('<g class="zp-xt">' + timeTicksHtml(timeTicks(xa, x, W - 2)) + "</g>");
    // band and line are cut at the top edge of a focused range
    o.push(bandPaths(pts, m, x, y, mt));
    o.push(trendPaths(pts, m, x, y, mt));
    var top = (mt - 4) / 2 + 2; // the triangles' centre line, above the plot
    pts.forEach(function (r) {
      var side = r.endpoint === "baseline" ? "b" : "t", cx = x(r.start_ms / 1000).toFixed(1);
      if (above(r)) {
        o.push('<path class="zp-off ' + side + '" d="M' + cx + "," + (top - 5) + "l5,9h-10z" +
          '" data-tip="' + esc(tip(r, m)) + '"/>');
        return;
      }
      // probe requests are small and translucent, so dense runs read as a
      // cloud around the median; audit requests keep their ring
      var probe = r.phase === "probe";
      var cls = "zp-pt " + side + (r.phase === "passive" ? " passive" : unstreamed(r) ? " hollow" : "") +
        (probe ? " probe" : "") + (r.cached ? " cached" : "");
      o.push('<circle class="' + cls + '" cx="' + cx + '" cy="' +
        y(m.get(r)).toFixed(1) + '" r="' + (probe ? 3 : 4) + '" data-tip="' + esc(tip(r, m)) + '"/>');
    });
    var by = mt + ph;
    failed.forEach(function (r) {
      var k = failKind(r);
      o.push('<path class="zp-fail ' + k.shape + (k.counted ? "" : " uncounted") + '" d="' +
        failPath(x(r.start_ms / 1000), by, k) + '" data-tip="' + esc(tip(r, null)) + '"/>');
    });
    o.push("</svg>");
    return { html: o.join(""), empty: false, calls: calls, m: m, over: over, top: range ? yMax : null, xMax: xMax, yMax: yMax, last: last };
  }
  // How a failed request is marked (#172), as ekte/report/performance.py's
  // fail_kind: its shape ("relay", the relay's own failure: a cross; "imp", on
  // the network path or inside ekte: a diamond) and whether it counts (a
  // repeated attempt and ekte's param_retry never do, ekte.errorclass.outcome).
  // Records saved before the classification get error_class from the server.
  function failKind(r) {
    var imp = r.error_class === "network" || r.error_class === "local";
    return { shape: imp ? "imp" : "relay", counted: !r.retried && r.phase !== "param_retry" };
  }
  // The failed calls by mark: counted relay and impaired ones, uncounted attempts.
  function failCounts(calls) {
    var c = { relay: 0, imp: 0, uncounted: 0, uncountedShapes: {} };
    calls.forEach(function (r) {
      if (r.ok) return;
      var k = failKind(r);
      if (k.counted) c[k.shape]++;
      else { c.uncounted++; c.uncountedShapes[k.shape] = 1; }
    });
    return c;
  }
  // The mark centred on (cx, cy), starting its half-size left of it (4 px, 3
  // for an uncounted attempt; creepModel moves it by that start).
  function failHalf(k) { return k.counted ? 4 : 3; }
  function failPath(cx, cy, k) {
    var h = failHalf(k), d = 2 * h;
    return k.shape === "imp"
      ? "M" + (cx - h).toFixed(1) + "," + cy + "l" + h + ",-" + h + "l" + h + "," + h + "l-" + h + "," + h + "z"
      : "M" + (cx - h).toFixed(1) + "," + (cy - h) + "l" + d + "," + d + "m0,-" + d + "l-" + d + "," + d;
  }
  // The running-median line per endpoint, behind the dots: through each
  // successful request's `trend` value for this metric, in time order.
  function trendOf(r, m) {
    var v = r.trend && r.trend[m.id];
    return typeof v === "number" && isFinite(v) ? v : null;
  }
  // [p25, p75] of the same window (`trend_band`), or null
  function bandOf(r, m) {
    var b = r.trend_band && r.trend_band[m.id];
    return b && typeof b[0] === "number" && typeof b[1] === "number" && isFinite(b[0]) && isFinite(b[1]) ? b : null;
  }
  function series(pts, base, has) {
    return pts.filter(function (r) { return (r.endpoint === "baseline") === base && has(r); })
      .sort(function (a, b) { return a.start_ms - b.start_ms; });
  }
  // Cut at the plot's top edge (y = top; svg y grows downwards): a line
  // where it leaves and re-enters, a polygon along the edge (one
  // Sutherland–Hodgman pass). Points are [x, y]; returns path data or "".
  function cross(a, b, top) {
    return [a[0] + ((top - a[1]) * (b[0] - a[0])) / (b[1] - a[1]), top];
  }
  function pt(p) { return p[0].toFixed(1) + "," + p[1].toFixed(1); }
  function lineD(ps, top) {
    var d = "", on = false;
    ps.forEach(function (p, i) {
      var q = ps[i - 1], inside = p[1] >= top;
      if (i && (q[1] >= top) !== inside) {
        var c = cross(q, p, top);
        d += (inside ? "M" : "L") + pt(c);
        on = inside;
      }
      if (inside) { d += (on ? "L" : "M") + pt(p); on = true; } else on = false;
    });
    return /L/.test(d) ? d : "";
  }
  function polyD(ps, top) {
    var out = [];
    ps.forEach(function (p, i) {
      var q = ps[(i || ps.length) - 1];
      if ((q[1] >= top) !== (p[1] >= top)) out.push(cross(q, p, top));
      if (p[1] >= top) out.push(p);
    });
    return out.length > 2 ? "M" + out.map(pt).join("L") + "Z" : "";
  }
  function trendPaths(pts, m, x, y, top) {
    var out = [];
    [false, true].forEach(function (base) {
      var ps = series(pts, base, function (r) { return trendOf(r, m) != null; })
        .map(function (r) { return [x(r.start_ms / 1000), y(trendOf(r, m))]; });
      var d = ps.length > 1 ? lineD(ps, top) : "";
      if (d) out.push('<path class="' + (base ? "b" : "t") + '" d="' + d + '"/>');
    });
    return out.length ? '<g class="zp-trend">' + out.join("") + "</g>" : "";
  }
  // The p25–p75 band around each line: along the p75 values, back along the p25.
  function bandPaths(pts, m, x, y, top) {
    var out = [];
    [false, true].forEach(function (base) {
      var s = series(pts, base, function (r) { return bandOf(r, m) != null; });
      if (s.length < 2) return;
      var at = function (r, k) { return [x(r.start_ms / 1000), y(bandOf(r, m)[k])]; };
      var d = polyD(s.map(function (r) { return at(r, 1); }).concat(s.slice().reverse().map(function (r) { return at(r, 0); })), top);
      if (d) out.push('<path class="' + (base ? "b" : "t") + '" d="' + d + '"/>');
    });
    return out.length ? '<g class="zp-band">' + out.join("") + "</g>" : "";
  }
  function trendText() {
    return T("线：每个端点最近 5 次成功请求的滚动中位数", "line: running median of each endpoint's last 5 successful requests");
  }
  // The chart's accessible name: what it plots, how many requests, the median
  // per endpoint, the failures, the line and a focused y-range.
  function summary(m, pts, failed, focus) {
    var parts = [fill(T("{metric}（{unit}）随时间变化：{n} 个请求", "{metric} ({unit}) over time: {n} requests"),
      { metric: T(m.zh, m.en), unit: m.unit, n: int(pts.length + failed.length) })];
    var med = [
      [false, T("目标中位数 {value}", "target median {value}")],
      [true, T("基线中位数 {value}", "baseline median {value}")],
    ];
    med.forEach(function (e) {
      var vs = pts.filter(function (r) { return (r.endpoint === "baseline") === e[0] && !r.cached; }).map(m.get);
      if (vs.length) parts.push(fill(e[1], { value: num(p50(vs)) + " " + m.unit }));
    });
    var fc = failCounts(failed);
    if (fc.relay) parts.push(fill(T("{n} 个在中转站失败", "{n} failed at the relay"), { n: int(fc.relay) }));
    if (fc.imp) parts.push(fill(T("{n} 个在网络路径或 ekte 内部失败（非中转站所致）",
      "{n} failed on the network path or in ekte (not the relay's)"), { n: int(fc.imp) }));
    if (fc.uncounted) parts.push(fill(T("{n} 次重复尝试（不计入）", "{n} repeated attempts (not counted)"), { n: int(fc.uncounted) }));
    if (pts.some(function (r) { return trendOf(r, m) != null; })) parts.push(trendText());
    if (pts.some(function (r) { return bandOf(r, m) != null; }))
      parts.push(T("带：同样 5 次请求的 p25–p75", "band: p25–p75 of the same 5 requests"));
    if (focus)
      parts.push(fill(T("y 轴聚焦性能探测：0 至 {max}，{n} 个请求高于此范围（顶部三角形）",
        "y-axis focused on the probe: 0 to {max}, {n} requests above it (triangles at the top)"),
        { max: num(focus.max) + " " + m.unit, n: int(focus.over) }));
    return parts.join(T("；", "; "));
  }
  // What the hover tooltips show, as a table behind a toggle.
  // With `lazy`, a closed toggle comes without its table (the live panel fills
  // it in when it opens).
  // The toggle is ekte.css's Disclosure (issue 227): a button and a region,
  // no native <details>. dataOpen / bindData stand in for details.open and
  // its "toggle" event (fired on the .zp-data wrapper after each flip).
  // id: the region's id, from the panel's pid (so a render is deterministic).
  // The region is the table's scroll box (the shared Table's base layer,
  // issue 320: role="region", focusable, named by the table's caption).
  // sortable: the report's table sorts by its columns when the shared Table
  // (datatable.js) is loaded; the live panel's never does (it grows while
  // the audit runs).
  function dataTable(calls, m, open, lazy, id, sortable) {
    var rows = dataRows(calls, m);
    if (!rows.length) return "";
    id = id || "zp-data";
    return '<div class="zp-data"><button type="button" class="disclosure lead" aria-expanded="' + !!open + '" aria-controls="' + id + '">' +
      '<span class="t">' + esc(dataSummary()) + '</span><span class="cv" aria-hidden="true">' + (window.ekteIcon ? window.ekteIcon("chevronDown") : "") +
      '</span></button><div class="tscroll zp-data-scroll" id="' + id + '" tabindex="0" role="region" aria-labelledby="' + id + '-cap"' +
      (open ? "" : " hidden") + ">" + (open || !lazy ? dataTableHtml(rows, m, id + "-cap", sortable) : "") + "</div></div>";
  }
  // A table of the panel in the shared Table's scroll box (issue 320): a
  // focusable region named by the table's caption (read by screen readers;
  // the heading above it shows the same).
  var tseq = 0;
  function tbox(caption, head, body, cls) {
    var cap = "zp-tc-" + ++tseq;
    return '<div class="tscroll" tabindex="0" role="region" aria-labelledby="' + cap + '"><table class="tbl zp-table' +
      (cls ? " " + cls : "") + '"><caption class="sr-only" id="' + cap + '">' + esc(caption) + "</caption>" + head + "<tbody>" + body + "</tbody></table></div>";
  }
  function unitHTML(u) { return ' <span class="zp-unit">' + esc(u) + "</span>"; }
  function dataOpen(det) {
    var b = det && det.querySelector(":scope > .disclosure");
    return !!b && b.getAttribute("aria-expanded") === "true";
  }
  function bindData(det) {
    if (!det || det.getAttribute("data-bound")) return;
    det.setAttribute("data-bound", "1");
    var b = det.querySelector(":scope > .disclosure");
    b.addEventListener("click", function () {
      var open = !dataOpen(det);
      b.setAttribute("aria-expanded", String(open));
      det.querySelector(":scope > .zp-data-scroll").hidden = !open;
      det.dispatchEvent(new Event("toggle"));
    });
  }
  function dataSummary() {
    return T("查看数据表", "Show data table");
  }
  function dataRows(calls, m) {
    return calls.filter(function (r) { return !r.ok || m.get(r) != null; });
  }
  function dataCaption(m) {
    return fill(T("请求明细：{metric}", "Requests: {metric}"), { metric: T(m.zh, m.en) });
  }
  function dataHead(m) {
    return '<thead><tr><th class="n">#</th><th>' +
      esc(T("端点", "Endpoint")) + "</th><th>" + esc(T("阶段", "Phase")) + '</th><th class="n">' +
      esc(T("开始", "Start")) + unitHTML("s") + '</th><th class="n">' + esc(T(m.zh, m.en)) +
      unitHTML(m.unit) + '</th><th class="n">' + esc(T("滚动中位数", "Running median")) +
      unitHTML(m.unit) + '</th><th class="n">p25–p75' + unitHTML(m.unit) +
      "</th><th>" + esc(T("状态", "Status")) + "</th></tr></thead>";
  }
  // A failed request's status: "failed (502)" at the relay; a failure on the
  // network path or in ekte itself names that, as it does not count against
  // the relay; an attempt that was repeated reads "repeated (…)". Records
  // saved before the classification get theirs from the server
  // (ekte.errorclass.record_class).
  function failText(r) {
    var what = String(r.status_code || r.error_type || "?");
    // The HTTPS proxy's answer to CONNECT, when it refused the tunnel
    // (ekte.errorclass.proxy_reason): 502/503/504 = it could not reach the
    // relay host, 4xx = the proxy itself refused.
    var ps = r.error_class === "network" ? r.proxy_status : null;
    if (typeof ps === "number") {
      what += " " + ps + " · " + (ps === 502 || ps === 503 || ps === 504
        ? T("代理无法连接中转站主机", "relay host unreachable via the proxy")
        : ps >= 400 && ps <= 499 ? T("代理拒绝建立隧道", "the proxy refused the tunnel")
        : T("代理错误", "proxy error"));
    }
    if (r.error_class === "network") what += " · " + T("网络", "network");
    else if (r.error_class === "local") what += " · ekte";
    return (r.retried ? T("已重试", "repeated") : T("失败", "failed")) + " (" + what + ")";
  }
  function statusText(r) {
    return !r.ok ? failText(r) : r.cached ? T("缓存命中（不计入统计）", "cached (excluded)") : "OK";
  }
  function phaseText(r) { return phaseName(r.phase) + (unstreamed(r) ? " · " + T("非流式", "non-streaming") : ""); }
  function dataRow(r, m) {
    return "<tr>" + DATA_COLS.map(function (c) { return c.cell(r, m); }).join("") + "</tr>";
  }
  // the data table's columns: the cell, and what it sorts by in a report
  var DATA_COLS = [
    { key: "seq", num: true, first: "asc", value: function (r) { return r.seq; },
      cell: function (r) { return '<td class="n">' + esc(r.seq) + "</td>"; } },
    { key: "endpoint", first: "asc", value: endpointName, cell: function (r) { return "<td>" + esc(endpointName(r)) + "</td>"; } },
    { key: "phase", first: "asc", value: phaseText, cell: function (r) { return "<td>" + esc(phaseText(r)) + "</td>"; } },
    { key: "start", num: true, first: "asc", value: function (r) { return r.start_ms || 0; },
      cell: function (r) { return '<td class="n">' + num((r.start_ms || 0) / 1000) + "</td>"; } },
    { key: "value", num: true, value: function (r, m) { return r.ok ? m.get(r) : m.id === "latency" ? r.duration_ms : null; },
      cell: function (r, m) { return '<td class="n">' + cellValue(r, m) + "</td>"; } },
    { key: "median", num: true, value: function (r, m) { return trendOf(r, m); },
      cell: function (r, m) { return '<td class="n">' + (trendOf(r, m) != null ? num(trendOf(r, m)) : "—") + "</td>"; } },
    { key: "band", num: true, value: function (r, m) { var b = bandOf(r, m); return b ? b[0] : null; },
      cell: function (r, m) { return '<td class="n">' + (bandOf(r, m) ? num(bandOf(r, m)[0]) + "–" + num(bandOf(r, m)[1]) : "—") + "</td>"; } },
    { key: "status", first: "asc", value: statusText, cell: function (r) { return "<td>" + esc(statusText(r)) + "</td>"; } },
  ];
  // the labels of DATA_COLS, as dataHead draws them
  function dataLabels(m) {
    return [["#", ""], [T("端点", "Endpoint"), null], [T("阶段", "Phase"), null], [T("开始", "Start"), "s"],
      [T(m.zh, m.en), m.unit], [T("滚动中位数", "Running median"), m.unit], ["p25–p75", m.unit], [T("状态", "Status"), null]];
  }
  // How a report's data table keeps its sort: a page with the view in its
  // URL sets EktePerf.tableState (History: through EkteFilters, "perf.sort");
  // else the page's own URL key, through the shared Table.
  var tableState = null;
  function sortState() {
    if (!tableState && window.EkteTable) tableState = window.EkteTable.urlState({});
    return tableState;
  }
  // A failed request has no TTFT, speed or ITL, but its latency is the time
  // it took to fail (duration_ms), shown on the latency tab.
  function cellValue(r, m) {
    if (r.ok) return num(m.get(r));
    return m.id === "latency" && r.duration_ms != null ? num(r.duration_ms) : "—";
  }
  function dataTableHtml(rows, m, cap, sortable) {
    cap = cap || "zp-data-cap";
    if (sortable && window.EkteTable) {
      var labels = dataLabels(m);
      return window.EkteTable.html({
        id: cap.replace(/-cap$/, "") + "-t", cap: cap, caption: dataCaption(m), captionHidden: true, bare: true,
        cls: "zp-table", rows: rows, state: sortState(), sortKey: "perf.sort",
        status: function (text) { var st = document.getElementById(cap.replace(/-cap$/, "") + "-st"); if (st) st.textContent = text; },
        cols: DATA_COLS.map(function (c, i) {
          return { key: c.key, num: c.num, first: c.first, label: labels[i][0],
            labelHTML: esc(labels[i][0]) + (labels[i][1] ? unitHTML(labels[i][1]) : ""),
            value: function (r) { return c.value(r, m); }, cell: function (r) { return c.cell(r, m); } };
        }),
      }) + '<p class="sr-only" id="' + cap.replace(/-cap$/, "") + '-st" role="status"></p>';
    }
    return '<table class="tbl zp-table"><caption class="sr-only" id="' + cap + '">' + esc(dataCaption(m)) + "</caption>" + dataHead(m) + "<tbody>" +
      rows.map(function (r) { return dataRow(r, m); }).join("") + "</tbody></table>";
  }
  function tip(r, m) {
    var head = "#" + r.seq + " · " + endpointName(r) + " · " + (r.detector || "—") + " · " + phaseName(r.phase) +
      (unstreamed(r) ? " · " + T("非流式", "non-streaming") : "");
    if (!m) return head + "\n" + failText(r) +
      (r.duration_ms != null ? "\n" + T("延迟", "Latency") + ": " + num(r.duration_ms) + " ms" : "");
    var lines = [head, T(m.zh, m.en) + ": " + num(m.get(r)) + " " + m.unit];
    if (m.id !== "latency" && r.duration_ms != null) lines.push(T("延迟", "Latency") + ": " + num(r.duration_ms) + " ms");
    if (m.id !== "ttft" && r.ttft_ms != null) lines.push("TTFT: " + num(r.ttft_ms) + " ms");
    if (r.cached) lines.push(T("缓存命中（不计入统计）", "cached (excluded)"));
    return lines.join("\n");
  }

  // `over`: how many requests the chart drew as triangles above its range
  function legend(records, hasBaseline, over) {
    var calls = (records || []).filter(isCall);
    var probe = calls.some(function (r) { return r.phase !== "passive"; });
    var items = ['<span><i class="zp-key t"></i>' + esc(T("目标", "target")) + "</span>"];
    if (hasBaseline) items.push('<span><i class="zp-key b"></i>' + esc(T("基线", "baseline")) + "</span>");
    if (probe && calls.some(function (r) { return r.phase === "passive"; }))
      items.push('<span><i class="zp-key t passive"></i>' + esc(T("常规检测请求（圆环）", "audit request (ringed)")) + "</span>");
    if (calls.some(function (r) { return r.phase === "probe"; }))
      items.push('<span><i class="zp-key t probe"></i>' + esc(T("性能探测请求（小、浅色）", "probe request (small, lighter)")) + "</span>");
    if (calls.some(function (r) { return r.phase !== "passive" && unstreamed(r); }))
      items.push('<span><i class="zp-key t hollow"></i>' + esc(T("非流式请求（空心）", "non-streaming request (hollow)")) + "</span>");
    var fc = failCounts(calls);
    if (fc.relay)
      items.push('<span><i class="zp-key x" aria-hidden="true">×</i>' + esc(T("中转站失败", "relay failure")) + "</span>");
    if (fc.imp)
      items.push('<span><i class="zp-key x imp" aria-hidden="true">◇</i>' +
        esc(T("网络 / ekte 失败（非中转站所致）", "network / ekte failure (not the relay's)")) + "</span>");
    if (fc.uncounted)
      items.push("<span>" + ["relay", "imp"].filter(function (s) { return fc.uncountedShapes[s]; }).map(function (s) {
        return '<i class="zp-key x ' + s + ' uncounted" aria-hidden="true">' + (s === "imp" ? "◇" : "×") + "</i>";
      }).join("") + esc(T("重复尝试（不计入）", "repeated attempt (not counted)")) + "</span>");
    if (calls.some(function (r) { return r.trend_band; }))
      items.push('<span><i class="zp-key band" aria-hidden="true"></i>' +
        esc(T("滚动中位数（最近 5 次）及 p25–p75", "running median (last 5) with p25–p75")) + "</span>");
    else if (calls.some(function (r) { return r.trend; }))
      items.push('<span><i class="zp-key line" aria-hidden="true"></i>' + esc(T("滚动中位数（最近 5 次）", "running median (last 5)")) + "</span>");
    if (over)
      items.push('<span><i class="zp-key tri" aria-hidden="true"></i>' +
        esc(T("高于范围（数值见提示）", "above the range (value in the tooltip)")) + "</span>");
    // requests that failed before the relay could answer (#172): the note
    // sits in the legend's element, which the live panel replaces as a whole
    var note = fc.imp ? '<p class="zp-imp-note">' + esc(fill(T(
      "{n} 个请求在网络路径或 ekte 内部失败，而非在中转站；它们不计入中转站的错误。",
      "{n} requests failed on the network path or inside ekte, not at the relay; they do not count against it."),
      { n: int(fc.imp) })) + "</p>" : "";
    return '<div class="zp-legend">' + note + items.join("") + "</div>";
  }

  // Metric tabs and the plot they control; `pid` keeps the ids unique per panel.
  var seq = 0;
  function tabs(active, pid, embed) {
    return '<div class="zp-tabs" role="tablist" aria-label="' + esc(T("性能指标", "Performance metric")) + '">' +
      METRICS.filter(function (m) { return !embed || m.id === "latency"; }).map(function (m) {
        var on = m.id === active;
        return '<button type="button" role="tab" id="' + pid + "-tab-" + m.id + '" aria-controls="' + pid +
          '-panel" data-metric="' + m.id + '" aria-selected="' + on + '" tabindex="' + (on ? 0 : -1) + '"' +
          (on ? ' class="on"' : "") + ">" + esc(T(m.zh, m.en)) + "</button>";
      }).join("") + "</div>";
  }
  function plot(records, active, pid, open, scale) {
    return plotHtml(chartSvg(records, active, scale), active, pid, open);
  }
  function plotHtml(c, active, pid, open) {
    return '<div class="zp-plot" role="tabpanel" id="' + pid + '-panel" aria-labelledby="' + pid + "-tab-" + active +
      '">' + (c.empty ? c.html : c.html + dataTable(c.calls, c.m, open, false, pid + "-data", true)) + "</div>";
  }
  // The y-range switch above the chart (s from scaleState): "Full range" and
  // "Probe focus" as toggle buttons, whether the range was chosen
  // automatically or by the user, and a way back to automatic.
  function scaleName(eff) {
    return eff === "probe" ? T("聚焦性能探测", "Probe focus") : T("完整范围", "Full range");
  }
  // c: the chart drawn (chartSvg), for how many requests are above a focused range
  function scaleBar(s, c) {
    var btn = function (id) {
      return '<button type="button" data-scale="' + id + '" aria-pressed="' + (s.eff === id) + '"' +
        (id === "probe" && !s.range ? " disabled" : "") + ">" + esc(scaleName(id)) + "</button>";
    };
    var state = s.user ? T("由你选择", "set by you") : T("自动", "automatic");
    if (s.eff === "probe")
      state += " · " + fill(s.range.n < CALIB
        ? T("前 {n} 个探测请求前为暂定范围（{k}/{n}）", "provisional until {n} probe requests ({k}/{n})")
        : T("范围取自前 {n} 个探测请求", "range from the first {n} probe requests"), { n: int(CALIB), k: int(s.range.n) });
    if (c && c.over)
      state += " · " + fill(T("▲ {n} 个高于 {value}", "▲ {n} above {value}"), { n: int(c.over), value: num(c.top) + " " + c.m.unit });
    return '<div class="zp-scale"><div class="zp-seg" role="group" aria-label="' + esc(T("y 轴范围", "Y-axis range")) + '">' +
      btn("full") + btn("probe") + '</div><span class="zp-scale-s">' + esc(state) + "</span>" +
      (s.user ? '<button type="button" class="zp-auto" data-scale="auto">' + esc(T("恢复自动", "Back to automatic")) + "</button>" : "") +
      "</div>";
  }
  function scaleSaid(eff) {
    return fill(T("y 轴已自动切换为：{range}", "Y-axis switched to {range} automatically"), { range: scaleName(eff) });
  }

  // ---- tooltip + tabs wiring ------------------------------------------ //
  var tipEl = null;
  function showTip(evt, text) {
    if (!tipEl) {
      tipEl = document.createElement("div");
      tipEl.className = "zp-tip";
      tipEl.setAttribute("aria-hidden", "true"); // the data table carries the same text
      document.body.appendChild(tipEl);
    }
    tipEl.textContent = text;
    tipEl.style.display = "block";
    var pad = 14, w = tipEl.offsetWidth, h = tipEl.offsetHeight;
    var left = evt.clientX + pad, top = evt.clientY + pad;
    if (left + w > window.innerWidth - 8) left = evt.clientX - w - pad;
    if (top + h > window.innerHeight - 8) top = evt.clientY - h - pad;
    tipEl.style.left = Math.max(8, left) + "px";
    tipEl.style.top = Math.max(8, top) + "px";
  }
  function hideTip() {
    if (tipEl) tipEl.style.display = "none";
  }
  var STEP = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 };
  // onMetric(id) re-renders with another metric; onToggle(open) remembers the
  // data-table toggle's state for the next render.
  function wire(root, onMetric, onToggle) {
    if (!root) return;
    wireTabs(root, onMetric);
    var det = root.querySelector(".zp-data");
    bindData(det);
    if (det && onToggle) det.addEventListener("toggle", function () { onToggle(dataOpen(det)); });
    root.querySelectorAll("[data-tip]").forEach(function (el) {
      el.addEventListener("mouseover", function (e) { showTip(e, el.getAttribute("data-tip")); });
      el.addEventListener("mouseleave", hideTip);
    });
  }
  // The tab buttons' handlers are properties, so wiring a tab twice is harmless.
  function wireTabs(root, onMetric) {
    root.querySelectorAll(".zp-tabs button").forEach(function (b) {
      b.onclick = function (e) {
        e.stopPropagation();
        onMetric(b.dataset.metric);
      };
      b.onkeydown = function (e) {
        var n = METRICS.length, i = METRICS.indexOf(metric(b.dataset.metric)), next;
        if (STEP[e.key]) next = (i + STEP[e.key] + n) % n;
        else if (e.key === "Home") next = 0;
        else if (e.key === "End") next = n - 1;
        else return;
        e.preventDefault();
        e.stopPropagation();
        var id = METRICS[next].id;
        onMetric(id);
        var t = root.querySelector('.zp-tabs [data-metric="' + id + '"]');
        if (t) t.focus();
      };
    });
  }

  // ---- report section --------------------------------------------------- //
  function statTable(ep, title) {
    var rows = ROWS.filter(function (r) { return ep[r[0]] && ep[r[0]].count; });
    if (!rows.length) return '<p class="zp-muted">' + esc(T("没有可统计的成功请求。", "No successful requests to summarize.")) + "</p>";
    var caption = title ? fill(T("{who}：统计", "{who}: statistics"), { who: title }) : T("统计", "Statistics");
    return tbox(caption, '<thead><tr><th>' + esc(T("指标", "Metric")) + "</th>" +
      COLS.map(function (c) { return '<th class="n">' + esc(FLOOR[c] ? c : tr(c)) + "</th>"; }).join("") + "</tr></thead>",
      rows.map(function (r) {
        var s = ep[r[0]];
        return "<tr><td>" + esc(T(r[1], r[2])) + unitHTML(r[3]) + "</td>" +
          COLS.map(function (c) { return '<td class="n">' + (c === "count" ? int(s.count) : num(s[c])) + "</td>"; }).join("") +
          "</tr>";
      }).join(""));
  }
  function p50of(stats) {
    return stats && stats.p50 != null ? stats.p50 : null;
  }
  // The KPI tiles (window.EkteKpi, /static/kpi.js: the UI's one tile look,
  // issue 208) of some { id, label, text, unit } tiles.
  function kpiHTML(list, label) {
    var K = window.EkteKpi;
    return K ? '<div class="zp-kpis">' + K.html(list, { label: label }) + "</div>" : "";
  }
  function tile(id, label, text, unit) { return { id: id, label: label, text: text, unit: unit || "" }; }
  function tiles(ep, embed) {
    var streamed = ep.ttft_ms && ep.ttft_ms.count;
    var tps = p50of(ep.decode_tps_local);
    if (tps == null) tps = p50of(ep.decode_tps_reported);
    var t = [tile("latency_p50", T("延迟 p50", "Latency p50"), num(p50of(ep.latency_ms)), "ms")];
    if (embed) {
      // no tokens come back: latency and errors only
    } else if (streamed) {
      t.push(tile("ttft_p50", "TTFT p50", num(p50of(ep.ttft_ms)), "ms"));
      t.push(tile("decode_tps", T("解码速度 p50", "Decode speed p50"), num(tps), "tok/s"));
    } else {
      // Non-streamed calls have no first token: end-to-end speed instead.
      t.push(tile("e2e_tps", T("端到端速度 p50", "End-to-end speed p50"), num(p50of(ep.e2e_tps_local)), "tok/s"));
    }
    t.push(tile("error_rate", T("错误率", "Error rate"), num(ep.error_rate, "ratio")));
    // the outcome figures: successes of all requests, timeouts and rate limits
    t.push(tile("succeeded", T("成功", "Succeeded"), int(ep.successes), "/ " + int(ep.requests)));
    t.push(tile("timeout_rate", T("超时", "Timeouts"), num(ep.timeout_rate, "ratio")));
    t.push(tile("rate_limited_rate", T("限流（429）", "Rate limited (429)"), num(ep.rate_limited_rate, "ratio")));
    return kpiHTML(t, T("关键指标", "Key figures"));
  }
  function endpointBlock(ep, title, embed) {
    var o = [];
    if (title) o.push('<h4 class="zp-h">' + esc(title) + "</h4>");
    o.push(tiles(ep, embed));
    var line = [];
    if (ep.cached_excluded) line.push(int(ep.cached_excluded) + " " + T("缓存命中（不计入统计）", "cached (excluded)"));
    // failures on the network path / inside ekte (#99), as _reliability_line in
    // ekte/report/performance.py; absent in reports saved before #99
    if (ep.network_errors) line.push(int(ep.network_errors) + " " + T("网络失败（非中转站所致）", "network failures (not the relay's)"));
    if (ep.local_errors) line.push(int(ep.local_errors) + " " + T("ekte 内部失败（非中转站所致）", "ekte failures (not the relay's)"));
    if (ep.retried) line.push(int(ep.retried) + " " + T("次重试", "repeated"));
    if (line.length) o.push('<p class="zp-muted">' + esc(line.join(" · ")) + "</p>");
    var extra = [];
    if (ep.cold_start_ms != null)
      extra.push(T("冷启动（首个请求）", "Cold start (first request)") + ": " + num(ep.cold_start_ms) + " ms" +
        (ep.cold_start_ttft_ms != null ? ", TTFT " + num(ep.cold_start_ttft_ms) + " ms" : ""));
    var c = ep.concurrency;
    if (c && embed)
      extra.push(T("并发负载", "Under load") + " (" + int(c.requests) + " × " + int(c.concurrency) + "): " +
        T("延迟 p50", "Latency p50") + " " + num(c.latency_ms && c.latency_ms.p50) + " ms");
    else if (c)
      extra.push(T("并发负载", "Under load") + " (" + int(c.requests) + " × " + int(c.concurrency) + "): " +
        T("总吞吐", "aggregate") + " " + num(c.aggregate_tps_local) + " tok/s, " + T("延迟 p50", "Latency p50") + " " +
        num(c.latency_ms && c.latency_ms.p50) + " ms");
    if (extra.length) o.push('<ul class="zp-list">' + extra.map(function (x) { return "<li>" + esc(x) + "</li>"; }).join("") + "</ul>");
    o.push(statTable(ep, title));
    if ((ep.ttft_by_input || []).length > 1) {
      o.push(tbox(title ? fill(T("{who}：按提示词长度", "{who}: by prompt size"), { who: title }) : T("按提示词长度", "By prompt size"),
        '<thead><tr><th>' + esc(T("提示词长度", "Prompt size")) + '</th><th class="n">n</th>' +
        '<th class="n">TTFT p50</th><th class="n">' + esc(T("延迟 p50", "Latency p50")) + "</th></tr></thead>",
        ep.ttft_by_input.map(function (b) {
          return "<tr><td>" + esc(b.label) + '</td><td class="n">' + int(b.count) + '</td><td class="n">' + num(b.ttft_p50_ms) +
            '</td><td class="n">' + num(b.latency_p50_ms) + "</td></tr>";
        }).join("")));
    }
    return o.join("");
  }

  // Same rule as PerformanceComparison.target_better in ekte/models.py: true /
  // false when the target is better / worse, null within 2% or with a side missing.
  function targetBetter(c) {
    if (c.delta == null || c.target == null || c.baseline == null) return null;
    var scale = Math.max(Math.abs(c.target), Math.abs(c.baseline));
    if (!scale || Math.abs(c.delta) / scale < 0.02) return null;
    return c.delta > 0 === !!c.higher_is_better;
  }
  function compareTable(rows) {
    return tbox(T("目标 vs 基线", "Target vs baseline"), '<thead><tr><th>' + esc(T("指标", "Metric")) + '</th><th class="n">' +
      esc(T("目标", "Target")) + '</th><th class="n">' + esc(T("基线", "Baseline")) + '</th><th class="n">Δ</th><th class="n">' +
      esc(T("比值", "Ratio")) + "</th></tr></thead>", rows.map(function (c) {
        var lab = COMPARE[c.metric] ? T(COMPARE[c.metric][0], COMPARE[c.metric][1]) : c.metric;
        var sign = c.delta > 0 ? "+" : "";
        var d = c.delta == null ? "—" : c.unit === "ratio" ? sign + fixed(c.delta * 100, 1) + " pp" : sign + num(c.delta);
        var b = targetBetter(c), cls = b === true ? " zp-better" : b === false ? " zp-worse" : "";
        var mark = b === true ? "✓ " : b === false ? "✗ " : "";
        return "<tr><td>" + esc(lab) + unitHTML(c.unit) + '</td><td class="n">' +
          num(c.target, c.unit) + '</td><td class="n">' + num(c.baseline, c.unit) + '</td><td class="n' + cls + '">' + mark + d +
          '</td><td class="n">' + (c.ratio == null ? "—" : fixed(c.ratio, 2) + "x") + "</td></tr>";
      }).join("")) +
      '<p class="zp-muted"><span class="zp-better">✓ ' + esc(T("目标更好", "target better")) + '</span> · <span class="zp-worse">✗ ' +
      esc(T("目标更差", "target worse")) + "</span> " + esc(T("（相差 2% 以内视为持平）", "(within 2% counts as even)")) + "</p>";
  }
  var MODE_TITLE = { stream: ["流式", "Streaming"], non_stream: ["非流式", "Non-streaming"] };
  function modeBlock(mode, target, baseline, comparison, titled, embed) {
    var o = [];
    if (titled && MODE_TITLE[mode]) o.push('<h4 class="zp-h zp-mode">' + esc(T(MODE_TITLE[mode][0], MODE_TITLE[mode][1])) + "</h4>");
    o.push(endpointBlock(target, baseline ? T("目标", "Target") : "", embed));
    if (baseline) o.push(endpointBlock(baseline, T("基线", "Baseline"), embed));
    if ((comparison || []).length) {
      o.push('<h4 class="zp-h">' + esc(T("目标 vs 基线", "Target vs baseline")) + "</h4>");
      o.push(compareTable(comparison));
    }
    return o.join("");
  }

  // scale: the y-range the user chose (null: automatic, which in a finished
  // report is the full range)
  var sectionState = { metric: "latency", open: false, scale: null };
  // The parts of a report's chart that follow its metric and y-range.
  function sectionParts(perf, pid) {
    var recs = perf.requests, st = sectionState;
    var shown = isEmbed(perf) ? "latency" : st.metric;
    var s = scaleState(recs, shown, st.scale, "full"), c = chartSvg(recs, shown, s.eff);
    return {
      scale: hasProbe(recs) ? scaleBar(s, c) : "",
      plot: plotHtml(c, shown, pid, st.open),
      legend: legend(recs, !!perf.baseline, c.over),
    };
  }
  function section(perf) {
    if (!perf || !perf.target) return "";
    var modes = perf.modes || [];
    var embed = isEmbed(perf);
    var kind = embed ? "" : [perf.mode].concat(modes.map(function (m) { return m.mode; }))
      .filter(function (m) { return MODE_TITLE[m]; })
      .map(function (m) { return T(MODE_TITLE[m][0], MODE_TITLE[m][1]); }).join(" + ");
    var src = perf.source === "probe" && embed
      ? T("来源：专用性能探测", "Source: dedicated probe") + " — " +
        fill(T("{n} 个请求", "{n} requests"), { n: int(perf.probe_requests) })
      : perf.source === "probe"
      ? T("来源：专用性能探测", "Source: dedicated probe") + " — " +
        fill(T("{n} × {max} tokens", "{n} × {max} tokens"), {
          n: int(perf.probe_requests),
          max: perf.probe_max_tokens ? int(perf.probe_max_tokens) : "?",
        }) + (kind ? " · " + kind : "")
      : T("来源：本次检测自身的请求", "Source: the audit's own requests");
    var pid = "zp" + ++seq;
    var o = ['<div class="zp-section" data-zp="' + pid + '">'];
    var scored = perf.source === "probe"
      ? T("稳定性计入性能表现维度", "Consistency is scored in the performance dimension")
      : T("仅供参考，不计分", "Informational — not scored");
    o.push('<p class="zp-muted">' + esc(src) + " · " + esc(scored) + "</p>");
    var parts = sectionParts(perf, pid);
    o.push(tabs(embed ? "latency" : sectionState.metric, pid, embed));
    o.push(parts.scale, parts.plot, parts.legend);
    o.push(modeBlock(perf.mode, perf.target, perf.baseline, perf.comparison, !embed && modes.length > 0, embed));
    modes.forEach(function (m) {
      o.push(modeBlock(m.mode, m.target, m.baseline, m.comparison, !embed, embed));
    });
    if (perf.probe_cost) {
      var pc = perf.probe_cost;
      o.push('<p class="zp-muted">' + esc(T("探测成本", "Probe cost")) + ": " + esc(T("请求数", "Requests")) + " " +
        int(pc.requests) + " · " + esc(embed
          ? fill(T("{input} 个输入 token（usage）", "{input} input tokens (usage)"), { input: num(pc.input_tokens_reported) })
          : fill(T("{input} + {output} tokens（usage）", "{input} + {output} tokens (usage)"),
            { input: num(pc.input_tokens_reported), output: num(pc.output_tokens_reported) })) + "</p>");
    }
    if ((perf.notes || []).length)
      o.push('<ul class="zp-list zp-notes">' + perf.notes.map(function (n) { return "<li>" + esc(note(n)) + "</li>"; }).join("") + "</ul>");
    o.push("</div>");
    return o.join("");
  }
  // Re-draw only the chart of a rendered section when its metric tab changes.
  function wireSection(root, perf) {
    if (!root) return;
    var sec = root.querySelector(".zp-section");
    var pid = sec && sec.getAttribute("data-zp");
    if (!pid) return;
    // a newly shown report's chart moves in; a re-render of the same one
    // (language switch) stays still
    if (root.zpPerf !== perf) {
      root.zpPerf = perf;
      motion(root.querySelector("svg.zp-chart"));
    }
    // redraw the y-range switch, plot and legend; `then(oldSvg)` adds motion
    function redraw(then) {
      var parts = sectionParts(perf, pid), old = root.querySelector("svg.zp-chart");
      hideTip();
      [[".zp-scale", parts.scale], [".zp-plot", parts.plot], [".zp-legend", parts.legend]].forEach(function (p) {
        var el = root.querySelector(p[0]);
        if (el) el.outerHTML = p[1];
      });
      wireSection(root, perf);
      then(old);
    }
    wire(root, function (id) {
      sectionState.metric = id;
      var tabsEl = root.querySelector(".zp-tabs");
      if (tabsEl) tabsEl.outerHTML = tabs(id, pid);
      redraw(function () { motion(root.querySelector("svg.zp-chart")); });
    }, function (open) {
      sectionState.open = open;
    });
    root.querySelectorAll(".zp-scale [data-scale]").forEach(function (b) {
      b.onclick = function () {
        var id = b.getAttribute("data-scale");
        sectionState.scale = id === "auto" ? null : id;
        redraw(function (old) {
          rescale(old, root.querySelector("svg.zp-chart"));
          var f = root.querySelector('.zp-seg [aria-pressed="true"]');
          if (f) f.focus(); // the pressed button was redrawn
        });
      };
    });
  }

  // ---- motion (chartmotion.js) ------------------------------------------ //
  function motion(svg, fresh) {
    var M = window.EkteMotion;
    if (!M || !svg) return;
    if (fresh) M.pop(svg, fresh);
    else M.enter(svg);
  }
  // an axis changed: the requests slide from where `old` drew them (and the
  // `fresh` ones, new in this frame, pop in)
  function rescale(old, svg, fresh) {
    var M = window.EkteMotion;
    if (M && M.rescale && old && svg) M.rescale(old, svg, fresh);
  }
  // motion is allowed: chartmotion.js is loaded, the user does not ask for
  // reduced motion and the header's motion switch is on
  function moving() {
    var M = window.EkteMotion;
    return !!(M && M.moving && M.moving());
  }
  function changed(a, b) {
    return Math.abs(a - b) > 1e-6 * Math.max(Math.abs(a), Math.abs(b), 1);
  }
  // after a live render: a new chart (first draw, another metric) sweeps in;
  // when an axis changed (the y-range switch, a slower request, the x-axis of
  // a finished audit) the requests slide to their new place; otherwise only
  // the requests it did not show before pop in
  function liveMotion(self, chart) {
    var svg = self.host && self.host.querySelector ? self.host.querySelector("svg.zp-chart") : null;
    if (!svg || svg === self.zmSvg) return;
    var old = self.zmSvg, was = self.zmAxes;
    var axes = { scale: self.scaleEff, x: chart.xMax, y: chart.yMax };
    var moved = !!old && !!was && (was.scale !== axes.scale || changed(was.x, axes.x) || changed(was.y, axes.y));
    self.zmSvg = svg;
    self.zmAxes = axes;
    var seen = {}, fresh = [], prev = self.zmSeen, first = !prev || self.zmMetric !== self.metric;
    Array.prototype.forEach.call(svg.querySelectorAll(".zp-pt, .zp-fail"), function (el) {
      var s = (/^#(\d+)\s/.exec(el.getAttribute("data-tip") || "") || [])[1];
      seen[s] = 1;
      if (!first && !prev[s]) fresh.push(el);
    });
    self.zmSeen = seen;
    self.zmMetric = self.metric;
    if (first) motion(svg);
    else if (moved) rescale(old, svg, fresh);
    else if (fresh.length) motion(svg, fresh);
  }

  // ---- live: the x-axis keeps time between requests ----------------------- //
  // While an audit runs and motion is allowed, the plot's right edge is "now":
  // between requests it creeps on, one animation frame at a time, so the chart
  // grows with the audit instead of in steps. Only positions change (the dots,
  // lines, band and time ticks of the drawn <svg>), never what the chart says:
  // its accessible name and data table stay as the last render left them.
  // The loop stops as soon as motion is switched off (or reduced motion is
  // asked for), the audit ends, or the chart is hidden or replaced; the next
  // render starts it again. Without motion the x-axis ends at the last
  // request, as in a report.
  function clockNow() {
    return typeof performance !== "undefined" && performance.now ? performance.now() : Date.now();
  }
  var PW = W - ML - MR;
  function scaleX(v, k) { return ML + (v - ML) * k; }
  // the absolute x of every "M x,y" / "L x,y" (relative moves keep their
  // size); `off`: how far a mark's start lies left of its centre (a failure
  // cross starts 4 px left of the request's x), so the mark keeps its centre
  function scaleD(d, k, off) {
    return d.replace(/([ML])(-?[\d.]+),/g, function (m, c, v) {
      return c + (scaleX(parseFloat(v) + off, k) - off).toFixed(1) + ",";
    });
  }
  // What the loop moves in a freshly drawn chart, at the x-axis it was drawn with.
  function creepModel(svg, xMax) {
    var circles = [], paths = [];
    Array.prototype.forEach.call(svg.querySelectorAll("circle.zp-pt"), function (el) {
      circles.push([el, parseFloat(el.getAttribute("cx")) || 0]);
    });
    Array.prototype.forEach.call(svg.querySelectorAll(".zp-trend path, .zp-band path, .zp-fail, .zp-off"), function (el) {
      var fail = el.classList.contains("zp-fail");
      paths.push([el, el.getAttribute("d") || "", fail ? failHalf({ counted: !el.classList.contains("uncounted") }) : 0]);
    });
    return { svg: svg, xMax: xMax, shown: xMax, circles: circles, paths: paths, ticks: svg.querySelector(".zp-xt") };
  }
  function creepTo(g, max) {
    var k = g.xMax / max;
    g.circles.forEach(function (c) { c[0].setAttribute("cx", scaleX(c[1], k).toFixed(1)); });
    g.paths.forEach(function (p) { p[0].setAttribute("d", scaleD(p[1], k, p[2])); });
    if (g.ticks) {
      var xa = timeAxis(max), ticks = timeTicks(xa, function (s) { return ML + (s / max) * PW; }, W - 2);
      var labels = ticks.map(function (t) { return t.label; }).join("|");
      var els = g.ticks.querySelectorAll("text");
      var shown = Array.prototype.map.call(els, function (e) { return e.textContent; }).join("|");
      if (labels !== shown) {
        // a new tick came into view, or a new step: it fades in
        var had = {};
        Array.prototype.forEach.call(els, function (e) { had[e.textContent] = 1; });
        g.ticks.innerHTML = timeTicksHtml(ticks);
        Array.prototype.forEach.call(g.ticks.querySelectorAll("text"), function (e) {
          if (!had[e.textContent] && typeof e.animate === "function") e.animate([{ opacity: 0 }, { opacity: 1 }], { duration: 300, easing: "ease-out" });
        });
      } else {
        ticks.forEach(function (t, i) { if (els[i]) els[i].setAttribute("x", t.x.toFixed(1)); });
      }
    }
    g.shown = max;
  }
  // ---- live panel -------------------------------------------------------- //
  function Live(host) {
    this.host = host;
    this.metric = "latency";
    this.open = false;
    this.pid = "zpl" + ++seq;
    this.reset({});
  }
  Live.prototype.reset = function (opts) {
    this.records = [];
    this.probeTotal = (opts && opts.probeTotal) || 0;
    this.hasBaseline = !!(opts && opts.hasBaseline);
    this.pending = false;
    this.scale = null; // the y-range the user chose; null: automatic (a new audit starts automatic)
    this.scaleEff = null; // the y-range shown
    this.el = null; // the rendered panel's parts, patched in place by render()
    this.zmSeen = this.zmSvg = this.zmAxes = null; // what the chart showed (liveMotion)
    // the audit's clock: performance.now() when it started, estimated from the
    // records as they arrive (null until one has); see creep()
    this.running = true;
    this.t0 = null;
    this.halt();
    this.table = null; // what the data table currently shows (see fillTable)
    if (this.host) this.host.innerHTML = "";
  };
  Live.prototype.add = function (records) {
    var self = this, at = clockNow();
    (records || []).forEach(function (r) {
      self.records.push(r);
      // a request ends before it is reported: the earliest estimate of the
      // start (a replayed log arrives all at once) is the closest one
      if (!isCall(r) || typeof r.start_ms !== "number") return;
      var t0 = at - (r.start_ms + (r.duration_ms || 0));
      if (self.t0 === null || t0 < self.t0) self.t0 = t0;
    });
    if (this.pending) return;
    this.pending = true;
    requestAnimationFrame(function () {
      self.pending = false;
      self.render();
    });
  };
  // The first render builds the panel; later ones (one per animation frame
  // while records stream in) update its tiles, probe bar, chart and legend in
  // place, and redraw the tabs only when their markup changes (a new metric or
  // language). The data table is built only while its toggle is open, and new
  // records are appended to it.
  Live.prototype.render = function () {
    if (!this.host || !this.records.length) return;
    var recs = this.records;
    // completion calls, or a non-chat job's embedding/rerank calls
    var calls = recs.filter(isCall);
    var embedOnly = calls.length > 0 && !calls.some(function (r) { return r.op === "complete"; });
    // an embedding/rerank audit has latency only (no tokens, no streaming)
    if (embedOnly) this.metric = "latency";
    var target = calls.filter(function (r) { return r.endpoint !== "baseline" && r.ok && !r.cached; });
    var probeDone = calls.filter(function (r) { return r.endpoint !== "baseline" && r.phase === "probe"; }).length;
    var tps = target.map(function (r) { return r.decode_tps_local != null ? r.decode_tps_local : r.decode_tps_reported; });
    var ttftP50 = p50(target.map(function (r) { return r.ttft_ms; }));
    var tpsP50 = p50(tps);
    var decodeLabel = T("解码速度 p50", "Decode speed p50");
    // Non-streamed calls have no first token, so no TTFT and no decode speed
    // (it needs the first-token time). Until a streamed call lands, show the
    // end-to-end speed instead, as the final report does.
    if (tpsP50 == null) {
      var e2e = p50(target.map(function (r) { return r.e2e_tps_local != null ? r.e2e_tps_local : r.e2e_tps_reported; }));
      if (e2e != null) {
        tpsP50 = e2e;
        decodeLabel = T("端到端速度 p50", "End-to-end speed p50");
      }
    }
    // y-range: focused on the probe while it runs, unless the user chose one
    var running = this.probeTotal > 0 && probeDone > 0 && probeDone < this.probeTotal;
    var sc = scaleState(recs, this.metric, this.scale, running ? "probe" : "full");
    var said = !this.scale && this.scaleEff && sc.eff !== this.scaleEff ? scaleSaid(sc.eff) : "";
    this.scaleEff = sc.eff;
    var chartV = chartSvg(recs, this.metric, sc.eff, this.clock());
    var v = {
      title: T("性能 · 实时", "Performance · live"),
      head: [
        tile("requests", T("请求数", "Requests"), int(calls.length)),
        tile("latency_p50", T("延迟 p50", "Latency p50"), num(p50(target.map(function (r) { return r.duration_ms; }))), "ms"),
      ].concat(embedOnly ? [] : [
        tile("ttft_p50", "TTFT p50", num(ttftP50), "ms"),
        tile("decode_tps", decodeLabel, num(tpsP50), "tok/s"),
      ]),
      probe: null,
      embed: embedOnly,
      tabs: tabs(this.metric, this.pid, embedOnly),
      scale: this.probeTotal > 0 || hasProbe(recs) ? scaleBar(sc, chartV) : "",
      chart: chartV,
      legend: legend(recs, this.hasBaseline, chartV.over),
    };
    if (this.probeTotal) {
      var label = T("性能探测", "Performance probe");
      v.probe = {
        label: label,
        text: label + " " + int(probeDone) + "/" + int(this.probeTotal),
        max: String(this.probeTotal),
        now: String(Math.min(probeDone, this.probeTotal)),
        width: Math.min(100, Math.round((probeDone / this.probeTotal) * 100)) + "%",
      };
    }
    // Streamed re-renders must not take keyboard focus away from a tab or
    // from the data-table toggle, ...
    var act = document.activeElement, refocus = null;
    if (act && act !== this.host && this.host.contains(act)) {
      // (the selected tab: after an arrow key the focused one is the old metric)
      if (act.getAttribute("data-metric")) refocus = '.zp-tabs [data-metric="' + this.metric + '"]';
      else if (act.matches(".zp-data > .disclosure")) refocus = ".zp-data > .disclosure";
      // a y-range button (gone after "Back to automatic": the pressed one)
      else if (act.getAttribute("data-scale"))
        refocus = act.getAttribute("data-scale") === "auto" ? '.zp-seg [aria-pressed="true"]'
          : '.zp-seg [data-scale="' + act.getAttribute("data-scale") + '"]';
    }
    // ... nor jump an open data table back to its top.
    var box = this.host.querySelector(".zp-data-scroll"), scrollTop = box ? box.scrollTop : 0;
    if (act && box && box.contains(act)) refocus = ".zp-data-scroll";
    var el = this.el;
    if (el && el.root.parentNode === this.host && !el.probe === !v.probe && !el.scale === !v.scale) this.patch(v);
    else this.build(v);
    if (said && this.el && this.el.say) this.el.say.textContent = said;
    liveMotion(this, chartV);
    this.creep(chartV);
    box = this.host.querySelector(".zp-data-scroll");
    if (box && scrollTop && box.scrollTop !== scrollTop) box.scrollTop = scrollTop;
    // Only an element that was replaced is focused again (no focus() call,
    // and so no new announcement, while it stays in place).
    if (refocus && !this.host.contains(act)) {
      var f = this.host.querySelector(refocus);
      if (f) f.focus();
    }
  };
  // Seconds since the audit started while it runs and motion is allowed
  // (the creeping x-axis), else 0: the axis ends at the last request.
  Live.prototype.clock = function () {
    return this.running && this.t0 !== null && moving() ? (clockNow() - this.t0) / 1000 : 0;
  };
  Live.prototype.creep = function (chart) {
    var self = this;
    this.halt();
    this.geo = null;
    if (chart.empty || !this.clock() || typeof requestAnimationFrame !== "function") return;
    var svg = this.host.querySelector("svg.zp-chart");
    if (!svg) return;
    var g = creepModel(svg, chart.xMax);
    this.geo = g;
    function step() {
      self.raf = 0;
      var now = self.clock();
      if (!now || self.geo !== g || !svg.isConnected || !svg.getClientRects().length) return;
      var max = Math.max(chart.last, now);
      // half a pixel's worth or more at the right edge: move
      if (Math.abs(max - g.shown) / max * PW >= 0.05) creepTo(g, max);
      self.raf = requestAnimationFrame(step);
    }
    this.raf = requestAnimationFrame(step);
  };
  Live.prototype.halt = function () {
    if (this.raf && typeof cancelAnimationFrame === "function") cancelAnimationFrame(this.raf);
    this.raf = 0;
  };
  // The audit is over (its report arrived, it failed or was cancelled): the
  // x-axis ends at the last request again (sliding back there with motion).
  Live.prototype.stop = function () {
    if (!this.running) return;
    this.running = false;
    this.halt();
    if (this.el) this.render();
  };
  function plotInner(c, open, pid) {
    return c.html + (c.empty ? "" : dataTable(c.calls, c.m, open, true, pid + "-data"));
  }
  Live.prototype.build = function (v) {
    var self = this;
    var prev = this.host.querySelector(".zp-data");
    // the toggle may have been opened before its "toggle" event ran
    var open = this.open || dataOpen(prev);
    var o = ['<div class="zp-live"><div class="zp-live-h">' + esc(v.title) + "</div>"];
    o.push(kpiHTML(v.head, v.title));
    if (v.probe) {
      o.push('<div class="zp-probe"><span>' + esc(v.probe.text) + '</span><div class="zp-bar" role="progressbar" aria-label="' +
        esc(v.probe.label) + '" aria-valuemin="0" aria-valuemax="' + v.probe.max + '" aria-valuenow="' + v.probe.now +
        '"><i style="width:' + v.probe.width + '"></i></div></div>');
    }
    o.push(v.tabs);
    o.push(v.scale);
    o.push('<div class="zp-plot" role="tabpanel" id="' + this.pid + '-panel" aria-labelledby="' + this.pid + "-tab-" +
      this.metric + '">' + plotInner(v.chart, open, this.pid) + "</div>");
    o.push(v.legend);
    // announces an automatic y-range switch (kept across patches, so it speaks)
    o.push('<div class="zp-sr" role="status"></div>');
    o.push("</div>");
    this.host.innerHTML = o.join("");
    this.markTable(open, v.chart);
    this.el = null;
    var root = this.host.querySelector(".zp-live");
    if (!root) return; // not a real DOM (the tests): nothing to update in place
    var probe = root.querySelector(".zp-probe");
    this.el = {
      root: root,
      title: root.querySelector(".zp-live-h"),
      // the tiles, updated in place as requests stream in (no focus moved)
      kpi: window.EkteKpi && root.querySelector(".zp-kpis") ? window.EkteKpi.mount(root.querySelector(".zp-kpis"), v.head, { label: v.title }) : null,
      probe: probe && { text: probe.querySelector("span"), bar: probe.querySelector(".zp-bar"), fill: probe.querySelector(".zp-bar i") },
      tabs: root.querySelector(".zp-tabs"),
      scale: root.querySelector(".zp-scale"),
      plot: root.querySelector(".zp-plot"),
      legend: root.querySelector(".zp-legend"),
      say: root.querySelector(".zp-sr"),
      cache: { tabs: v.tabs, tabsKey: tabs(METRICS[0].id, this.pid, v.embed), scale: v.scale, chart: v.chart.html, empty: v.chart.empty, legend: v.legend },
    };
    this.wirePlot();
    wireTabs(root, function (id) { self.setMetric(id); });
    // the y-range switch (redrawn as it changes: one delegated handler)
    root.addEventListener("click", function (e) {
      var b = e.target && e.target.closest ? e.target.closest("[data-scale]") : null;
      if (!b || !root.contains(b) || b.disabled) return;
      var id = b.getAttribute("data-scale");
      self.scale = id === "auto" ? null : id;
      self.render();
    });
    // One delegated tooltip handler for every chart mark, current and future
    // (shown where the pointer enters a mark: hover only, no movement tracking).
    root.addEventListener("mouseover", function (e) {
      var t = e.target && e.target.closest ? e.target.closest("[data-tip]") : null;
      if (t && root.contains(t)) showTip(e, t.getAttribute("data-tip"));
      else hideTip();
    });
    root.addEventListener("mouseleave", hideTip);
  };
  Live.prototype.setMetric = function (id) {
    this.metric = id;
    this.render();
  };
  // Hook up the data-table toggle (after the plot's contents were built).
  Live.prototype.wirePlot = function () {
    var self = this, el = this.el, det = el.plot.querySelector(".zp-data");
    el.det = det;
    el.box = det && det.querySelector(".zp-data-scroll");
    el.summary = det && det.querySelector(":scope > .disclosure > .t");
    if (!det) return;
    bindData(det);
    // Fill the table as the toggle opens, so it never shows up empty or stale
    // ("toggle" fires right after the region is shown, before it is painted).
    det.addEventListener("toggle", function () {
      if (!self.el || self.el.det !== det) return;
      self.open = dataOpen(det);
      if (self.open) self.fillTable();
    });
  };
  Live.prototype.patch = function (v) {
    var self = this, el = this.el, c = el.cache;
    setText(el.title, v.title);
    if (el.kpi) el.kpi.update(v.head);
    if (v.probe) {
      setText(el.probe.text, v.probe.text);
      setAttr(el.probe.bar, "aria-label", v.probe.label);
      setAttr(el.probe.bar, "aria-valuemax", v.probe.max);
      setAttr(el.probe.bar, "aria-valuenow", v.probe.now);
      if (el.probe.fill.style.width !== v.probe.width) el.probe.fill.style.width = v.probe.width;
    }
    var tabsKey = tabs(METRICS[0].id, this.pid, v.embed);
    if (v.tabs !== c.tabs && tabsKey === c.tabsKey) {
      // another metric: move the selection, keeping the buttons (and focus)
      el.tabs.querySelectorAll("[data-metric]").forEach(function (b) {
        var on = b.getAttribute("data-metric") === self.metric;
        setAttr(b, "aria-selected", String(on));
        if (b.tabIndex !== (on ? 0 : -1)) b.tabIndex = on ? 0 : -1;
        b.classList.toggle("on", on);
        if (!on && b.getAttribute("class") === "") b.removeAttribute("class");
      });
      c.tabs = v.tabs;
    }
    if (v.tabs !== c.tabs) {
      // new labels (a language switch): redraw them
      c.tabsKey = tabsKey;
      el.tabs.outerHTML = v.tabs;
      el.tabs = el.root.querySelector(".zp-tabs");
      wireTabs(el.root, function (id) { self.setMetric(id); });
      c.tabs = v.tabs;
    }
    if (v.scale !== c.scale && el.scale) {
      el.scale.outerHTML = v.scale;
      el.scale = el.root.querySelector(".zp-scale");
      c.scale = v.scale;
    }
    setAttr(el.plot, "aria-labelledby", this.pid + "-tab-" + this.metric);
    if (v.chart.empty !== c.empty) {
      // the first samples arrived (or this metric has none): the plot gains
      // or loses its data table
      var open = this.open || dataOpen(el.det);
      el.plot.innerHTML = plotInner(v.chart, open, this.pid);
      this.markTable(open, v.chart);
      this.wirePlot();
    } else if (v.chart.html !== c.chart) {
      el.plot.firstElementChild.outerHTML = v.chart.html;
    }
    c.chart = v.chart.html;
    c.empty = v.chart.empty;
    if (el.summary) setText(el.summary, dataSummary());
    if (dataOpen(el.det)) this.fillTable();
    if (v.legend !== c.legend) {
      el.legend.outerHTML = v.legend;
      el.legend = el.root.querySelector(".zp-legend");
      c.legend = v.legend;
    }
  };
  function setText(node, s) {
    if (node && node.textContent !== s) node.textContent = s;
  }
  function setAttr(node, name, s) {
    if (node && node.getAttribute(name) !== s) node.setAttribute(name, s);
  }
  // Note what a just built plot's data table holds (nothing while closed).
  Live.prototype.markTable = function (open, chart) {
    this.table = open && !chart.empty ? { recs: this.records, n: this.records.length, key: this.tableKey(chart.m) } : null;
  };
  // What a data-table row's markup depends on besides its record.
  Live.prototype.tableKey = function (m) {
    return [m.id, dataHead(m), loc(), T("失败", "failed"), T("缓存命中（不计入统计）", "cached (excluded)"),
      T("非流式", "non-streaming"), endpointName({}), endpointName({ endpoint: "baseline" }),
      phaseName("probe"), phaseName("passive")].join("\n");
  };
  // Bring the open data table up to date: append the rows of records added
  // since it was built, or rebuild it after a metric or language change.
  Live.prototype.fillTable = function () {
    var el = this.el, box = el && el.box;
    if (!box) return;
    var m = metric(this.metric), recs = this.records, key = this.tableKey(m), t = this.table;
    var tbody = box.querySelector("tbody");
    var complete = isCall;
    if (t && tbody && t.key === key && t.recs === recs && t.n <= recs.length) {
      if (t.n < recs.length) {
        var rows = dataRows(recs.slice(t.n).filter(complete), m);
        if (rows.length) tbody.insertAdjacentHTML("beforeend", rows.map(function (r) { return dataRow(r, m); }).join(""));
      }
    } else {
      var top = box.scrollTop;
      box.innerHTML = dataTableHtml(dataRows(recs.filter(complete), m), m, box.id + "-cap");
      if (top && box.scrollTop !== top) box.scrollTop = top;
    }
    this.table = { recs: recs, n: recs.length, key: key };
  };

  // ---- styles (injected once) ------------------------------------------- //
  // Every colour is a --zp-* property. The defaults (a neutral palette) sit
  // in :where(), i.e. zero specificity, so any page rule setting them wins.
  var CSS =
    ":where(.zp-section,.zp-live,.zp-tip){--zp-t:#2a78d6;--zp-b:#eb6834;--zp-x:#d03b3b;--zp-surface:#fffefb;" +
    "--zp-grid:#e7ece5;--zp-ink:#0c211e;--zp-ink2:#566460;--zp-faint:#93a09b;--zp-panel:#fff;" +
    "--zp-track:#e3ebe3;--zp-tab:#fbfdfa;--zp-tab-on:#0c211e;--zp-tab-on-ink:#fff;--zp-cached:#8c959f;" +
    "--zp-better:#1a7f37;--zp-worse:#cb3b2e;--zp-focus:#2a78d6;--zp-tip-bg:#0c211e;--zp-tip-ink:#fff;" +
    "--zp-tip-shadow:rgba(0,0,0,.5)}" +
    ".zp-section,.zp-live{text-align:left}" +
    ".zp-live{margin:var(--s-4) auto 0;max-width:620px;background:var(--zp-panel);border:1px solid var(--zp-grid);border-radius:var(--r-md);padding:var(--s-3) var(--s-4)}" +
    ".zp-live-h{font-weight:700;font-size:var(--t-sm);color:var(--zp-ink);margin-bottom:var(--s-2)}" +
    ".zp-kpis{margin:var(--s-1) 0 var(--s-3)}" +
    ".zp-probe{display:flex;align-items:center;gap:var(--s-3);font-size:var(--t-xs);color:var(--zp-ink2);margin:0 0 var(--s-2);font-family:var(--mono,monospace)}" +
    ".zp-bar{flex:1;height:5px;background:var(--zp-track);border-radius:var(--r-pill);overflow:hidden}" +
    ".zp-bar i{display:block;height:100%;background:var(--zp-t);transition:width var(--dur-slow)}" +
    ".zp-tabs{display:flex;flex-wrap:wrap;gap:var(--s-2);margin:var(--s-1) 0 var(--s-2)}" +
    ".zp-tabs button{font:600 var(--t-xs) var(--sans,system-ui);color:var(--zp-ink2);background:var(--zp-tab);border:1.5px solid var(--zp-grid);border-radius:var(--r-pill);padding:var(--s-1) var(--s-3);cursor:pointer}" +
    ".zp-tabs button.on{color:var(--zp-tab-on-ink);background:var(--zp-tab-on);border-color:var(--zp-tab-on)}" +
    ".zp-tabs button:focus-visible,.zp-data>.disclosure:focus-visible{outline:2px solid var(--zp-focus);outline-offset:var(--s-0)}" +
    ".zp-chart{width:100%;height:auto;display:block}" +
    ".zp-grid{stroke:var(--zp-grid);stroke-width:1}" +
    ".zp-tick{fill:var(--zp-ink2);font-size:var(--t-2xs);font-variant-numeric:tabular-nums}" +
    ".zp-pt{stroke:var(--zp-surface);stroke-width:2}.zp-pt.t{fill:var(--zp-t)}.zp-pt.b{fill:var(--zp-b)}" +
    // audit (passive) requests: a lightly tinted ring in the series colour, so the
    // mark keeps >= 3:1 (its stroke) yet reads apart from solid and hollow points;
    // cached hits: grey, ringed in the secondary ink
    ".zp-pt.passive{fill-opacity:.35}.zp-pt.passive.t{stroke:var(--zp-t)}.zp-pt.passive.b{stroke:var(--zp-b)}" +
    ".zp-pt.t.cached,.zp-pt.b.cached{fill:var(--zp-cached);fill-opacity:.6;stroke:var(--zp-ink2)}.zp-pt:hover{stroke:var(--zp-ink)}" +
    ".zp-pt.hollow{fill:var(--zp-surface)}.zp-pt.hollow.t{stroke:var(--zp-t)}.zp-pt.hollow.b{stroke:var(--zp-b)}" +
    ".zp-legend .zp-key.hollow{background:transparent;border:2px solid var(--zp-t);box-sizing:border-box}" +
    ".zp-better{color:var(--zp-better);font-weight:700}.zp-worse{color:var(--zp-worse);font-weight:700}" +
    ".zp-mode{border-top:1px solid var(--zp-grid);padding-top:var(--s-4);margin-top:var(--s-5);font-size:var(--t-md)}" +
    ".zp-fail{stroke:var(--zp-x);stroke-width:2;stroke-linecap:round}" +
    // not the relay's failures (#172): grey, at full opacity (>= 3:1, BITV 9.1.4.11)
    ".zp-fail.imp{stroke:var(--zp-ink2);fill:none;stroke-width:1.75;stroke-linejoin:round}" +
    ".zp-fail.uncounted{stroke:var(--zp-ink2);stroke-width:1.25}" +
    // full opacity (>= 3:1 like the dots, BITV 9.1.4.11), thinner than a mark
    ".zp-trend path{fill:none;stroke-width:1.5;stroke-linejoin:round;stroke-linecap:round}" +
    ".zp-trend .t{stroke:var(--zp-t)}.zp-trend .b{stroke:var(--zp-b)}" +
    // the p25–p75 band: a wash behind the line (the line carries the 3:1)
    ".zp-band path{stroke:none;fill-opacity:.14}.zp-band .t{fill:var(--zp-t)}.zp-band .b{fill:var(--zp-b)}" +
    // probe requests: small and translucent with a hairline in the series
    // colour (the outline keeps each dot >= 3:1, BITV 9.1.4.11), so a dense run
    // reads as a light cloud around the median, not a chain of rings
    ".zp-pt.probe{stroke-width:1;fill-opacity:.4}.zp-pt.probe.t{stroke:var(--zp-t)}.zp-pt.probe.b{stroke:var(--zp-b)}" +
    ".zp-pt.probe.hollow{stroke-width:1.5;fill-opacity:1}.zp-pt.probe.cached{stroke:var(--zp-ink2)}" +
    // requests above a focused y-range: triangles on the top edge
    ".zp-off{stroke:var(--zp-surface);stroke-width:1.5}.zp-off.t{fill:var(--zp-t)}.zp-off.b{fill:var(--zp-b)}" +
    ".zp-off:hover{stroke:var(--zp-ink)}" +
    ".zp-key.line{width:14px;height:2px;border-radius:var(--r-pill);background:var(--zp-ink2);vertical-align:middle}" +
    ".zp-legend .zp-key.probe{width:7px;height:7px;background:color-mix(in srgb,var(--zp-t) 40%,transparent);border:1px solid var(--zp-t);box-sizing:border-box}" +
    ".zp-key.band{width:16px;height:10px;border-radius:var(--r-2xs);vertical-align:middle;background:linear-gradient(var(--zp-ink2),var(--zp-ink2)) center/100% 2px no-repeat," +
    "color-mix(in srgb,var(--zp-ink2) 22%,transparent)}" +
    ".zp-key.tri{width:0;height:0;border-radius:0;border:solid transparent;border-width:0 5px 9px;border-bottom-color:var(--zp-t)}" +
    // the y-range switch above the chart
    ".zp-scale{display:flex;flex-wrap:wrap;align-items:center;gap:var(--s-1) var(--s-3);margin:0 0 var(--s-1);font-size:var(--t-xs);color:var(--zp-ink2)}" +
    ".zp-seg{display:inline-flex;gap:var(--s-0);padding:var(--s-0);border:1.5px solid var(--zp-grid);border-radius:var(--r-pill);background:var(--zp-tab)}" +
    ".zp-seg button{font:600 var(--t-xs) var(--sans,system-ui);color:var(--zp-ink2);background:none;border:0;border-radius:var(--r-pill);padding:var(--s-1) var(--s-3);min-height:24px;cursor:pointer}" +
    ".zp-seg button[aria-pressed=true]{color:var(--zp-tab-on-ink);background:var(--zp-tab-on)}" +
    ".zp-seg button:disabled{opacity:.5;cursor:not-allowed}" +
    ".zp-auto{font:600 var(--t-xs) var(--sans,system-ui);color:var(--zp-ink);background:none;border:0;padding:var(--s-1) var(--s-0);min-height:24px;cursor:pointer;text-decoration:underline;text-underline-offset:2px}" +
    ".zp-seg button:focus-visible,.zp-auto:focus-visible{outline:2px solid var(--zp-focus);outline-offset:var(--s-0)}" +
    ".zp-sr{position:absolute;width:1px;height:1px;overflow:hidden;clip-path:inset(50%);white-space:nowrap}" +
    ".zp-legend{display:flex;flex-wrap:wrap;gap:var(--s-3);font-size:var(--t-xs);color:var(--zp-ink2);margin:var(--s-0) 0 var(--s-2)}" +
    ".zp-key{display:inline-block;width:9px;height:9px;border-radius:50%;margin-right:var(--s-1);font-style:normal}" +
    ".zp-key.t{background:var(--zp-t)}.zp-key.b{background:var(--zp-b)}" +
    ".zp-legend .zp-key.passive{background:color-mix(in srgb,var(--zp-t) 35%,transparent);border:2px solid var(--zp-t);box-sizing:border-box}" +
    ".zp-key.x{width:auto;height:auto;border-radius:0;color:var(--zp-x);font-weight:800}" +
    ".zp-key.x.imp{color:var(--zp-ink2)}.zp-key.x.uncounted{color:var(--zp-ink2);font-size:var(--t-2xs);font-weight:400;margin-right:var(--s-1)}" +
    ".zp-imp-note{flex-basis:100%;margin:0;color:var(--zp-ink)}" +
    ".zp-empty{font-size:var(--t-sm);color:var(--zp-faint);padding:var(--s-4) 0;text-align:center}" +
    ".zp-muted{font-size:var(--t-sm);color:var(--zp-ink2);margin:var(--s-2) 0;line-height:1.5}" +
    ".zp-h{font-size:var(--t-base);margin:var(--s-4) 0 var(--s-2);color:var(--zp-ink)}" +
    // the tables are ekte.css's Table (<table class="tbl zp-table">,
    // issue 227) in its scroll box (.tscroll, issue 320; numbers: .n): no
    // table rule here (issue 388)
    ".zp-unit{color:var(--zp-faint);font-size:var(--t-2xs)}" +
    ".zp-list{font-size:var(--t-sm);color:var(--zp-ink2);margin:var(--s-2) 0;padding-left:var(--s-4);line-height:1.55}" +
    // The data table is for screen readers until it takes focus or is opened
    // (:where keeps this overridable: a page may always show the toggle).
    ".zp-plot{position:relative}" +
    ".zp-data:where(:not(:focus-within):not(:has(>.disclosure[aria-expanded=true]))){position:absolute;left:0;bottom:0;width:1px;height:1px;overflow:hidden;clip-path:inset(50%);white-space:nowrap}" +
    ".zp-data>.disclosure{width:auto;padding:0;font-size:var(--t-xs);color:var(--zp-ink2);margin:var(--s-0) 0 0}" +
    ".zp-data-scroll{max-height:260px;overflow:auto}" +
    ".zp-tip{position:fixed;z-index:50;display:none;pointer-events:none;white-space:pre;background:var(--zp-tip-bg);color:var(--zp-tip-ink);" +
    "font:500 var(--t-xs)/1.45 var(--mono,monospace);padding:var(--s-2);border-radius:var(--r-sm);box-shadow:0 8px 24px -10px var(--zp-tip-shadow)}";
  (function inject() {
    if (typeof document === "undefined" || !document.head || document.getElementById("zp-css")) return;
    var st = document.createElement("style");
    st.id = "zp-css";
    st.textContent = CSS;
    document.head.appendChild(st);
  })();

  window.EktePerf = {
    Live: Live,
    section: section,
    wireSection: wireSection,
    chart: chart,
    niceAxis: niceAxis,
    // a page with its view in the URL keeps the report's data table sort
    // there: setTableState(EkteTable.filtersState(F)) (History)
    setTableState: function (st) { tableState = st; },
    CSS: CSS,
  };
})();

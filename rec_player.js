// The recordings' player (FR170, req 219): the pop-up that shows a recording's videos side by side — the install line on
// your computer left, the server's own screen right — each with its own bar to drag, a click on a video pauses / plays it.
// Used by recordings.html (the list of all recordings) and by flow.html (a click on a screen in the diagram: rec_flow.js).
//
// A recording (media/recordings/index.json, written by tools/record.py) has one or more PANES; each pane is one video with
// `offset` = the second, on the recording's own clock, at which that video starts (the server is switched on minutes after the
// install line was typed). "In step" keeps the panes on that one clock: drag one bar and the other shows the same moment.
// Nothing here changes a video: speed is the browser's playback speed, and says so.
(function () {
  "use strict";
  const BASE = "media/recordings/";
  const SPEEDS = [1, 2, 4, 8, 16];
  let index = null, loading = null, open = null;

  function el(tag, attrs, kids) {
    const e = document.createElement(tag);
    for (const k in attrs || {}) {
      if (k === "text") e.textContent = attrs[k];
      else if (k === "class") e.className = attrs[k];
      else if (k.startsWith("on")) e.addEventListener(k.slice(2), attrs[k]);
      else if (attrs[k] !== null && attrs[k] !== undefined) e.setAttribute(k, attrs[k]);
    }
    for (const c of kids || []) if (c) e.appendChild(typeof c === "string" ? document.createTextNode(c) : c);
    return e;
  }

  function clock(s) {
    s = Math.max(0, Math.round(s));
    const h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60), x = s % 60;
    return (h ? h + ":" + String(m).padStart(2, "0") : String(m)) + ":" + String(x).padStart(2, "0");
  }

  function load() {
    if (index) return Promise.resolve(index);
    if (!loading) {
      loading = fetch(BASE + "index.json", { cache: "no-store" })
        .then((r) => (r.ok ? r.json() : { recordings: [], missing: true }))
        .catch(() => ({ recordings: [], missing: true }))
        .then((d) => { index = d; index.recordings = index.recordings || []; return index; });
    }
    return loading;
  }

  function find(id) {
    return index ? index.recordings.find((r) => r.id === id) || null : null;
  }

  function url(rec, file) {
    return BASE + file + (rec.recorded ? "?v=" + encodeURIComponent(rec.recorded) : "");
  }

  function close(replaced) {   // replaced: another recording takes its place — the page is not told that the player closed
    if (!open) return;
    for (const p of open.panes) { try { p.video.pause(); } catch (e) { /* gone */ } }
    document.removeEventListener("keydown", open.onKey, true);
    open.root.remove();
    const cb = open.onClose;
    open = null;
    if (cb && replaced !== true) cb();
  }

  // ── one recording, opened ───────────────────────────────────────────────────────────────────────────────────────────────
  function show(id, opts) {
    opts = opts || {};
    return load().then(() => {
      const rec = find(id);
      if (!rec) return null;
      close(true);
      const st = { rec, panes: [], inStep: rec.panes.length > 1, speed: opts.speed || rec.speed || 8, master: 0, onClose: opts.onClose };
      const total = Math.max.apply(null, rec.panes.map((p) => (p.offset || 0) + p.seconds));
      st.total = total;

      const chapters = el("div", { class: "rec-chapters" });
      (rec.chapters || []).forEach((c) => {
        chapters.appendChild(el("button", {
          class: "rec-chapter" + (c.kind ? " rec-" + c.kind : ""), type: "button", "data-t": c.t,
          title: "jump to " + clock(c.t), onclick: () => seekClock(c.t, true),
        }, [el("span", { class: "rec-ct", text: clock(c.t) }), el("span", { text: c.text })]));
      });

      const paneBox = el("div", { class: "rec-panes rec-n" + rec.panes.length });
      rec.panes.forEach((p, i) => {
        const video = el("video", { class: "rec-video", preload: "metadata", playsinline: "", poster: p.poster ? url(rec, p.poster) : null });
        video.muted = true;
        video.src = url(rec, p.mp4);
        const veil = el("div", { class: "rec-veil", hidden: "" });
        const bar = el("input", { class: "rec-bar", type: "range", min: "0", max: String(p.seconds), step: "0.1", value: "0",
          "aria-label": "position in: " + p.label });
        const btn = el("button", { class: "rec-btn", type: "button", title: "play / pause", text: "▶" });
        const time = el("span", { class: "rec-time", text: "0:00 / " + clock(p.seconds) });
        const ticks = el("div", { class: "rec-ticks" });
        (rec.chapters || []).forEach((c) => {
          const t = c.t - (p.offset || 0);
          if (t >= 0 && t <= p.seconds) ticks.appendChild(el("i", { style: "left:" + (100 * t / p.seconds).toFixed(3) + "%", title: clock(c.t) + "  " + c.text }));
        });
        const pane = { p, i, video, veil, bar, btn, time, dragging: false };
        const toggle = () => { st.master = i; if (video.paused) play(pane); else pause(pane); };
        video.addEventListener("click", toggle);
        btn.addEventListener("click", toggle);
        bar.addEventListener("pointerdown", () => { pane.dragging = true; st.master = i; });
        bar.addEventListener("input", () => { st.master = i; seekPane(pane, parseFloat(bar.value), true); });
        const dragEnd = () => { pane.dragging = false; };
        bar.addEventListener("pointerup", dragEnd);
        bar.addEventListener("change", dragEnd);
        video.addEventListener("timeupdate", () => tick(pane));
        video.addEventListener("ended", () => { paint(pane); if (st.inStep) follow(pane); });
        video.addEventListener("play", () => paint(pane));
        video.addEventListener("pause", () => paint(pane));
        video.addEventListener("error", () => { veil.hidden = false; veil.textContent = "This video is not here (" + p.mp4 + "). Record it: ./dash record " + rec.id; });
        st.panes.push(pane);
        paneBox.appendChild(el("div", { class: "rec-pane" }, [
          el("div", { class: "rec-label" }, [el("b", { text: p.label }), p.note ? el("span", { text: "  " + p.note }) : null]),
          el("div", { class: "rec-screen" }, [video, veil]),
          el("div", { class: "rec-ctl" }, [btn, el("div", { class: "rec-barbox" }, [ticks, bar]), time]),
        ]));
      });

      const speedSel = el("select", { class: "rec-speed", title: "playback speed (the videos themselves are at the recording's own speed)" });
      SPEEDS.forEach((s) => speedSel.appendChild(el("option", { value: String(s), text: s + "×" })));
      speedSel.value = String(SPEEDS.includes(st.speed) ? st.speed : 8);
      st.speed = parseFloat(speedSel.value);
      speedSel.addEventListener("change", () => { st.speed = parseFloat(speedSel.value); st.panes.forEach((x) => { x.video.playbackRate = st.speed; }); });
      const stepBox = el("input", { type: "checkbox", id: "rec-instep" });
      stepBox.checked = st.inStep;
      stepBox.addEventListener("change", () => { st.inStep = stepBox.checked; if (st.inStep) follow(st.panes[st.master]); else st.panes.forEach((x) => { x.veil.hidden = true; }); });

      const facts = [];
      if (rec.recorded) facts.push("recorded " + rec.recorded.replace("T", " ").replace(/:\d\dZ$/, " UTC"));
      for (const k in rec.commits || {}) facts.push(k + " " + String(rec.commits[k]).slice(0, 7));
      // the recordings that go with this one (the app on the server this line installed, and back): one click away
      const go = opts.go || ((id) => show(id, { onClose: opts.onClose }));
      const others_ = (rec.with || []).map(find).filter(Boolean);
      const also = others_.length ? el("div", { class: "rec-also" }, [el("span", { text: "goes with it: " })].concat(
        others_.map((o) => el("button", { class: "rec-alsobtn", type: "button", text: "▶ " + o.title, onclick: () => go(o.id) })))) : null;
      const head = el("div", { class: "rec-head" }, [
        el("div", { class: "rec-title" }, [el("b", { text: rec.title }), rec.result && rec.result.text ? el("span", { class: "rec-result rec-" + (rec.result.ok ? "ok" : "bad"), text: rec.result.text }) : null]),
        rec.command ? el("code", { class: "rec-cmd", text: rec.command }) : null,
        el("div", { class: "rec-facts", text: facts.join("  ·  ") }),
        also,
        el("button", { class: "rec-close", type: "button", title: "close (Esc)", text: "×", onclick: close }),
      ]);
      const notes = el("div", { class: "rec-notes" });
      (rec.notes || []).forEach((n) => notes.appendChild(el("p", { text: n })));
      const tools = el("div", { class: "rec-tools" }, [
        el("label", {}, ["speed ", speedSel]),
        rec.panes.length > 1 ? el("label", { class: "rec-step", title: "both videos on the recording's one clock: drag one bar, the other shows the same moment" }, [stepBox, " in step"]) : null,
        el("span", { class: "rec-hint", text: "click a video to pause / play · drag its bar · Esc closes" }),
      ]);
      const card = el("div", { class: "rec-card", role: "dialog", "aria-modal": "true", "aria-label": rec.title }, [head, paneBox, tools, chapters, notes]);
      const root = el("div", { class: "rec-overlay", onclick: (e) => { if (e.target === root) close(); } }, [card]);
      st.root = root;
      st.onKey = (e) => {
        if (e.key === "Escape") { e.stopPropagation(); e.preventDefault(); close(); }
        else if (e.key === " " && !/^(INPUT|SELECT|BUTTON|TEXTAREA)$/.test(e.target.tagName)) {
          e.stopPropagation(); e.preventDefault();
          const m = st.panes[st.master]; if (m.video.paused) play(m); else pause(m);
        }
      };
      document.addEventListener("keydown", st.onKey, true);
      document.body.appendChild(root);
      open = st;
      st.panes.forEach((x) => { x.video.playbackRate = st.speed; });
      if (typeof opts.at === "number") seekClock(opts.at, false);
      if (opts.play !== false) play(st.panes[0]);
      return st;

      // ── the one clock ──
      function clockOf(pane) { return (pane.p.offset || 0) + pane.video.currentTime; }
      function others(pane) { return st.panes.filter((x) => x !== pane); }
      function place(pane, t) {   // put a pane at the clock's second t: before its start it waits, after its end it shows its last picture
        const local = t - (pane.p.offset || 0);
        if (local < 0) {
          if (!pane.video.paused) pane.video.pause();
          if (pane.video.currentTime !== 0) pane.video.currentTime = 0;
          pane.veil.hidden = false;
          pane.veil.textContent = pane.p.before || ("starts at " + clock(pane.p.offset || 0) + " of this recording");
          paint(pane);
          return "before";
        }
        pane.veil.hidden = true;
        if (local >= pane.p.seconds) {
          if (!pane.video.paused) pane.video.pause();
          pane.video.currentTime = Math.max(0, pane.p.seconds - 0.05);
          paint(pane);
          return "after";
        }
        if (Math.abs(pane.video.currentTime - local) > 0.6 * Math.max(1, st.speed / 4)) pane.video.currentTime = local;
        return "in";
      }
      function follow(pane) {   // the other panes at this pane's moment, playing when it plays
        const t = clockOf(pane);
        others(pane).forEach((o) => {
          const where = place(o, t);
          if (where === "in") {
            if (!pane.video.paused && !pane.video.ended && o.video.paused) o.video.play().catch(() => {});
            if (pane.video.paused && !o.video.paused) o.video.pause();
          }
        });
      }
      function play(pane) {
        pane.video.playbackRate = st.speed;
        if (pane.video.ended || pane.video.currentTime >= pane.p.seconds - 0.06) pane.video.currentTime = 0;
        pane.video.play().catch(() => {});
        if (st.inStep) others(pane).forEach((o) => { o.video.playbackRate = st.speed; });
        if (st.inStep) follow(pane);
      }
      function pause(pane) {
        pane.video.pause();
        if (st.inStep) others(pane).forEach((o) => o.video.pause());
      }
      function seekPane(pane, local, fromUser) {
        pane.video.currentTime = Math.min(Math.max(0, local), Math.max(0, pane.p.seconds - 0.05));
        pane.veil.hidden = true;
        paint(pane);
        if (st.inStep && fromUser) follow(pane);
      }
      function seekClock(t, fromUser) {   // a chapter: every pane to that moment (in step or not, a chapter is one moment)
        st.panes.forEach((x) => place(x, t));
        const m = st.panes.find((x) => t - (x.p.offset || 0) >= 0 && t - (x.p.offset || 0) < x.p.seconds) || st.panes[0];
        st.master = m.i;
        st.panes.forEach(paint);
        if (fromUser && m.video.paused) play(m);
      }
      function tick(pane) {
        paint(pane);
        if (!st.inStep) return;
        if (pane.i === st.master) {
          follow(pane);
          // the master ended (or is at its end) while another pane still has more: that one carries on as the master
          if (pane.video.ended) { const next = others(pane).find((o) => !o.video.paused); if (next) st.master = next.i; }
        } else if (st.panes[st.master].video.paused && !pane.video.paused) {
          // the master waits (before its start / at its end) and this pane plays: when the clock reaches the master's start, it joins
          const m = st.panes[st.master], t = clockOf(pane), local = t - (m.p.offset || 0);
          if (local >= 0 && local < m.p.seconds - 0.1 && !m.veil.hidden) { m.veil.hidden = true; m.video.currentTime = local; m.video.play().catch(() => {}); }
        }
        markChapter(clockOf(st.panes[st.master]));
      }
      function paint(pane) {
        const v = pane.video;
        if (!pane.dragging) pane.bar.value = String(v.currentTime);
        pane.bar.style.setProperty("--pos", (100 * v.currentTime / pane.p.seconds).toFixed(2) + "%");
        pane.time.textContent = clock(v.currentTime) + " / " + clock(pane.p.seconds);
        pane.btn.textContent = v.paused ? "▶" : "❚❚";
      }
      function markChapter(t) {
        let cur = null;
        chapters.querySelectorAll(".rec-chapter").forEach((b) => { if (parseFloat(b.getAttribute("data-t")) <= t + 0.05) cur = b; b.classList.remove("rec-now"); });
        if (cur) cur.classList.add("rec-now");
      }
    });
  }

  window.SPRec = { load, find, open: show, close, clock, url, BASE, isOpen: () => !!open };
})();

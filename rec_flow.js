// The recordings on the screens of the diagram (FR170, req 219): the laptop that is "Your computer" shows the install line's
// terminal as it was recorded, the laptop that is the server shows the server's own screen — small and moving; your phone
// (`myphone`, FR197) shows the app's recording. The pointer over a screen shows it larger; a click opens the player
// (rec_player.js) with both videos side by side.
//
// Which recording a view shows is the recording's own word (docs/recordings/scenarios.json → `show`, copied into
// media/recordings/index.json by tools/record.py):
//     "show": { "diagram": "setup-map", "when": { "method": ["usb"], "tor": ["off"] }, "screens": { "you": "host", "server": "server" } }
// `when` = the toggle values the recording is OF (as a node's `when`); of the recordings that have a pane for a box's screen and
// hold, the one that names the most toggles wins — per box (FR197: the laptops play the install, the phone the app). A view no
// recording is of shows no video: a screen never plays another route's install.
// flow.js knows none of this — its render() hands every icon's screen (a laptop's, a phone's) to SPRecFlow.screen() and draws on.
// The diagram's file is not touched: no recording is in docs/diagrams/*.json, and the pictures made from it
// (docs/gen_flow_svg.py) stay without (a recording is on this computer only, the pictures are in git).
(function () {
  "use strict";
  const R = window.SPRec;
  if (!R) return;
  const NS = "http://www.w3.org/2000/svg";
  let recs = null, asked = false, pop = null, press = null;

  function sv(tag, attrs, parent) {
    const e = document.createElementNS(NS, tag);
    for (const k in attrs) e.setAttribute(k, attrs[k]);
    if (parent) parent.appendChild(e);
    return e;
  }

  // the recording of this view, or null. FR177: when no recording matches exactly, one that differs ONLY in `tor` stands in
  // (the same install line but for --no-tor; its own title says so) — the CLI plays from the story's start either way, until
  // that view's own recording is made (./dash record; the exact match always wins).
  function pick(diagram, toggle, nodeId) {   // (nodeId: only a recording with a pane for that box's screen; none = any with screens)
    let best = null, bestN = -1, near = null, nearN = -1;
    for (const r of recs || []) {
      const s = r.show || {};
      if ((s.diagram || "setup-map") !== diagram || !s.screens || (nodeId != null && !s.screens[nodeId])) continue;
      const w = s.when || {}, keys = Object.keys(w), off = keys.filter((k) => !(w[k] || []).includes(toggle[k]));
      if (!off.length && keys.length > bestN) { best = r; bestN = keys.length; }
      else if (off.length === 1 && off[0] === "tor") {
        // FR198: where the Tor toggle reads n/a (the onion route: Tor IS the way in) a Tor recording stands in before an https one
        const rank = keys.length + (toggle.tor == null && (w.tor || []).includes("on") ? 0.5 : 0);
        if (rank > nearN) { near = r; nearN = rank; }
      }
    }
    return best || near;
  }

  function paneOf(rec, nodeId) {
    const key = rec && rec.show && rec.show.screens && rec.show.screens[nodeId];
    return key ? (rec.panes || []).find((p) => p.key === key) || null : null;
  }

  // called by flow.js for every device drawn as an icon with a screen: `g` = the group to draw in (under the icon's outline),
  // `rect` = [x, y, w, h] of the screen in the drawing's own units, `redraw` = flow.js's render (called once the index is read)
  function screen(g, nodeId, rect, diagram, toggle, redraw) {
    if (!recs) {
      if (!asked) { asked = true; R.load().then((ix) => { recs = ix.recordings || []; if (recs.length && redraw) redraw(); }); }
      return;
    }
    const rec = pick(diagram, toggle || {}, nodeId), pane = paneOf(rec, nodeId);
    if (!pane || !pane.gif) return;
    const [x, y, w, h] = rect;
    const grp = sv("g", { class: "recscreen", "data-rec": rec.id, "data-pane": pane.key }, g);
    sv("rect", { x, y, width: w, height: h, fill: "#000" }, grp);
    sv("image", { href: R.url(rec, pane.gif), x, y, width: w, height: h, preserveAspectRatio: "xMidYMid meet" }, grp);
    const s = Math.min(w, h) * 0.34, bx = x + w - s * 1.15, by = y + h - s * 1.15;   // ▶ in the corner: this screen can be watched (FR197: a phone's screen stands upright)
    sv("rect", { x: bx, y: by, width: s, height: s, rx: s * 0.2, class: "recplay-bg" }, grp);
    sv("path", { d: `M ${bx + s * 0.34} ${by + s * 0.24} L ${bx + s * 0.76} ${by + s * 0.5} L ${bx + s * 0.34} ${by + s * 0.76} Z`, class: "recplay" }, grp);
    sv("title", {}, grp).textContent = "Recorded: " + pane.label + " — " + rec.title + " (click to watch)";
    grp.style.cursor = "pointer";
  }

  // ── the pointer over a screen: the same preview, larger — a terminal's (the install line: its `cast`) drawn as text (FR193, cast_view.js:
  // sharp at any size; the GIF is 480 pixels wide), any other screen's (the server's, FR195) as its full-size video, as fast as the GIF ──
  let term = null;   // the playing terminal of the popup (paused while it is hidden)
  function hide() { if (pop) { pop.hidden = true; const v = pop.querySelector("video"); if (v && !v.paused) v.pause(); } if (term) term.pause(); }
  function hover(target, ev) {
    if (!target || R.isOpen()) { hide(); return; }
    const rec = (recs || []).find((r) => r.id === target.getAttribute("data-rec"));
    const pane = rec && (rec.panes || []).find((p) => p.key === target.getAttribute("data-pane"));
    if (!pane) { hide(); return; }
    if (!pop) {
      pop = document.createElement("div"); pop.id = "recpop"; pop.hidden = true;
      pop.appendChild(document.createElement("img"));
      const v = pop.appendChild(document.createElement("video"));
      v.muted = true; v.loop = true; v.playsInline = true; v.preload = "auto";
      pop.appendChild(document.createElement("div")).className = "rp-term";
      pop.appendChild(document.createElement("div")).className = "rp-cap";
      document.body.appendChild(pop);
      if (window.ResizeObserver) new ResizeObserver(place).observe(pop);
    }
    const key = rec.id + "/" + pane.key, img = pop.querySelector("img"), vid = pop.querySelector("video"), box = pop.querySelector(".rp-term");
    if (pop.getAttribute("data-key") !== key) {
      pop.setAttribute("data-key", key);
      if (term) { term.stop(); term = null; }
      const text = !!(pane.cast && window.SPCast), film = !text && !!pane.mp4;
      img.hidden = text || film; box.hidden = !text; vid.hidden = !film;
      if (!film) { vid.pause(); vid.removeAttribute("src"); vid.load(); }
      if (text) { img.removeAttribute("src"); term = window.SPCast.mount(box, R.url(rec, pane.cast), { speedup: pane.speedup, maxHeight: () => innerHeight - 110 }); }
      else if (film) {   // FR195: the video itself (1:1 pixels: sharp), as fast as the GIF was (the recording's `speedup`), round and round
        img.removeAttribute("src");
        if (pane.poster) vid.poster = R.url(rec, pane.poster);
        vid.src = R.url(rec, pane.mp4);
        const rate = Math.min(16, Math.max(1, pane.speedup || 1));   // (browsers play at most 16× as fast)
        vid.defaultPlaybackRate = rate; vid.playbackRate = rate;
        vid.onloadedmetadata = () => { vid.playbackRate = rate; };
      }
      else img.src = R.url(rec, pane.gif);
      const fast = film ? Math.min(16, pane.speedup || 1) : pane.speedup;   // (what this popup plays at: a video at most 16×)
      pop.querySelector(".rp-cap").textContent = pane.label + " — " + rec.title + (fast > 1 ? "  ·  this preview: " + Math.round(fast) + "× faster, " + R.clock(pane.seconds) + " in all" : "")
        + "  ·  click: watch it";
    }
    if (term) term.play();
    if (!vid.hidden && vid.paused) vid.play().catch(() => {});
    // FR171: the screen of "Your computer" opens over the LEFT half of the page, the server's over the RIGHT half (as the player puts
    // them side by side); your phone's (the app) over the LEFT half — the phone stands at the right, where it stays in sight (FR197, FR198);
    // a screen of any other box keeps the small popup next to the pointer
    const side = HALF[(target.closest(".node") || { getAttribute: () => null }).getAttribute("data-id")] || null;
    pop.classList.toggle("rp-half", !!side);
    pop.hidden = false;
    at = { x: ev.clientX, y: ev.clientY, side };
    place();
  }
  // where the popup goes; placed again whenever its size changes (FR197: a video is 300 × 150 until its first frame is known, a
  // terminal grows once its cast is read — placed by that first size, the popup hung off the window's bottom edge until the pointer moved)
  let at = null;
  function place() {
    if (!pop || pop.hidden || !at) return;
    const bw = pop.offsetWidth || 500, bh = pop.offsetHeight || 340, m = 14;
    let px = at.x + 18, py = at.y + 18;
    if (at.side) { px = at.side === "left" ? m : innerWidth / 2 + m / 2; py = (innerHeight - bh) / 2; }
    else {
      if (px + bw + m > innerWidth) px = at.x - bw - 18;
      if (py + bh + m > innerHeight) py = at.y - bh - 18;
    }
    pop.style.left = Math.max(m, px) + "px";
    pop.style.top = Math.max(m, py) + "px";
  }
  const HALF = { you: "left", server: "right", myphone: "left" };   // FR171 / FR198: which half of the page a box's screen opens over
  const hit = (ev) => (ev.target && ev.target.closest ? ev.target.closest(".recscreen") : null);
  document.addEventListener("pointermove", (ev) => hover(hit(ev), ev), true);
  document.addEventListener("pointerleave", hide, true);

  // ── a click on a screen: the player. flow.js redraws on a press (the screen's element is replaced, so no `click` event
  // comes): a press and a release at the same spot is the click; a drag stays what it is in the diagram (move / pan). ──
  window.addEventListener("pointerdown", (ev) => {
    const t = ev.button === 0 && !ev.ctrlKey && !ev.shiftKey ? hit(ev) : null;
    press = t ? { id: t.getAttribute("data-rec"), x: ev.clientX, y: ev.clientY, at: Date.now() } : null;
  }, true);
  window.addEventListener("pointerup", (ev) => {
    const p = press; press = null;
    if (!p || Math.hypot(ev.clientX - p.x, ev.clientY - p.y) > 5 || Date.now() - p.at > 700) return;
    hide();
    R.open(p.id, { play: true });
  }, true);

  window.SPRecFlow = { screen, pick, list: () => recs };
})();

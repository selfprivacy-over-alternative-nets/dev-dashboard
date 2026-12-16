// A recorded terminal (an asciicast v2 file: tools/rec_term.py's `<name>.cast`, dash's own `<run>.cli.cast`, req 221) drawn as TEXT
// (FR193): the hover popups of the CLI's recordings — the diagram's "Your computer" screen (rec_flow.js) and the matrix's ⌨ (app.js) —
// play it here instead of stretching the 480-pixel preview GIF: letters stay sharp at any size and on any screen. It plays as fast as
// the preview does (the recording's `speedup`), loops, and holds the last screen 2 s, as the GIF does.
//
// The terminal is the small part of a VT100 a recorded line uses (dash, the install chain, bash): printable text with wide characters,
// \r \n \b \t, colours and bold/dim/italic/underline/inverse (SGR, 16 / 256 / true colours), erase in line / display (K, J), cursor
// moves (A B C D G H f d), scrolling at the bottom; modes (h l) and OSC titles / links are read and left out. Colours: agg's
// "asciinema" theme — what tools/rec_render.py draws the videos with, so the popup looks like the video.
(function () {
  "use strict";
  const THEME = { bg: "#121314", fg: "#cccccc",
    pal: ["#000000", "#dd3c69", "#4ebf22", "#ddaf3c", "#26b0d7", "#b954e1", "#54e1b9", "#d9d9d9",
          "#4d4d4d", "#dd3c69", "#4ebf22", "#ddaf3c", "#26b0d7", "#b954e1", "#54e1b9", "#ffffff"] };
  const HOLD = 2;   // s: the last screen, as the GIF's last frame

  function color256(n) {
    if (n < 16) return THEME.pal[n];
    if (n < 232) { const v = [0, 95, 135, 175, 215, 255], i = n - 16; return rgb(v[Math.floor(i / 36)], v[Math.floor(i / 6) % 6], v[i % 6]); }
    const g = 8 + (n - 232) * 10; return rgb(g, g, g);
  }
  function rgb(r, g, b) { return "#" + [r, g, b].map((x) => Math.max(0, Math.min(255, x | 0)).toString(16).padStart(2, "0")).join(""); }

  // how many cells a character takes: 0 (combining marks, joiners, variation selectors), 2 (wide: East Asian, most emoji) or 1
  const ZERO = [[0x300, 0x36f], [0x483, 0x489], [0x591, 0x5bd], [0x610, 0x61a], [0x64b, 0x65f], [0x200b, 0x200f], [0x202a, 0x202e],
    [0x2060, 0x2064], [0x20d0, 0x20f0], [0xfe00, 0xfe0f], [0xfe20, 0xfe2f], [0xfeff, 0xfeff], [0x1f3fb, 0x1f3ff], [0xe0100, 0xe01ef]];
  const WIDE = [[0x1100, 0x115f], [0x231a, 0x231b], [0x2329, 0x232a], [0x23e9, 0x23ec], [0x23f0, 0x23f0], [0x23f3, 0x23f3], [0x25fd, 0x25fe],
    [0x2614, 0x2615], [0x2648, 0x2653], [0x267f, 0x267f], [0x2693, 0x2693], [0x26a1, 0x26a1], [0x26aa, 0x26ab], [0x26bd, 0x26be],
    [0x26c4, 0x26c5], [0x26ce, 0x26ce], [0x26d4, 0x26d4], [0x26ea, 0x26ea], [0x26f2, 0x26f3], [0x26f5, 0x26f5], [0x26fa, 0x26fa],
    [0x26fd, 0x26fd], [0x2705, 0x2705], [0x270a, 0x270b], [0x2728, 0x2728], [0x274c, 0x274c], [0x274e, 0x274e], [0x2753, 0x2755],
    [0x2757, 0x2757], [0x2795, 0x2797], [0x27b0, 0x27b0], [0x27bf, 0x27bf], [0x2b1b, 0x2b1c], [0x2b50, 0x2b50], [0x2b55, 0x2b55],
    [0x2e80, 0x303e], [0x3041, 0x33ff], [0x3400, 0x4dbf], [0x4e00, 0x9fff], [0xa000, 0xa4cf], [0xac00, 0xd7a3], [0xf900, 0xfaff],
    [0xfe30, 0xfe4f], [0xff00, 0xff60], [0xffe0, 0xffe6], [0x1f004, 0x1f004], [0x1f0cf, 0x1f0cf], [0x1f18e, 0x1f18e], [0x1f191, 0x1f19a],
    [0x1f300, 0x1f64f], [0x1f680, 0x1f6ff], [0x1f7e0, 0x1f7eb], [0x1f90c, 0x1f9ff], [0x1fa70, 0x1faff], [0x20000, 0x3fffd]];
  const inRanges = (c, R) => { let lo = 0, hi = R.length - 1;
    while (lo <= hi) { const m = (lo + hi) >> 1; if (c < R[m][0]) hi = m - 1; else if (c > R[m][1]) lo = m + 1; else return true; } return false; };
  const width = (c) => (c < 0x300 ? 1 : inRanges(c, ZERO) ? 0 : inRanges(c, WIDE) ? 2 : 1);

  // ── the terminal ──
  function Term(cols, rows) { this.cols = cols; this.rows = rows; this.reset(); }
  Term.prototype.blank = function () { return { ch: " ", a: "" }; };
  Term.prototype.line = function () { const l = []; for (let i = 0; i < this.cols; i++) l.push(this.blank()); return l; };
  Term.prototype.reset = function () {
    this.g = []; for (let i = 0; i < this.rows; i++) this.g.push(this.line());
    this.x = 0; this.y = 0; this.wrap = false; this.pen = {}; this.a = ""; this.st = 0; this.buf = ""; this.cursor = true;
  };
  Term.prototype.attr = function () {   // the pen as one key (the cells compare by it, the renderer reads it back)
    const p = this.pen; this.a = [p.fg || "", p.bg || "", p.b ? 1 : "", p.d ? 1 : "", p.i ? 1 : "", p.u ? 1 : "", p.v ? 1 : ""].join("|").replace(/\|+$/, "");
  };
  Term.prototype.scroll = function () { this.g.shift(); this.g.push(this.line()); };
  Term.prototype.lf = function () { if (this.y === this.rows - 1) this.scroll(); else this.y++; };
  Term.prototype.put = function (s) {
    const c = s.codePointAt(0), w = width(c);
    if (w === 0) {   // (it joins the character before it)
      let px = this.wrap ? this.x : Math.max(0, this.x - 1); if (px > 0 && this.g[this.y][px].ch === "") px--;
      this.g[this.y][px].ch += s; return;
    }
    if (this.wrap || this.x + w > this.cols) { this.x = 0; this.wrap = false; this.lf(); }
    const L = this.g[this.y];
    L[this.x] = { ch: s, a: this.a, w };
    if (w === 2 && this.x + 1 < this.cols) L[this.x + 1] = { ch: "", a: this.a };   // (the wide one's second half)
    if (this.x + w >= this.cols) { this.x = this.cols - 1; this.wrap = true; } else this.x += w;
  };
  Term.prototype.sgr = function (ps) {
    const p = this.pen; if (!ps.length) ps = [0];
    for (let i = 0; i < ps.length; i++) {
      const n = ps[i];
      if (n === 0) { for (const k in p) delete p[k]; }
      else if (n === 1) p.b = 1; else if (n === 2) p.d = 1; else if (n === 3) p.i = 1; else if (n === 4) p.u = 1; else if (n === 7) p.v = 1;
      else if (n === 22) { delete p.b; delete p.d; } else if (n === 23) delete p.i; else if (n === 24) delete p.u; else if (n === 27) delete p.v;
      else if (n >= 30 && n <= 37) p.fg = THEME.pal[n - 30]; else if (n >= 90 && n <= 97) p.fg = THEME.pal[n - 90 + 8]; else if (n === 39) delete p.fg;
      else if (n >= 40 && n <= 47) p.bg = THEME.pal[n - 40]; else if (n >= 100 && n <= 107) p.bg = THEME.pal[n - 100 + 8]; else if (n === 49) delete p.bg;
      else if (n === 38 || n === 48) {
        const k = n === 38 ? "fg" : "bg";
        if (ps[i + 1] === 5) { p[k] = color256(ps[i + 2] || 0); i += 2; }
        else if (ps[i + 1] === 2) { p[k] = rgb(ps[i + 2] || 0, ps[i + 3] || 0, ps[i + 4] || 0); i += 4; }
      }
    }
    this.attr();
  };
  Term.prototype.csi = function (body) {
    const fin = body[body.length - 1], priv = /^[?>=]/.test(body), raw = body.slice(priv ? 1 : 0, -1);
    const ps = raw === "" ? [] : raw.split(/[;:]/).map((v) => (v === "" ? 0 : parseInt(v, 10) || 0)), n = Math.max(1, ps[0] || 0);
    if (priv) { if (body === "?25l") this.cursor = false; else if (body === "?25h") this.cursor = true; return; }
    const clr = (y, x0, x1) => { for (let x = Math.max(0, x0); x < Math.min(this.cols, x1); x++) this.g[y][x] = { ch: " ", a: this.pen.bg ? this.a : "" }; };
    switch (fin) {
      case "m": this.sgr(ps); break;
      case "K": { const m = ps[0] || 0; if (m === 0) clr(this.y, this.x, this.cols); else if (m === 1) clr(this.y, 0, this.x + 1); else clr(this.y, 0, this.cols); break; }
      case "J": { const m = ps[0] || 0;
        if (m === 0) { clr(this.y, this.x, this.cols); for (let y = this.y + 1; y < this.rows; y++) clr(y, 0, this.cols); }
        else if (m === 1) { clr(this.y, 0, this.x + 1); for (let y = 0; y < this.y; y++) clr(y, 0, this.cols); }
        else for (let y = 0; y < this.rows; y++) clr(y, 0, this.cols);
        break; }
      case "A": this.y = Math.max(0, this.y - n); this.wrap = false; break;
      case "B": this.y = Math.min(this.rows - 1, this.y + n); this.wrap = false; break;
      case "C": this.x = Math.min(this.cols - 1, this.x + n); this.wrap = false; break;
      case "D": this.x = Math.max(0, this.x - n); this.wrap = false; break;
      case "G": this.x = Math.min(this.cols - 1, n - 1); this.wrap = false; break;
      case "d": this.y = Math.min(this.rows - 1, n - 1); this.wrap = false; break;
      case "H": case "f": this.y = Math.min(this.rows - 1, Math.max(1, ps[0] || 1) - 1); this.x = Math.min(this.cols - 1, Math.max(1, ps[1] || 1) - 1); this.wrap = false; break;
      default: break;   // (anything else a recorded line never needs)
    }
  };
  Term.prototype.write = function (s) {
    for (const ch of s) {   // (by code point: a wide or astral character is one)
      if (this.st === 1) {   // after ESC
        if (ch === "[") { this.st = 2; this.buf = ""; } else if (ch === "]") { this.st = 3; this.buf = ""; } else this.st = 0;   // (ESC x: left out)
        continue;
      }
      if (this.st === 2) { this.buf += ch; if (ch >= "@" && ch <= "~") { this.st = 0; this.csi(this.buf); } continue; }
      if (this.st === 3) {   // OSC: up to BEL or ESC \
        if (ch === "\x07") this.st = 0; else if (ch === "\x1b") this.st = 4; continue;
      }
      if (this.st === 4) { this.st = ch === "\\" ? 0 : 3; continue; }
      const c = ch.codePointAt(0);
      if (c === 0x1b) { this.st = 1; continue; }
      if (ch === "\r") { this.x = 0; this.wrap = false; continue; }
      if (ch === "\n" || c === 0x0b || c === 0x0c) { this.lf(); this.wrap = false; continue; }
      if (ch === "\b") { if (this.wrap) this.wrap = false; else this.x = Math.max(0, this.x - 1); continue; }
      if (ch === "\t") { this.x = Math.min(this.cols - 1, (Math.floor(this.x / 8) + 1) * 8); continue; }
      if (c < 0x20 || c === 0x7f) continue;   // (BEL and the other controls: nothing to draw)
      this.put(ch);
    }
  };
  Term.prototype.text = function () {   // the screen as plain text (the tests read it)
    return this.g.map((L) => L.map((c) => c.ch).join("").replace(/\s+$/, "")).join("\n").replace(/\n+$/, "");
  };

  const esc = (s) => s.replace(/[&<>]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;" }[c]));
  function style(a, cursor) {
    const [fg0, bg0, b, d, i, u, v] = a ? a.split("|") : [];
    let fg = fg0 || THEME.fg, bg = bg0 || "";
    if (v) { const t = fg; fg = bg || THEME.bg; bg = t; }
    if (cursor) { const t = fg; fg = bg || THEME.bg; bg = t; }
    return (fg !== THEME.fg ? `color:${fg};` : "") + (bg ? `background:${bg};` : "") + (b ? "font-weight:700;" : "") + (d ? "opacity:.6;" : "")
      + (i ? "font-style:italic;" : "") + (u ? "text-decoration:underline;" : "");
  }
  Term.prototype.html = function () {
    const out = [];
    for (let y = 0; y < this.rows; y++) {
      const L = this.g[y]; let run = "", cur = null, s = "";
      const flush = () => { if (run) s += cur ? `<span style="${cur}">${esc(run)}</span>` : esc(run); run = ""; };
      for (let x = 0; x < this.cols; x++) {
        const c = L[x]; if (c.ch === "") continue;   // (the second half of a wide one)
        const st = style(c.a, this.cursor && y === this.y && x === this.x) || null;
        if (st !== cur) { flush(); cur = st; }
        run += c.ch;
      }
      flush(); out.push(s);
    }
    return out.join("\n");
  };

  // ── the file ──
  const CACHE = new Map();
  function load(url) {
    if (!CACHE.has(url)) CACHE.set(url, fetch(url, { cache: "no-store" }).then((r) => { if (!r.ok) throw new Error(url + ": HTTP " + r.status); return r.text(); }).then((txt) => {
      const lines = txt.split("\n"), h = JSON.parse(lines[0]), ev = [];
      for (let i = 1; i < lines.length; i++) { if (!lines[i]) continue;
        try { const e = JSON.parse(lines[i]); if (e[1] === "o") ev.push([+e[0], String(e[2])]); } catch (_) { /* a cut last line */ } }
      return { cols: h.width || 80, rows: h.height || 24, title: h.title || "", ev, end: ev.length ? ev[ev.length - 1][0] : 0 };
    }));
    return CACHE.get(url);
  }

  // the character's width / the font size, for this font (measured once)
  let CW = 0;
  const FONT = 'ui-monospace, "DejaVu Sans Mono", SFMono-Regular, Menlo, Consolas, monospace';
  function charWidth() {
    if (!CW) { const cv = document.createElement("canvas").getContext("2d"); cv.font = `100px ${FONT}`; CW = (cv.measureText("M".repeat(50)).width / 50) / 100 || 0.6; }
    return CW;
  }

  // mount(host, url, {speedup, maxHeight}) → { pause(), play(), stop(), ready (a promise) }: the recording, sped up, in `host` — its width sets
  // the size, unless the whole screen would then be taller than maxHeight() pixels
  function mount(host, url, opt) {
    opt = opt || {};
    const speed = Math.max(1, +opt.speedup || 1);
    const box = document.createElement("div"); box.className = "castview";
    box.style.cssText = `background:${THEME.bg};color:${THEME.fg};border-radius:3px;overflow:hidden;line-height:0`;
    const pre = document.createElement("pre");
    pre.style.cssText = `margin:0;padding:.4em .5em;font-family:${FONT};line-height:1.3;white-space:pre;color:${THEME.fg};font-variant-ligatures:none`;
    box.appendChild(pre); host.appendChild(box);
    let term = null, cast = null, i = 0, t = 0, last = 0, raf = 0, playing = true, stopped = false, fw = 0, fh = 0;
    const size = () => {   // the font so the terminal's width (and its padding, 1 em) fills the host's — or its height (+ 0.8 em) the room there is
      const w = host.clientWidth, H = opt.maxHeight ? opt.maxHeight() : Infinity; if (!w || (w === fw && H === fh) || !cast) return; fw = w; fh = H;
      pre.style.fontSize = (Math.min(w / (cast.cols * charWidth() + 1), H / (cast.rows * 1.3 + 0.8)) - 0.01).toFixed(3) + "px";
    };
    const draw = () => { size(); pre.innerHTML = term.html(); };
    const tick = (now) => {
      if (stopped || !playing) return;
      t += Math.min(0.25, (now - (last || now)) / 1000); last = now;   // (a long pause of the page: not a jump)
      if (t > cast.end / speed + HOLD) { term.reset(); i = 0; t = 0; }
      const ct = t * speed; let changed = false;
      while (i < cast.ev.length && cast.ev[i][0] <= ct) { term.write(cast.ev[i][1]); i++; changed = true; }
      if (changed) draw(); else size();
      raf = requestAnimationFrame(tick);
    };
    const ready = load(url).then((c) => {
      if (stopped) return;
      cast = c; term = new Term(c.cols, c.rows); draw();
      if (playing) { last = 0; raf = requestAnimationFrame(tick); }
    }).catch((e) => { pre.textContent = "(the recording could not be read: " + e.message + ")"; });
    return {
      ready, box,
      pause() { playing = false; cancelAnimationFrame(raf); },
      play() { if (stopped || playing) return; playing = true; last = 0; if (cast) raf = requestAnimationFrame(tick); },
      stop() { stopped = true; cancelAnimationFrame(raf); box.remove(); },
    };
  }

  window.SPCast = { load, mount, Term, THEME };
})();

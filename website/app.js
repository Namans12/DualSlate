const $ = (s) => document.querySelector(s);
const $$ = (s) => [...document.querySelectorAll(s)];
const root = document.documentElement;
/* The visitor's system. Large Android tablets ask for desktop pages and then only say Linux,
   and iPads say Macintosh, so the touch screen settles both. */
const agent = navigator.userAgent, touchscreen = navigator.maxTouchPoints > 1;
const os = /Windows/.test(agent) ? 'win'
  : /Android|SamsungBrowser/.test(agent) || (/Linux/.test(agent) && touchscreen) ? 'android'
  : /Macintosh/.test(agent) && !touchscreen ? 'mac' : '';
root.classList.add('js');
root.dataset.os = os; // the demo laptop borrows the visitor's own window buttons

/* ---------- Demo: windows ----------
   The picture has one live layer (#desk) that shows through both screens. Positions are in
   centimetres of that scene. A window always sits in one of six snap zones and never at a
   free position, so it can't get lost past the edge of a screen. */
const TALL = os === 'mac' ? 14.8 : 15.5; // leaves the same gap above the dock or the taskbar as at the sides
const ZONES = [
  [9.43, 2.1, 14.37, TALL], [9.43, 2.1, 29.24, TALL], [24.3, 2.1, 14.37, TALL],        // laptop: left, full, right
  [44.5, 3.37, 14.95, 18.62], [44.5, 3.37, 30.4, 18.62], [59.95, 3.37, 14.95, 18.62],  // tablet: left, full, right
];
const SMALL = [[25.5, 9.35, 13.17, 10.65], [44.5, 9.35, 14.95, 12.64]]; // phones: one zone on each screen
const HALVES = [0, 2, 3, 5];
const GAP = 41.58; // the middle of the space between the screens
const compact = matchMedia('(max-aspect-ratio:1/1)');
const calm = matchMedia('(prefers-reduced-motion:reduce)');
const hero = $('#main'), stage = $('#stage'), snap = $('.snap');
const wins = ['sketch', 'notes'].map((id) => ({
  id, name: $(`#${id} b`).textContent, el: $('#' + id), bar: $(`#${id} .bar`), icon: $(`[data-open=${id}]`), z: 0, half: 0,
}));
let running = true, held = null, touched = false;

const say = (text) => { $('#status').textContent = text; };
const box = (z) => compact.matches ? SMALL[+(z > 2)] : ZONES[z];
const setBox = (el, b) => ['--x', '--y', '--w', '--h'].forEach((p, i) => el.style.setProperty(p, b[i]));
const free = (w, z) => wins.every((o) => o === w || o.el.hidden || o.z !== z);
const wired = () => $('[name=link]:checked').value === 'usb';

function glide(w) {
  w.el.classList.add('glide');
  clearTimeout(w.timer);
  w.timer = setTimeout(() => w.el.classList.remove('glide'), 450);
}
function raise(w) {
  for (const o of wins) o.el.classList.toggle('front', o === w);
}
function put(w, z) {
  const crossed = (w.z > 2) !== (z > 2);
  w.z = z;
  if (z % 3 !== 1) w.half = z; // where Restore goes back to
  glide(w);
  setBox(w.el, box(z));
  w.el.style.translate = w.el.style.scale = '';
  w.el.classList.toggle('there', z > 2);
  $(`#${w.id} .send`).setAttribute('aria-label', `Move ${w.name} to the ${z > 2 ? 'laptop' : 'tablet'}`);
  return crossed;
}
/* Moves a window. If the zone is taken, the two windows trade places. */
function move(w, z) {
  if (!running && z > 2) z -= 3;
  touched = true;
  const from = w.z;
  const other = wins.find((o) => o !== w && !o.el.hidden && o.z === z);
  if (other && from !== z) put(other, from);
  if (!put(w, z)) return;
  signal(z > 2);
  say(z < 3 ? `${w.name} is back on the laptop.` : w.id === 'sketch' ? 'Now draw on it.' : 'Your notes are on the second screen.');
}
function show(w) {
  if (w.el.hidden) {
    if (w.closed) w.z = w.half = 0;
    const z = [w.z, 0, 2, 5, 3].find((n) => free(w, n) && (running || n < 3)) ?? 0;
    w.closed = false;
    put(w, z);
    w.el.hidden = false;
  }
  w.icon.classList.add('open');
  raise(w);
}
function hide(w, close) {
  glide(w);
  w.closed = close;
  w.el.hidden = true;
  if (!close) { // shrink towards its icon
    const a = w.el.getBoundingClientRect(), b = w.icon.getBoundingClientRect();
    w.el.style.translate = `${b.x + b.width / 2 - a.x - a.width / 2}px ${b.y + b.height / 2 - a.y - a.height / 2}px`;
    w.el.style.scale = '.1';
  }
  w.icon.classList.toggle('open', !close);
  const next = wins.find((o) => !o.el.hidden);
  if (next) raise(next);
  w.icon.focus({ preventScroll: true });
  say(close ? `${w.name} is closed. Its icon in the dock opens it again.` : `${w.name} is in the dock.`);
}
const full = (w) => move(w, w.z % 3 === 1 ? w.half : w.z < 3 ? 1 : 4);

/* Dragging. The zone under the pointer lights up, and letting go in any way lands there. */
function zoneAt(e) {
  const r = stage.getBoundingClientRect();
  let x = (e.clientX - r.left) / r.width * 83;
  if (!running) x = Math.min(x, GAP - 1);
  const tablet = x > GAP;
  if (compact.matches) return tablet ? 5 : 0;
  const part = tablet ? (x - 44) / 31.4 : (x - 8.93) / 30.24;
  return tablet * 3 + (part < .36 ? 0 : part > .64 ? 2 : 1);
}
function drop(cancel) {
  if (!held) return;
  const { w, z, on } = held;
  held = null;
  hero.classList.remove('held');
  snap.classList.remove('on');
  if (on) move(w, cancel === true ? w.z : z);
}
function drag(e) {
  if (!held || e.pointerId !== held.id) return;
  if (!e.buttons) return drop(); // the release never reached the page
  const dx = e.clientX - held.x, dy = e.clientY - held.y;
  if (!held.on) {
    if (Math.hypot(dx, dy) < 5) return;
    held.on = true;
    hero.classList.add('held');
    held.w.el.classList.remove('glide');
    if (held.w.z % 3 === 1 && !compact.matches) { // a full window shrinks under the pointer
      const [x, y, w, h] = box(held.w.z), r = stage.getBoundingClientRect(), p = (held.x - r.left) / r.width * 83;
      setBox(held.w.el, [p - (p - x) / w * 14.5, y, 14.5, h]);
    }
  }
  held.w.el.style.translate = `${dx}px ${dy}px`;
  held.z = zoneAt(e);
  setBox(snap, box(held.z));
  snap.classList.add('on');
}
for (const w of wins) {
  setBox(w.el, box(w.z));
  w.el.addEventListener('pointerdown', () => raise(w));
  w.el.addEventListener('focusin', () => raise(w));
  w.bar.addEventListener('pointerdown', (e) => {
    if (e.button || e.target.closest('button')) return;
    drop();
    w.bar.setPointerCapture(e.pointerId);
    held = { w, id: e.pointerId, x: e.clientX, y: e.clientY, z: w.z };
  });
  w.bar.addEventListener('pointermove', drag);
  for (const type of ['pointerup', 'pointercancel', 'lostpointercapture']) w.bar.addEventListener(type, () => drop());
  w.bar.addEventListener('dblclick', (e) => { if (!e.target.closest('button') && !compact.matches) full(w); });
  w.bar.addEventListener('keydown', (e) => {
    if (e.target !== w.bar || !/^Arrow/.test(e.key)) return;
    e.preventDefault();
    const at = HALVES.indexOf(w.half), step = e.key === 'ArrowRight' ? 1 : -1;
    if (e.key === 'ArrowUp') return compact.matches || move(w, w.z < 3 ? 1 : 4);
    if (e.key === 'ArrowDown') return move(w, w.half);
    move(w, compact.matches ? (step > 0 ? 5 : 0) : HALVES[Math.max(0, Math.min(running ? 3 : 1, at + step))]);
  });
  const on = (part, fn) => $(`#${w.id} ${part}`).addEventListener('click', fn);
  on('.x', () => hide(w, true));
  on('.m', () => hide(w, false));
  on('.f', () => full(w));
  on('.send', () => {
    if (!running) power(true);
    move(w, w.z < 3 ? (free(w, 5) ? 5 : 3) : (free(w, 0) ? 0 : 2));
  });
  w.icon.addEventListener('click', () => { touched = true; show(w); });
}
addEventListener('blur', () => drop());
addEventListener('keydown', (e) => { if (e.key === 'Escape') drop(true); });
compact.addEventListener('change', () => { drop(true); for (const w of wins) setBox(w.el, box(w.z)); });
show(wins[0]);

/* Stop and Start, USB-C and Wi-Fi */
function power(on) {
  drop(true);
  running = on;
  hero.classList.toggle('off', !on);
  $('#power').textContent = on ? 'Stop' : 'Start';
  for (const w of wins) {
    if (!on) {
      w.back = w.z > 2 ? w.z : -1;
      if (w.z > 2) put(w, [w.z - 3, 0, 2].find((n) => free(w, n)));
    } else if (w.back > 2 && !w.closed) put(w, w.back);
  }
  if (on) signal(true);
  say(on ? connected() : 'Stopped. Everything is back on the laptop.');
}
const connected = () => wired() ? 'Connected over USB\u2011C.' : 'Connected over Wi\u2011Fi. No cable needed.';
$('#power').addEventListener('click', () => { touched = true; power(!running); });
for (const r of $$('[name=link]')) r.addEventListener('change', () => {
  hero.dataset.link = r.value;
  touched = true;
  if (!running) return power(true);
  signal(true);
  say(connected());
});

/* ---------- Demo: the word ----------
   Each letter gets heavier near the pointer. When something crosses between the screens, a
   light runs down the cable and the same wave passes through the letters. */
const letters = $$('.word i').map((el) => ({ el, w: 500 }));
const mouse = { x: -1e4, y: -1e4 };
let wave = null, last = 0;
function tick(now) {
  const k = 83 / stage.clientWidth, ease = 1 - Math.exp(-Math.min(50, now - last || 16) / 75);
  last = now;
  let busy = !!wave;
  const goals = letters.map(({ el }, i) => {
    const b = el.getBoundingClientRect();
    const dx = (b.x + b.width / 2 - mouse.x) * k, dy = (b.y + b.height / 2 - mouse.y) * k;
    let goal = 500 + 340 * Math.exp(-(dx * dx + dy * dy) / 20);
    if (wave) {
      const t = (now - wave.start) / 1000 - .2 - (wave.out ? i : 8 - i) * .085;
      goal += 260 * Math.exp(-t * t / .02);
    }
    return goal;
  });
  letters.forEach((l, i) => {
    l.w += (goals[i] - l.w) * ease;
    if (Math.abs(goals[i] - l.w) > 1) busy = true;
    l.el.style.fontWeight = Math.min(900, l.w).toFixed(1);
  });
  if (wave && now - wave.start > 1500) wave = null;
  if (busy) requestAnimationFrame(tick); else last = 0;
}
function wake() { if (!last && !calm.matches) { last = performance.now(); requestAnimationFrame(tick); } }
function signal(out) {
  if (calm.matches) return;
  wave = { start: performance.now(), out };
  wake();
  if (wired()) {
    for (const s of $$('#pulse use')) {
      const mid = getComputedStyle(s).getPropertyValue('--l') / 2, ends = [mid + 8, mid - 108]; // keeps the four centred
      s.animate({ strokeDashoffset: out ? ends : ends.reverse() }, { duration: 1150, easing: 'cubic-bezier(.45,.05,.35,1)' });
    }
  } else {
    const arcs = $$('.waves path');
    (out ? arcs : arcs.reverse()).forEach((a, i) => a.animate({ opacity: [1, .15, 1] }, { duration: 620, delay: i * 130 }));
  }
}
const fit = $('.fit');
fit.addEventListener('pointermove', (e) => { mouse.x = e.clientX; mouse.y = e.clientY; wake(); });
for (const type of ['pointerleave', 'pointercancel']) fit.addEventListener(type, () => { mouse.x = -1e4; wake(); });
fit.addEventListener('pointerup', (e) => { if (e.pointerType === 'touch') { mouse.x = -1e4; wake(); } });

/* Once the page has settled, show that the window can be picked up. */
let heroSeen = true;
new IntersectionObserver(([e]) => { heroSeen = e.isIntersecting; }).observe(stage);
setTimeout(() => {
  if (touched || calm.matches) return;
  signal(true);
  wins[0].el.animate({ translate: ['0 0', '14px 0', '0 0'] }, { duration: 1000, delay: 250, easing: 'ease-in-out' });
}, 2600);
setInterval(() => { if (heroSeen && !document.hidden && running && !held) signal(true); }, 9000);

/* ---------- Demo: drawing ----------
   Points are in centimetres from the middle of the paper, so a resized window keeps the drawing. */
const paper = $('#paper'), ink = paper.getContext('2d');
let stroke = null, strokes = [];
/* The first drawing is 7.2 cm tall. In a small window it shrinks to fit above the pens. */
const pens = $('.tools');
const pxPerCm = () => { const cm = stage.clientWidth / 83; return Math.max(cm / 2, Math.min(cm, pens.offsetTop * .88 / 7.2)); };
const lift = () => (paper.clientHeight - pens.offsetTop) / 2 / pxPerCm() - .35;
function segment(s, i) {
  const a = s.p[Math.max(0, i - 2)], b = s.p[Math.max(0, i - 1)], c = s.p[i];
  ink.strokeStyle = s.c;
  ink.lineWidth = .14 + b[2] * .32;
  ink.beginPath();
  ink.moveTo((a[0] + b[0]) / 2, (a[1] + b[1]) / 2);
  ink.quadraticCurveTo(b[0], b[1], (b[0] + c[0]) / 2, (b[1] + c[1]) / 2);
  if (i === s.p.length - 1) ink.lineTo(c[0], c[1]);
  ink.stroke();
}
function paint() {
  const d = devicePixelRatio || 1, k = pxPerCm() * d;
  paper.width = paper.clientWidth * d;
  paper.height = paper.clientHeight * d;
  ink.setTransform(k, 0, 0, k, paper.width / 2, paper.height / 2 - lift() * k);
  ink.lineCap = ink.lineJoin = 'round';
  for (const s of strokes) s.p.forEach((_, i) => segment(s, i));
}
function add(e) {
  const r = paper.getBoundingClientRect(), k = pxPerCm();
  stroke.p.push([(e.clientX - r.left - r.width / 2) / k, (e.clientY - r.top - r.height / 2) / k + lift(), e.pressure || .5]);
  segment(stroke, stroke.p.length - 1);
}
paper.addEventListener('pointerdown', (e) => {
  if (e.button) return;
  touched = true;
  paper.setPointerCapture(e.pointerId);
  stroke = { c: $('[name=pen]:checked').value, p: [], id: e.pointerId };
  strokes.push(stroke);
  add(e);
});
paper.addEventListener('pointermove', (e) => {
  if (!stroke || e.pointerId !== stroke.id) return;
  if (!e.buttons) { stroke = null; return; }
  const all = e.getCoalescedEvents?.() ?? [];
  for (const p of all.length ? all : [e]) add(p);
});
for (const type of ['pointerup', 'pointercancel', 'lostpointercapture']) paper.addEventListener(type, () => {
  if (stroke && wins[0].z > 2) say('On a real tablet, use your finger or the S Pen.');
  stroke = null;
});
paper.addEventListener('click', () => {}); // or Chrome gives a touch near the title bar to the bar
$('#clear').addEventListener('click', () => { strokes = []; paint(); });

/* A sunrise to start with, drawn a little unevenly like a person would. */
{
  const line = (c, n, f) => strokes.push({ c, p: Array.from({ length: n + 1 }, (_, i) => {
    const [x, y] = f(i / n);
    return [x + Math.sin(i * 1.9 + strokes.length) * .035, y + Math.sin(i * 1.3 + strokes.length * 2) * .045, .5 + Math.sin(i * .7) * .12];
  }) });
  const [violet, amber, teal] = $$('[name=pen]').map((r) => r.value);
  line(amber, 26, (t) => [-2.5 * Math.cos(t * Math.PI), .6 - 2.5 * Math.sin(t * Math.PI)]);
  for (let i = 0; i < 7; i++) {
    const a = Math.PI * (.08 + i * .14);
    line(amber, 4, (t) => [-(3.3 + t * 1.25) * Math.cos(a), .6 - (3.3 + t * 1.25) * Math.sin(a)]);
  }
  line(violet, 22, (t) => [-5.4 + t * 10.8, .75 - Math.sin(t * Math.PI) * .3]);
  line(teal, 16, (t) => [-3.3 + t * 5.4, 2 + Math.sin(t * 12) * .16]);
  line(teal, 14, (t) => [-1.5 + t * 4.4, 3.1 + Math.sin(t * 10) * .16]);
}
new ResizeObserver(paint).observe(paper);

/* ---------- Scroll motion ---------- */
for (const el of $$('[data-i]')) el.style.setProperty('--i', el.dataset.i);
$$('.cols tr').forEach((tr, row) => [...tr.children].forEach((cell, col) => {
  cell.style.setProperty('--row', row);
  cell.style.setProperty('--col', col);
  if (col === { win: 1, mac: 2 }[os]) cell.classList.add('mine');
}));
const seen = new IntersectionObserver((entries) => {
  for (const e of entries) if (e.isIntersecting) { e.target.classList.add('in'); seen.unobserve(e.target); }
}, { threshold: .15, rootMargin: '0px 0px -8% 0px' });
for (const el of $$('.r,.cols,.panel')) seen.observe(el);
new IntersectionObserver(([e]) => $('.upward').classList.toggle('show', e.isIntersecting)).observe($('#end'));

/* ---------- Setup tabs ---------- */
const tabs = [$('#tab-win'), $('#tab-mac')];
const panelOf = (t) => $('#' + t.getAttribute('aria-controls'));
function choose(tab, replay) {
  for (const t of tabs) {
    const on = t === tab;
    t.setAttribute('aria-selected', on);
    t.tabIndex = on ? 0 : -1;
    panelOf(t).hidden = !on;
  }
  if (!replay) return;
  const panel = panelOf(tab);
  panel.classList.remove('in');
  void panel.offsetWidth; // play the steps again
  panel.classList.add('in');
}
$('.tabs').hidden = false;
tabs.forEach((t, i) => {
  panelOf(t).setAttribute('role', 'tabpanel');
  t.addEventListener('click', () => choose(t, true));
  t.addEventListener('keydown', (e) => { if (/^Arrow(Left|Right)$/.test(e.key)) { choose(tabs[1 - i], true); tabs[1 - i].focus(); } });
});
choose(tabs[+(os === 'mac')]);

/* A link to a question opens it. */
const openTarget = () => { const d = location.hash && document.getElementById(location.hash.slice(1)); if (d?.tagName === 'DETAILS') d.open = true; };
addEventListener('hashchange', openTarget);
for (const a of $$('a[href="#usb-debugging"]')) a.addEventListener('click', () => { $('#usb-debugging').open = true; });
openTarget();

$('#copy').addEventListener('click', async (e) => {
  const b = e.currentTarget;
  try {
    await navigator.clipboard.writeText($('#clone').textContent);
    b.textContent = 'Copied';
  } catch {
    getSelection().selectAllChildren($('#clone'));
    b.textContent = 'Selected';
  }
  setTimeout(() => { b.textContent = 'Copy'; }, 2000);
});

/* ---------- Downloads ----------
   The links in the HTML always work. This swaps in the newest package of each kind,
   so a new GitHub release shows up here without redeploying the site. */
const REPO = 'Namans12/DualSlate';
const mine = { win: ['exe', 'Download for Windows', 'Your PC'], mac: ['dmg', 'Download for Mac', 'Your Mac'], android: ['apk', 'Download for Android', 'Your device'] }[os];
function pointCta() {
  if (!mine) return;
  $('#cta').href = $(`[data-pack=${mine[0]}]`).href;
  $('#cta').textContent = mine[1];
}
if (mine) {
  const card = $(`.packs [data-os=${os}]`);
  card.classList.add('mine');
  if (os === 'android') $('.packs').prepend(card); // on a phone the cards are stacked, so it comes first
  $$('.packs article').forEach((a, i) => a.style.setProperty('--i', i));
  for (const el of [card.querySelector('h3'), $('.cols thead .mine')]) {
    const tag = document.createElement('small');
    tag.className = 'you';
    tag.textContent = mine[2];
    el?.append(' ', tag);
  }
}
pointCta();

async function refreshDownloads() {
  let list = JSON.parse(sessionStorage.getItem('releases') || 'null');
  if (!list) {
    const res = await fetch(`https://api.github.com/repos/${REPO}/releases?per_page=15`);
    if (!res.ok) return;
    list = (await res.json()).filter((r) => !r.draft && !r.prerelease).map((r) => ({
      tag: r.tag_name, files: r.assets.map((a) => ({ name: a.name, size: a.size, url: a.browser_download_url })),
    }));
    sessionStorage.setItem('releases', JSON.stringify(list));
  }
  for (const ext of ['exe', 'dmg', 'apk']) {
    const rel = list.find((r) => r.files.some((f) => f.name.endsWith('.' + ext)));
    const file = rel?.files.find((f) => f.name.endsWith('.' + ext));
    if (!file?.url.startsWith(`https://github.com/${REPO}/releases/download/`)) continue;
    $(`[data-pack=${ext}]`).href = file.url;
    $(`[data-meta=${ext}]`).textContent = `Version ${rel.tag.replace(/^v/, '')}, ${(file.size / 1e6).toFixed(1)} MB`;
    if (ext === 'dmg') $('#mac-note').hidden = file.name.startsWith('DualSlate');
  }
  pointCta();
}
refreshDownloads().catch(() => {});

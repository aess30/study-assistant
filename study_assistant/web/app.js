// StudyAssistant front end. Plain JavaScript, no libraries.
// All text from files goes through textContent (never innerHTML), so file text cannot inject HTML.
// All grade maths happens on the server; this file only shows the results.
//
// Routes:  #home · #calendar · #grades            (all courses)
//          #course/<CODE>/<tab>                   (tab: overview, material, calendar, grades)
// After any change (save grades, upload, remove, add or remove a course) refresh() reloads everything,
// so every screen shows the same numbers.
"use strict";

const $ = (sel, root = document) => root.querySelector(sel);
let HOME = null;        // /api/courses: every course in a few numbers + app settings
let CAL = [];           // /api/calendar: events of all courses
let STATE = null;       // /api/courses/<code>/state for the open course (+ has_key, limits)
let CUR = null;         // code of the open course
let ASKC = null;        // course the Ask bubble talks to
const CHATS = {};       // chat history per course code
let CAL_MONTH = null;   // Date (first day of the month shown)
const TABS = [["overview", "Overview"], ["material", "Material"], ["calendar", "Calendar"], ["grades", "Grades"]];

// ---------- tiny DOM helper ----------
function h(tag, attrs = {}, ...kids) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v === null || v === undefined || v === false) continue;
    if (k === "class") el.className = v;
    else if (k === "style") el.style.cssText = v;     // CSSOM is allowed by the content policy; style="" is not
    else if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else if (v === true) el.setAttribute(k, "");
    else el.setAttribute(k, String(v));
  }
  for (const kid of kids.flat()) {
    if (kid === null || kid === undefined || kid === false) continue;
    el.append(kid instanceof Node ? kid : document.createTextNode(String(kid)));
  }
  return el;
}

async function api(path, opts = {}) {
  const res = await fetch(path, opts);
  let data = {};
  try { data = await res.json(); } catch { data = { error: `The app answered with status ${res.status}.` }; }
  return { ok: res.ok, status: res.status, data };
}
const capi = (path) => `/api/courses/${encodeURIComponent(CUR)}${path}`;
const postJSON = (path, body) => api(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });

// ---------- formatting (no maths) ----------
const KIND = { exam: "Exam", delivery: "Delivery", presentation: "Presentation", class: "Class", other: "Other" };
const kindBadge = (k) => h("span", { class: `badge k-${k}` }, KIND[k] || k);
const fmtDate = (iso, opts = { weekday: "short", day: "numeric", month: "short" }) =>
  new Date(iso.length === 10 ? iso + "T00:00" : iso).toLocaleDateString("en-GB", opts);
const fmtTime = (iso) => new Date(iso).toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit" });
const daysText = (d) => d === 0 ? "today" : d === 1 ? "tomorrow" : d < 0 ? `${-d} days ago` : `in ${d} days`;
const fmtSize = (b) => b < 1024 ? `${b} B` : b < 1048576 ? `${(b / 1024).toFixed(0)} KB` : `${(b / 1048576).toFixed(1)} MB`;
const STATUS = {
  "already passed": ["s-good", "★ Already passed"], "on track": ["s-good", "✓ On track"],
  "at risk": ["s-warn", "! At risk"], "cannot reach it": ["s-bad", "✕ Cannot reach it"],
  "passed": ["s-good", "✓ Passed"], "failed": ["s-bad", "✕ Failed"],
};
const statusBadge = (s) => { const [c, t] = STATUS[s] || ["k-other", s]; return h("span", { class: `badge ${c}` }, t); };
const dot = (color) => h("span", { class: "cdot", style: `background:${color}`, "aria-hidden": "true" });
const courseOf = (code) => (HOME?.courses || []).find(c => c.code === code);
const gradeText = (g) => g === null || g === undefined ? "–" : String(g);

// ---------- theme ----------
function setTheme(t) {
  document.documentElement.dataset.theme = t;
  localStorage.setItem("theme", t);
  $("#theme-btn").textContent = t === "dark" ? "◑ Light mode" : "◐ Dark mode";
}
function initTheme() {
  const q = new URLSearchParams(location.search).get("theme");
  const saved = q || localStorage.getItem("theme") || "dark";      // dark is the default look
  setTheme(saved === "dark" ? "dark" : "light");
  $("#theme-btn").addEventListener("click", () =>
    setTheme(document.documentElement.dataset.theme === "dark" ? "light" : "dark"));
}

// ---------- routing ----------
function parseRoute() {
  const [name, code, tab] = location.hash.slice(1).split("?")[0].split("/").map(decodeURIComponent);
  if (name === "course" && courseOf(code)) return { view: "course", code, tab: TABS.some(t => t[0] === tab) ? tab : "overview" };
  return { view: ["home", "calendar", "grades"].includes(name) ? name : "home" };
}

async function route() {
  const r = parseRoute();
  if (r.view === "course" && (r.code !== CUR || !STATE)) await loadCourse(r.code);
  if (r.view !== "course") { CUR = null; STATE = null; }
  document.querySelectorAll("nav a").forEach(a => {
    if (a.dataset.view === r.view) a.setAttribute("aria-current", "page"); else a.removeAttribute("aria-current");
  });
  drawCourseList(r.code);
  const views = { home: viewHome, calendar: viewCalendarAll, grades: viewGradesAll, course: () => viewCourse(r.tab) };
  $("#view").replaceChildren(views[r.view]());
  const title = r.view === "course" ? `${r.code} · ${TABS.find(t => t[0] === r.tab)[1]}` : $(`nav a[data-view="${r.view}"]`).dataset.title;
  document.title = `${title} · StudyAssistant`;
  drawBubble(r.view === "course");
  const q = new URLSearchParams(location.hash.split("?")[1] || "").get("ask");   // link: #course/X?ask=question
  if (q) { history.replaceState(null, "", location.hash.split("?")[0]); openAsk(q); }
}

async function loadCourse(code) {
  CUR = code;
  const r = await api(capi("/state"));
  STATE = r.ok ? { ...r.data, has_key: HOME.has_key, model: HOME.model, limits: HOME.limits } : null;
  CHATS[code] ||= [];
}

async function refresh() {
  const [c, cal] = await Promise.all([api("/api/courses"), api("/api/calendar")]);
  HOME = c.data; CAL = cal.data.events || [];
  STATE = null;
  $("#today-line").textContent = `Today: ${fmtDate(HOME.today, { weekday: "short", day: "numeric", month: "short" })}`;
  $("#key-state").replaceChildren(HOME.has_key
    ? h("span", {}, "Claude: ", h("b", {}, "on"), ` (${HOME.model})`)
    : h("span", {}, "Claude: ", h("b", {}, "off"), " – keyword search only"));
  const sample = HOME.courses.some(x => x.sample);
  const banner = $("#banner");
  banner.hidden = !sample;
  banner.replaceChildren(sample ? h("span", {}, "You are looking at the sample course (invented). ",
    h("button", { class: "link-btn", type: "button", onclick: openAddCourse }, "Add your own course"), " to start.") : "");
  $("#add-course-btn").hidden = !HOME.can_add;
  await route();
}

function header(title, sub, ...right) {
  return h("div", { class: "head" }, h("div", {}, h("h1", {}, title), sub ? h("p", { class: "sub" }, sub) : null),
    h("div", { class: "head-right" }, ...right));
}

// ---------- sidebar: my courses ----------
function drawCourseList(active) {
  $("#course-list").replaceChildren(...HOME.courses.map(c => h("li", {},
    h("a", { href: `#course/${encodeURIComponent(c.code)}`, class: "course-link", "aria-current": c.code === active ? "page" : null,
      title: c.name }, dot(c.color), h("span", { class: "grow ellipsis" }, h("b", {}, c.code), " ", h("span", { class: "muted" }, c.name))),
    c.editable ? h("button", { class: "icon-btn small", type: "button", "aria-label": `Remove course ${c.code}`, title: "Remove course",
      onclick: () => removeCourse(c) }, "✕") : null)));
}

function openAddCourse() {
  $("#add-course-form").reset();
  $("#add-course-msg").textContent = "";
  $("#add-course").showModal();
}

async function addCourse(e) {
  e.preventDefault();
  const f = new FormData(e.target);
  const r = await postJSON("/api/courses", { code: f.get("code"), name: f.get("name") });
  if (!r.ok) { $("#add-course-msg").textContent = `✕ ${r.data.error}`; return; }
  $("#add-course").close();
  location.hash = `#course/${encodeURIComponent(r.data.code)}/material`;
  await refresh();
}

async function removeCourse(c) {
  if (!confirm(`Remove ${c.code} – ${c.name}?\n\nIts files move to my_courses/.trash/ (you can get them back from there).`)) return;
  const r = await api(`/api/courses/${encodeURIComponent(c.code)}`, { method: "DELETE" });
  if (!r.ok) { alert(r.data.error); return; }
  delete CHATS[c.code];
  if (CUR === c.code) location.hash = "#home";
  await refresh();
}

// ---------- Home (all courses) ----------
function progressBar(c) {
  const total = Math.max(c.evaluations, 1);
  return h("div", { class: "evbar", role: "img", "aria-label": `${c.taken} of ${c.evaluations} evaluations already taken` },
    Array.from({ length: c.evaluations }, (_, i) => h("span", { class: i < c.taken ? "taken" : "todo", style: `width:${100 / total}%` })));
}

function viewHome() {
  const s = HOME;
  const ov = s.overall;
  const top = h("div", { class: "card overall" },
    h("div", { class: "ring" }, h("div", {}, gradeText(ov.final), h("small", {}, "out of 20"))),
    h("div", { class: "stack", style: "gap:6px" },
      h("h2", { style: "margin:0" }, "Weighted average of all your courses"),
      ov.final === null ? h("p", { class: "muted" }, "Enter your grades in each course to see it.")
        : h("p", { class: "muted" }, `${ov.courses} course${ov.courses === 1 ? "" : "s"} · weighted by credits · missing grades count as 0 · you pass with ${s.pass_mark}.`),
      h("a", { href: "#grades" }, "See all grades →")));

  const cards = s.courses.map(c => {
    const st = c.standing;
    return h("a", { class: "card course-card", href: `#course/${encodeURIComponent(c.code)}`, style: `border-top-color:${c.color}` },
      h("div", { class: "cc-head" }, dot(c.color), h("b", {}, c.code), c.sample ? h("span", { class: "badge k-other" }, "Sample") : null),
      h("div", { class: "cc-name" }, c.name),
      h("div", { class: "cc-grade" }, h("span", { class: "big" }, gradeText(st?.final)), h("span", { class: "muted small" }, " / 20 now "),
        st ? statusBadge(st.status) : null),
      c.evaluations ? h("div", {}, progressBar(c),
        h("div", { class: "small muted" }, `${c.taken} of ${c.evaluations} evaluations taken · ${c.graded} graded`))
        : h("div", { class: "small muted" }, "No syllabus yet."),
      h("div", { class: "cc-next small" }, c.next ? [kindBadge(c.next.kind), " ", h("span", {}, c.next.title), " · ",
        h("b", {}, daysText(c.next.days_left))] : h("span", { class: "muted" }, "Nothing due.")));
  });
  if (s.can_add) cards.push(h("button", { class: "card course-card add", type: "button", onclick: openAddCourse },
    h("span", { class: "big" }, "+"), h("span", {}, "Add a course")));

  const next = CAL.filter(e => e.days_left >= 0).slice(0, 6);
  return h("div", {}, hero(s), top,
    h("h2", { class: "section-title" }, "Your courses"),
    h("div", { class: "grid g3" }, cards),
    h("h2", { class: "section-title" }, "Next deadlines"),
    h("div", { class: "card" }, next.length ? h("ul", { class: "list" }, next.map(e => h("li", {},
      dot(e.color), h("b", { class: "small" }, e.course), kindBadge(e.kind), h("span", { class: "grow ellipsis" }, e.title),
      h("span", { class: "muted small nowrap" }, `${fmtDate(e.due)} · ${daysText(e.days_left)}`))))
      : h("p", { class: "muted" }, "No upcoming deadlines.")));
}

// Hero: the semester in one line, over a moving "ink" background that sits under a dark overlay.
function hero(s) {
  const soon = CAL.filter(e => e.days_left >= 0 && e.days_left <= 14).length;
  const canvas = h("canvas", { class: "ink", "aria-hidden": "true", width: 160, height: 90 });
  requestAnimationFrame(() => startInk(canvas));
  return h("section", { class: "hero", "aria-labelledby": "hero-title" }, canvas, h("div", { class: "hero-shade", "aria-hidden": "true" }),
    h("div", { class: "hero-in" },
      h("div", { class: "eyebrow" }, `${fmtDate(s.today, { weekday: "long", day: "numeric", month: "long" })} · StudyAssistant`),
      h("h1", { id: "hero-title" }, "Your semester"),
      h("p", {}, `${soon} deadline${soon === 1 ? "" : "s"} in the next 2 weeks · average ${gradeText(s.overall.final)} / 20 · ${s.courses.length} course${s.courses.length === 1 ? "" : "s"}`)));
}

// Marbled ink drawn at 160x90 with a few sine "domain warps", then scaled up by the browser (smooth = fluid look).
const INK = [[18, 10, 31], [59, 31, 74], [107, 61, 90], [31, 209, 200], [138, 90, 68], [42, 24, 56], [18, 10, 31]];
function inkColor(v) {
  const x = Math.min(Math.max(v, 0), 0.9999) * (INK.length - 1), i = Math.floor(x), f = x - i;
  return INK[i].map((c, k) => c + (INK[i + 1][k] - c) * f);
}
function startInk(canvas) {
  const ctx = canvas.getContext("2d");
  if (!ctx) return;
  const W = canvas.width, H = canvas.height, img = ctx.createImageData(W, H);
  const still = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const frame = (ms) => {
    if (!canvas.isConnected) return;                       // stop when Home is left
    const t = ms / 9000;
    for (let y = 0; y < H; y++) {
      for (let x = 0; x < W; x++) {
        const u = x / W * 3, w = y / H * 3;
        const qx = u + 1.3 * Math.sin(w * 1.7 + t * 1.1), qy = w + 1.3 * Math.sin(u * 1.3 - t * 0.9);
        const rx = qx + 1.1 * Math.sin(qy * 2.1 + t * 0.7), ry = qy + 1.1 * Math.cos(qx * 1.9 - t * 0.6);
        const v = 0.5 + 0.5 * Math.sin(rx * 1.4 + ry * 1.1 + t);
        const [r, g, b] = inkColor(v), o = (y * W + x) * 4;
        img.data[o] = r; img.data[o + 1] = g; img.data[o + 2] = b; img.data[o + 3] = 255;
      }
    }
    ctx.putImageData(img, 0, 0);
    if (!still) requestAnimationFrame(frame);
  };
  requestAnimationFrame(frame);
}

// ---------- Calendar ----------
function calendarCard(events, today, withCourse) {
  if (!CAL_MONTH) {
    const t = new Date(today + "T00:00");
    CAL_MONTH = new Date(t.getFullYear(), t.getMonth(), 1);
  }
  const card = h("div", { class: "card" });
  const draw = () => {
    const y = CAL_MONTH.getFullYear(), m = CAL_MONTH.getMonth();
    const first = new Date(y, m, 1), start = new Date(y, m, 1 - ((first.getDay() + 6) % 7));
    const byDay = {};
    for (const e of events) (byDay[e.due.slice(0, 10)] ||= []).push(e);
    const iso = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
    const cells = [];
    for (let i = 0; i < 42; i++) {
      const d = new Date(start.getFullYear(), start.getMonth(), start.getDate() + i);
      const key = iso(d), evs = byDay[key] || [];
      cells.push(h("div", { class: `day ${d.getMonth() !== m ? "out" : ""} ${key === today ? "today" : ""}`,
        "aria-label": `${fmtDate(key, { day: "numeric", month: "long" })}${evs.length ? ": " + evs.map(e => e.title).join(", ") : ""}` },
        h("span", { class: "n" }, d.getDate()),
        evs.map(e => h("span", { class: `ev k-${e.kind}`, style: withCourse ? `border-left:3px solid ${e.color}` : null,
          title: `${withCourse ? e.course + " · " : ""}${KIND[e.kind]}: ${e.title} · ${fmtTime(e.due)}` },
        `${e.own ? "★ " : ""}${withCourse && e.course ? e.course + " · " : ""}${e.title}`))));
    }
    const shift = (n) => { CAL_MONTH = new Date(CAL_MONTH.getFullYear(), CAL_MONTH.getMonth() + n, 1); draw(); };
    card.replaceChildren(
      h("div", { class: "cal-head" },
        h("button", { class: "icon-btn", type: "button", "aria-label": "Previous month", onclick: () => shift(-1) }, "‹"),
        h("h2", {}, CAL_MONTH.toLocaleDateString("en-GB", { month: "long", year: "numeric" })),
        h("button", { class: "icon-btn", type: "button", "aria-label": "Next month", onclick: () => shift(1) }, "›"),
        h("div", { class: "legend", style: "margin-left:auto" }, Object.keys(KIND).map(kindBadge))),
      h("div", { class: "cal" }, ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"].map(d => h("div", { class: "dow" }, d)), cells));
  };
  draw();
  return card;
}

function heatCard(heat) {
  return h("div", { class: "card", style: "margin-top:16px" },
    h("h2", {}, "Busy weeks"),
    h("p", { class: "muted small" }, "One square per week. Darker = more work (exams and presentations count double). The outlined square is this week."),
    heat.length ? h("div", { class: "heat", role: "list" }, heat.map(w => h("div", {
      class: `cell l${w.level} ${w.current ? "now" : ""}`, role: "listitem", tabindex: 0,
      title: `Week of ${fmtDate(w.start, { day: "numeric", month: "short" })}: ${w.count ? w.items.join("; ") : "nothing due"}`,
      "aria-label": `Week of ${fmtDate(w.start, { day: "numeric", month: "long" })}: ${w.count} items` },
    w.count || ""))) : h("p", { class: "empty" }, "Upload the course calendar (.ics) to see busy weeks."),
    h("div", { class: "legend", style: "margin-top:12px" }, "Less",
      [0, 1, 2, 3, 4].map(l => h("span", { class: `swatch cell l${l}`, style: "width:14px;height:14px" })), "More"));
}

function viewCalendarAll() {
  return h("div", {}, header("Calendar", `${CAL.length} items · ★ = your own events (you can remove them; course events cannot be removed).`,
    h("div", { class: "legend" }, HOME.courses.map(c => h("span", { class: "legend-item" }, dot(c.color), c.code))),
    h("button", { class: "btn", type: "button", onclick: () => openAddEvent(null) }, "+ Add event")),
  calendarCard(CAL, HOME.today, true), myEventsCard(CAL.filter(e => e.own)));
}

// Your own events: a list with a remove button. Course events never get one.
function myEventsCard(list) {
  return h("div", { class: "card", style: "margin-top:16px" },
    h("div", { class: "head", style: "margin-bottom:8px;align-items:center" }, h("h2", { style: "margin:0" }, `My events (${list.length})`)),
    list.length ? h("ul", { class: "list" }, list.map(e => h("li", {},
      dot(e.color), kindBadge(e.kind),
      h("span", { class: "grow" }, h("div", {}, e.title), e.note ? h("div", { class: "small muted" }, e.note) : null),
      e.course ? h("b", { class: "small" }, e.course) : null,
      h("span", { class: "muted small nowrap" }, `${fmtDate(e.due)} · ${fmtTime(e.due)} · ${daysText(e.days_left)}`),
      h("button", { class: "icon-btn", type: "button", "aria-label": `Remove event ${e.title}`, title: "Remove event",
        onclick: () => removeEvent(e) }, "✕"))))
      : h("p", { class: "muted" }, "No events of your own yet. Use “+ Add event”."));
}

function openAddEvent(code) {
  const f = $("#add-event-form");
  f.reset();
  $("#add-event-msg").textContent = "";
  f.date.value = HOME.today;
  $("#add-event-course").replaceChildren(h("option", { value: "" }, "No course"),
    ...HOME.courses.map(c => h("option", { value: c.code, selected: c.code === code }, `${c.code} · ${c.name}`)));
  $("#add-event").showModal();
}

async function addEvent(ev) {
  ev.preventDefault();
  const f = new FormData(ev.target);
  const due = f.get("time") ? `${f.get("date")}T${f.get("time")}` : f.get("date");
  const r = await postJSON("/api/events", { title: f.get("title"), due, kind: f.get("kind"), course: f.get("course"), note: f.get("note") });
  if (!r.ok) { $("#add-event-msg").textContent = `✕ ${r.data.error}`; return; }
  $("#add-event").close();
  await refresh();
}

async function removeEvent(e) {
  if (!confirm(`Remove “${e.title}” (${fmtDate(e.due)}) from your calendar?`)) return;
  const r = await api(`/api/events/${encodeURIComponent(e.id)}`, { method: "DELETE" });
  if (!r.ok) alert(r.data.error);
  await refresh();
}

// ---------- Grades (all courses) ----------
function viewGradesAll() {
  const rows = HOME.courses.map(c => {
    const st = c.standing;
    return h("tr", {},
      h("td", {}, h("a", { href: `#course/${encodeURIComponent(c.code)}/grades`, class: "course-link inline" }, dot(c.color), h("b", {}, c.code))),
      h("td", {}, c.name),
      h("td", { class: "num" }, c.credits),
      h("td", { class: "num" }, `${c.graded} / ${c.evaluations}`),
      h("td", { class: "num" }, h("b", {}, gradeText(st?.final))),
      h("td", { class: "num muted" }, gradeText(st?.current)),
      h("td", {}, st ? statusBadge(st.status) : h("span", { class: "muted small" }, "no syllabus")));
  });
  const ov = HOME.overall;
  return h("div", {}, header("Grades", "All your courses. Final grade = weighted grade over all evaluations (missing ones count as 0)."),
    h("div", { class: "card" }, h("table", { class: "grades" },
      h("thead", {}, h("tr", {}, h("th", {}, "Course"), h("th", {}, "Name"), h("th", { class: "num" }, "Credits"),
        h("th", { class: "num" }, "Graded"), h("th", { class: "num" }, "Final now"), h("th", { class: "num" }, "Avg. graded"), h("th", {}, "Status"))),
      h("tbody", {}, rows),
      h("tfoot", {}, h("tr", {}, h("td", { colspan: 4 }, h("b", {}, "Weighted average (by credits)")),
        h("td", { class: "num" }, h("b", {}, gradeText(ov.final))), h("td", { colspan: 2 }))))));
}

// ---------- Course page ----------
function viewCourse(tab) {
  const s = STATE;
  if (!s) return h("div", { class: "card empty" }, "This course could not be loaded.");
  const tabs = h("div", { class: "tabs", role: "tablist", "aria-label": `${s.course.code} sections` },
    TABS.map(([k, label]) => h("a", { href: `#course/${encodeURIComponent(s.course.code)}/${k}`, role: "tab",
      "aria-selected": k === tab ? "true" : "false", class: k === tab ? "active" : "" }, label)));
  const body = { overview: courseOverview, material: courseMaterial, calendar: courseCalendar, grades: courseGrades }[tab]();
  return h("div", {},
    h("div", { class: "course-head", style: `border-left-color:${s.course.color}` },
      h("div", { class: "muted small" }, s.course.code, s.sample ? " · sample course (read-only)" : ""),
      h("h1", {}, s.course.name)),
    tabs, body);
}

function courseOverview() {
  const s = STATE;
  const next = s.events.filter(e => e.days_left >= 0).slice(0, 3);
  const evs = s.syllabus.evaluations;
  return h("div", { class: "grid g2" },
    h("div", { class: "stack" },
      h("div", { class: "card" }, h("h2", {}, "Next deadlines"),
        next.length ? h("ul", { class: "list" }, next.map(e => h("li", {}, kindBadge(e.kind), h("span", { class: "grow" }, e.title),
          h("span", { class: "muted small nowrap" }, `${fmtDate(e.due)} · ${fmtTime(e.due)} · ${daysText(e.days_left)}`))))
          : h("p", { class: "muted" }, "Nothing due.")),
      h("div", { class: "card" }, h("h2", {}, "Evaluations"),
        evs.length ? h("ul", { class: "list" }, evs.map(e => h("li", {},
          h("span", { class: `pill ${e.date && e.date < s.today ? "taken" : "todo"}` }, e.date && e.date < s.today ? "Taken" : "To take"),
          h("span", { class: "grow" }, e.name), h("span", { class: "muted small nowrap" }, `${e.weight}% · ${e.date ? fmtDate(e.date) : "–"}`))))
          : h("p", { class: "muted" }, "Upload the syllabus to see the evaluations."))),
    h("div", { class: "stack" }, gradeSummaryCard(s.grades.standing, true),
      h("div", { class: "card" }, h("h2", {}, "Material"),
        h("p", {}, `${s.files.length} file${s.files.length === 1 ? "" : "s"} · ${s.events.length} calendar items`),
        h("a", { href: `#course/${encodeURIComponent(s.course.code)}/material` }, "See and upload material →"))));
}

function gradeSummaryCard(st, link) {
  return h("div", { class: "card", id: "standing" }, h("h2", {}, "Where you stand"),
    !st ? h("p", { class: "muted" }, "Add the syllabus to see your grade.")
      : st.error ? h("div", { class: "errbox" }, st.error)
        : h("div", { class: "stack" },
          h("div", { class: "big-status" },
            h("div", { class: "ring" }, h("div", {}, gradeText(st.final), h("small", {}, "final now"))),
            h("div", { class: "stack", style: "gap:6px" }, statusBadge(st.status), h("p", {}, st.message))),
          h("dl", { class: "kv" },
            h("dt", {}, "Current final grade"), h("dd", {}, `${st.final} / 20 (missing grades count as 0)`),
            h("dt", {}, "Average of graded work"), h("dd", {}, st.current === null ? "–" : `${st.current} (${st.graded_weight}% graded)`),
            h("dt", {}, "Still to come"), h("dd", {}, `${st.remaining_weight}%`),
            h("dt", {}, "Highest final grade"), h("dd", {}, `${st.best} (20 in the rest)`),
            st.needed !== null ? h("dt", {}, `Needed for ${st.target}`) : null,
            st.needed !== null ? h("dd", {}, st.needed <= 0 ? "nothing more" : st.needed > 20 ? "more than 20" : `${st.needed} on average`) : null),
          link ? h("a", { href: `#course/${encodeURIComponent(STATE.course.code)}/grades` }, "Open grades →") : null));
}

// ---------- Course: material ----------
function courseMaterial() {
  const s = STATE;
  const input = h("input", { type: "file", multiple: true, hidden: true, id: "file-input",
    accept: s.limits.types.join(","), onchange: (e) => uploadAll([...e.target.files]) });
  const drop = s.editable ? h("div", { class: "drop", id: "drop" },
    h("div", { class: "big", "aria-hidden": "true" }, "⇪"),
    h("h2", { style: "margin:0" }, "Drop files for this course here"),
    h("p", { class: "muted" }, `Syllabus, notes, slides, readings or the Moodle calendar (.ics) · PDF, Word, PowerPoint, text · up to ${s.limits.max_mb} MB each`),
    h("button", { class: "btn", type: "button", onclick: () => input.click() }, "Upload files"), input,
    h("p", { class: "small muted" }, `Saved only on this computer, in my_courses/${s.course.code}/.`))
    : h("div", { class: "card muted" }, "This is the sample course: you cannot change its files. Add your own course to upload material.");
  if (s.editable) {
    drop.addEventListener("dragover", (e) => { e.preventDefault(); drop.classList.add("over"); });
    drop.addEventListener("dragleave", () => drop.classList.remove("over"));
    drop.addEventListener("drop", (e) => { e.preventDefault(); drop.classList.remove("over"); uploadAll([...e.dataTransfer.files]); });
  }
  const rows = s.files.map(f => h("tr", {},
    h("td", {}, h("span", { class: "ftype" }, f.kind)),
    h("td", {}, h("div", {}, f.name), f.warnings.map(w => h("div", { class: "small warn-text" }, `! ${w}`))),
    h("td", { class: f.ok ? "" : "err" }, f.ok ? h("span", {}, h("span", { class: "ok" }, "✓ "), f.summary) : `✕ ${f.error}`),
    h("td", { class: "muted small nowrap" }, fmtSize(f.size)),
    h("td", { class: "muted small nowrap" }, f.modified ? fmtDate(f.modified, { day: "numeric", month: "short" }) : ""),
    h("td", {}, s.editable ? h("button", { class: "icon-btn", type: "button", "aria-label": `Remove ${f.name}`, title: "Remove",
      onclick: () => removeFile(f.name) }, "✕") : null)));
  return h("div", {},
    h("div", { class: "card", style: "margin-bottom:16px" },
      h("h2", {}, `Uploaded material (${s.files.length})`),
      s.files.length ? h("table", {}, h("thead", {}, h("tr", {}, h("th", {}, "Type"), h("th", {}, "File"),
        h("th", {}, "What was read"), h("th", {}, "Size"), h("th", {}, "Added"), h("th", {}, h("span", { class: "skip" }, "Remove")))),
        h("tbody", {}, rows)) : h("p", { class: "empty" }, "No files yet. Upload the syllabus first."),
      s.skipped.length ? h("p", { class: "small muted" }, `Ignored (type not supported): ${s.skipped.join(", ")}`) : null),
    drop,
    h("div", { class: "card", id: "progress", style: "margin-top:16px", hidden: true },
      h("h2", {}, "Uploading"), h("ul", { class: "list", id: "progress-list" })));
}

function uploadOne(file, li, code) {
  return new Promise((resolve) => {
    const bar = $(".bar > span", li), msg = $(".pmsg", li);
    if (file.size > HOME.limits.max_mb * 1048576) {
      msg.textContent = `✕ The file is larger than ${HOME.limits.max_mb} MB.`; msg.className = "pmsg small err";
      return resolve(false);
    }
    const xhr = new XMLHttpRequest();
    const fd = new FormData(); fd.append("file", file);
    xhr.upload.onprogress = (e) => { if (e.lengthComputable) bar.style.width = `${(e.loaded / e.total) * 100}%`; };
    xhr.onload = () => {
      let d = {}; try { d = JSON.parse(xhr.responseText); } catch { d = { error: "Unexpected answer." }; }
      bar.style.width = "100%";
      msg.textContent = d.ok ? `✓ ${d.replaced ? "Replaced. " : ""}${d.summary}` : `✕ ${d.error}`;
      msg.className = `pmsg small ${d.ok ? "ok" : "err"}`;
      resolve(!!d.ok);
    };
    xhr.onerror = () => { msg.textContent = "✕ Upload failed. Is the app still running?"; msg.className = "pmsg small err"; resolve(false); };
    xhr.open("POST", `/api/courses/${encodeURIComponent(code)}/upload`); xhr.send(fd);
  });
}

async function uploadAll(files) {
  if (!files.length) return;
  const code = CUR;
  const box = $("#progress"), list = $("#progress-list");
  box.hidden = false; list.replaceChildren();
  const items = files.map(f => {
    const li = h("li", {}, h("div", { class: "grow" }, h("div", { class: "ellipsis" }, f.name),
      h("div", { class: "bar" }, h("span")), h("div", { class: "pmsg small muted" }, "Waiting…")));
    list.append(li); return [f, li];
  });
  for (const [f, li] of items) await uploadOne(f, li, code);
  const keep = list.cloneNode(true);
  await refresh();
  if ($("#progress")) { $("#progress").hidden = false; $("#progress-list").replaceWith(keep); }
}

async function removeFile(name) {
  if (!confirm(`Remove ${name} from ${CUR}? The file will be deleted from this computer.`)) return;
  const r = await api(capi(`/files/${encodeURIComponent(name)}`), { method: "DELETE" });
  if (!r.ok) alert(r.data.error);
  await refresh();
}

// ---------- Course: calendar ----------
function courseCalendar() {
  const mine = CAL.filter(e => e.own && e.course === CUR);
  const all = [...STATE.events.map(e => ({ ...e, own: false })), ...mine].sort((a, b) => a.due.localeCompare(b.due));
  return h("div", {}, h("div", { class: "head", style: "margin-bottom:12px;align-items:center" },
    h("p", { class: "sub", style: "margin:0" }, `${STATE.events.length} course items (read-only) · ${mine.length} of your own (★).`),
    h("button", { class: "btn", type: "button", onclick: () => openAddEvent(CUR) }, "+ Add event")),
  calendarCard(all, STATE.today, false), myEventsCard(mine), heatCard(STATE.heat));
}

// ---------- Ask bubble (every tab of a course) ----------
function askTexts() {
  $("#ask-bubble-text").textContent = `Ask about ${ASKC}`;
  $("#ask-title").textContent = `Ask about ${ASKC}`;
  $("#ask-sub").textContent = HOME.has_key ? "Answers come only from this course's material, with sources."
    : "Keyword search only (no Claude key): you get the best matching passages.";
}
function drawBubble(inCourse) {
  const bubble = $("#ask-bubble"), panel = $("#ask-panel"), sel = $("#ask-course"), list = HOME.courses;
  bubble.hidden = !list.length;
  if (!list.length) { panel.hidden = true; bubble.setAttribute("aria-expanded", "false"); return; }
  if (inCourse) ASKC = CUR;
  else if (!courseOf(ASKC)) ASKC = courseOf(CAL.find(e => e.days_left >= 0)?.course)?.code || list[0].code;
  sel.hidden = inCourse || list.length < 2;
  sel.replaceChildren(...list.map(c => h("option", { value: c.code, selected: c.code === ASKC }, `${c.code} · ${c.name}`)));
  CHATS[ASKC] ||= [];
  askTexts();
  drawChat();
}

function openAsk(q) {
  $("#ask-panel").hidden = false;
  $("#ask-bubble").setAttribute("aria-expanded", "true");
  drawChat();
  $("#q").focus();
  if (q) sendQuestion(q);
}
function closeAsk() {
  $("#ask-panel").hidden = true;
  $("#ask-bubble").setAttribute("aria-expanded", "false");
  $("#ask-bubble").focus();
}

function suggestions() {
  const qs = (ASKC === CUR && STATE ? STATE.syllabus.evaluations : []).filter(e => e.review?.ask).slice(0, 3).map(e => e.review.ask);
  return qs.length ? qs : ["What is the next evaluation about?", "Summarise the syllabus.", "What should I study this week?"];
}

function drawChat() {
  const box = $("#msgs");
  const chat = CHATS[ASKC] || [];
  if (!chat.length) {
    box.replaceChildren(h("div", { class: "empty" }, h("p", {}, "Ask in English or Spanish. Answers are in English."),
      h("div", { class: "suggest" }, suggestions().map(q =>
        h("button", { class: "chip", type: "button", onclick: () => sendQuestion(q) }, q)))));
    return;
  }
  box.replaceChildren(...chat.map(m => m.who === "me" ? h("div", { class: "msg me" }, m.text)
    : h("div", { class: "msg bot" }, m.text,
      m.sources?.some(src => src.text) ? m.sources.map(src => h("div", { class: "quote" }, src.text,
        h("div", {}, h("button", { class: "chip", type: "button", title: "Open this passage", onclick: () => openPassage(src.id) },
          `${src.file} · ${src.location}`)))) :
      m.sources?.length ? h("div", { class: "chips" }, m.sources.map(src =>
        h("button", { class: "chip", type: "button", title: "Open this passage", onclick: () => openPassage(src.id) },
          `${src.file} · ${src.location}`))) : null,
      m.note ? h("span", { class: "note" }, `! ${m.note}`) : null)));
  box.scrollTop = box.scrollHeight;
}

async function sendQuestion(q) {
  q = (q || "").trim();
  if (!q || !ASKC) return;
  const code = ASKC, chat = CHATS[code];
  chat.push({ who: "me", text: q }, { who: "bot", text: "Looking in your material…" });
  drawChat();
  const r = await postJSON(`/api/courses/${encodeURIComponent(code)}/ask`, { question: q });
  const d = r.data;
  chat[chat.length - 1] = r.ok ? { who: "bot", text: d.answer, sources: d.sources, note: d.message }
    : { who: "bot", text: d.error || "Something went wrong." };
  if (ASKC === code) drawChat();
}

async function openPassage(id) {
  const r = await api(`/api/courses/${encodeURIComponent(ASKC)}/passage/${encodeURIComponent(id)}`);
  const d = r.data;
  $("#passage-title").textContent = r.ok ? d.location.replace(/^section /, "") : "Source";
  $("#passage-meta").textContent = r.ok ? `${d.file} · ${d.id}` : "";
  $("#passage-text").textContent = r.ok ? d.text : d.error;
  $("#passage").showModal();
}

// ---------- Course: grades ----------
function courseGrades() {
  const s = STATE;
  const g = s.grades;
  const evs = s.syllabus.evaluations;
  const root = h("div", {}, h("p", { class: "sub" }, `Scale 0–${g.scale}. You pass with ${g.pass}. The final grade counts every evaluation of the syllabus; a missing grade counts as 0 until you enter it.`));
  s.syllabus.warnings.forEach(w => root.append(h("div", { class: "warnbox", style: "margin-bottom:12px" }, `! ${w}`)));
  if (!evs.length) { root.append(h("div", { class: "card empty" }, "No evaluations found. Upload the syllabus in Material first.")); return root; }

  const target = h("input", { type: "number", min: 1, max: g.scale, step: "0.5", value: g.pass, "aria-label": "Target final grade" });
  const rows = evs.map(e => h("tr", {},
    h("td", { class: "muted" }, e.id),
    h("td", {}, h("div", {}, e.name), e.kind ? kindBadge(e.kind) : null),
    h("td", { class: "muted small nowrap" }, e.date ? fmtDate(e.date, { day: "numeric", month: "short" }) : "–"),
    h("td", { class: "num" }, h("input", { type: "number", min: 0, max: 100, step: "0.5", value: e.weight, "data-w": e.id, "aria-label": `Weight of ${e.name} (%)` })),
    h("td", { class: "num" }, h("input", { type: "number", min: 0, max: g.scale, step: "0.1", value: g.scores[e.id] ?? "", placeholder: "–", "data-g": e.id, "aria-label": `Grade for ${e.name}` }))));
  const msg = h("div", { id: "save-msg", "aria-live": "polite" });
  const save = async (ev) => {
    ev.preventDefault();
    const scores = {}, weights = {};
    root.querySelectorAll("[data-g]").forEach(i => { scores[i.dataset.g] = i.value; });
    root.querySelectorAll("[data-w]").forEach(i => { weights[i.dataset.w] = i.value; });
    const r = await postJSON(capi("/grades"), { scores, weights, target: target.value });
    if (!r.ok) { msg.replaceChildren(h("div", { class: "errbox" }, `✕ ${r.data.error}`)); return; }
    await refresh();                                     // Home, the menu and all Grades pages show the new numbers
    const box = $("#save-msg");
    if (box) box.replaceChildren(h("p", { class: "ok small" }, "✓ Saved on this computer. Home and Grades are updated."),
      Math.abs(r.data.total_weight - 100) > 0.01 ? h("div", { class: "warnbox" }, `! Weights add up to ${r.data.total_weight}%, not 100%.`) : null);
  };
  root.append(h("div", { class: "grid g2" },
    h("form", { class: "card", onsubmit: save },
      h("table", { class: "grades" }, h("thead", {}, h("tr", {}, h("th", {}, "#"), h("th", {}, "Evaluation"), h("th", {}, "Date"),
        h("th", { class: "num" }, "Weight %"), h("th", { class: "num" }, "Grade"))), h("tbody", {}, rows)),
      h("div", { class: "head", style: "margin:16px 0 0;align-items:center" },
        h("label", { class: "inline-field" }, "Target final grade", target),
        h("button", { class: "btn", type: "submit" }, "Save")), msg),
    gradeSummaryCard(g.standing, false)));
  const withReview = evs.filter(e => e.review);
  if (withReview.length) {
    root.append(h("h2", { class: "section-title" }, "Review of each evaluation"),
      h("div", { class: "grid g2 reviews" }, ...withReview.map(reviewCard)));
  }
  return root;
}

function reviewCard(e) {
  const r = e.review;
  const done = e.date && e.date < STATE.today;
  return h("article", { class: "card review" },
    h("div", { class: "review-head" },
      h("span", { class: "muted small" }, e.id), e.kind ? kindBadge(e.kind) : null,
      done ? h("span", { class: "badge done" }, "✓ Evaluated") : null),
    h("h3", {}, e.name),
    h("p", { class: "muted small" }, e.date ? fmtDate(e.date, { day: "numeric", month: "long" }) : ""),
    h("h4", {}, "✦ AI summary"),
    h("p", {}, r.summary),
    r.material.length ? h("h4", {}, "Suggested study material") : null,
    r.material.length ? h("ul", { class: "material" }, ...r.material.map(m => h("li", {}, m))) : null,
    h("button", { class: "btn secondary", type: "button", onclick: () => openAsk(r.ask || `Summarise ${e.name}`) }, "Ask the AI about this"));
}

// ---------- start ----------
window.addEventListener("hashchange", route);
$("#ask-bubble").addEventListener("click", () => ($("#ask-panel").hidden ? openAsk() : closeAsk()));
$("#ask-close").addEventListener("click", closeAsk);
$("#ask-course").addEventListener("change", (e) => { ASKC = e.target.value; CHATS[ASKC] ||= []; askTexts(); drawChat(); });
$("#ask-form").addEventListener("submit", (e) => { e.preventDefault(); const i = $("#q"); sendQuestion(i.value); i.value = ""; });
document.addEventListener("keydown", (e) => { if (e.key === "Escape" && !$("#ask-panel").hidden) closeAsk(); });
$("#add-course-btn").addEventListener("click", openAddCourse);
$("#add-course-form").addEventListener("submit", addCourse);
$("#add-event-form").addEventListener("submit", addEvent);
$("#add-event-close").addEventListener("click", () => $("#add-event").close());
$("#add-course-close").addEventListener("click", () => $("#add-course").close());
initTheme();
refresh();

// Dashboard cards for this fork of the Bakaláři integration. Setup: README.md next to this file.
//   custom:school-progress-card   week, month, half and school year as progress lines
//   custom:school-timetable-card  week timetable, click a lesson for details
//   custom:school-events-card     upcoming events, click one to unfold it
//   custom:school-messages-card   messages card from "Bakaláři Cards" with unread ones highlighted

// ---------- Timetable ----------
//   type: custom:school-timetable-card
//   entity: sensor.…_timetable_anna
//   title: Timetable            (optional)

const DAYS = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];

// Hue per subject abbreviation. Unknown subjects get one computed from the name, so it stays the same too.
const HUES = {
  čjl: 355, čj: 355, m: 215, aj: 275, nj: 300, prv: 130, př: 130, bi: 130, vv: 325, hv: 45, tv: 165, pč: 25,
  f: 235, ch: 85, d: 15, z: 190, inf: 200, i: 200,
};
const hue = (abbrev, name) =>
  HUES[(abbrev || "").toLowerCase()] ?? [...(name || abbrev || "?")].reduce((h, c) => (h * 31 + c.codePointAt(0)) % 360, 7);

const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
// Ids come padded in one place and trimmed in the other (" 4" vs "4")
const find = (map, id) => (id == null ? undefined : map?.[id] ?? map?.[String(id).trim()]);
const dateKey = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
const localDate = (key) => new Date(`${key}T12:00:00`);
const dayLabel = (key) => { const d = localDate(key); return `${d.getDate()}.${d.getMonth() + 1}.`; };
const minutes = (hhmm) => { const [h, m] = String(hhmm).split(":"); return +h * 60 + +m; };

// Sensor attribute -> [{days: [{key, off, blocks: [{from, to, ...}]}], hours}] sorted by date
export function readWeeks(timetable) {
  const weeks = (timetable || []).filter((w) => w.days?.length).map((w) => {
    const hours = Object.values(w.hours || {}).sort((a, b) => minutes(a.begin_time) - minutes(b.begin_time));
    const row = new Map(hours.map((h, i) => [String(h.id).trim(), i]));
    const days = w.days.map((d) => {
      const blocks = [];
      const atoms = (d.atoms || []).map((a) => ({ a, i: row.get(String(a.hour_id).trim()) }))
        .filter((x) => x.i !== undefined).sort((x, y) => x.i - y.i);
      for (const { a, i } of atoms) {
        const subject = find(w.subjects, a.subject_id);
        if (!subject && !a.change) continue;
        const change = a.change;
        const last = blocks[blocks.length - 1];
        // The same school action over several lessons (swimming, day off) = one tall block
        if (!subject && last && !last.subject && last.to === i - 1
            && last.change.type_name === change.type_name && last.change.description === change.description) {
          last.to = i;
          continue;
        }
        blocks.push({
          from: i, to: i, subject, change, theme: a.theme,
          teacher: find(w.teachers, a.teacher_id), room: find(w.rooms, a.room_id),
          groups: (a.group_ids || []).map((g) => find(w.groups, g)?.abbrev).filter(Boolean),
        });
      }
      return { key: String(d.date).slice(0, 10), off: d.day_type !== "WorkDay" && !blocks.length ? d.description || "No school" : "", blocks };
    });
    return { hours, days: days.sort((a, b) => a.key.localeCompare(b.key)) };
  });
  return weeks.sort((a, b) => a.days[0].key.localeCompare(b.days[0].key));
}

// This week; when it has no lessons left (weekend, holidays) the next week that has some
export function currentWeek(weeks, today) {
  const i = weeks.findIndex((w) => w.days.some((d) => d.key >= today && d.blocks.some((b) => b.subject)));
  return i >= 0 ? i : Math.max(0, weeks.length - 1);
}

// Rows worth showing: from the first to the last real lesson in any week, so rows don't jump between weeks
export function rowRange(weeks) {
  const rows = (pick) => weeks.flatMap((w) => w.days.flatMap((d) => d.blocks.filter(pick).flatMap((b) => [b.from, b.to])));
  const used = rows((b) => b.subject);
  const all = used.length ? used : rows(() => true);
  return all.length ? [Math.min(...all), Math.max(...all)] : [0, -1];
}

const STYLE = `
  :host { display: block; }
  ha-card { container-type: inline-size; padding: 16px; }
  header { display: flex; align-items: center; gap: 4px; margin-bottom: 12px; }
  h2 { flex: 1; margin: 0; font-size: 1.25rem; font-weight: 600; }
  .range { min-width: 7.5em; text-align: center; font-weight: 500; }
  button { font: inherit; color: inherit; cursor: pointer; }
  .nav { border: 0; background: none; width: 40px; height: 40px; border-radius: 50%; font-size: 1.4rem; line-height: 1; }
  .nav:hover:enabled { background: var(--secondary-background-color); }
  .nav:disabled { opacity: .25; cursor: default; }
  .grid { display: grid; gap: 6px; grid-template-columns: auto repeat(var(--days), minmax(0, 1fr)); }
  .today { background: color-mix(in srgb, var(--primary-color) 13%, transparent); border-radius: 12px; margin: -3px; }
  .day { text-align: center; padding: 6px 0; font-weight: 600; z-index: 1; }
  .day small { display: block; font-weight: 400; color: var(--secondary-text-color); }
  .day.is-today, .day.is-today small { color: var(--primary-color); }
  .hour { display: flex; flex-direction: column; justify-content: center; align-items: center; min-width: 40px; padding-right: 4px; }
  .hour b { font-size: 1.05rem; }
  .hour small { color: var(--secondary-text-color); font-size: .72rem; line-height: 1.3; }
  .cell { z-index: 1; min-height: 58px; border: 0; border-radius: 10px; padding: 6px 10px; text-align: left; overflow: hidden;
    display: flex; flex-direction: column; justify-content: center; color: var(--primary-text-color);
    background: color-mix(in srgb, var(--c) 20%, var(--card-background-color, #fff)); box-shadow: inset 4px 0 0 var(--c); }
  button.cell { transition: transform .12s, filter .12s; }
  button.cell:hover { transform: translateY(-1px); filter: brightness(1.06) saturate(1.2); }
  button:focus-visible { outline: 2px solid var(--primary-color); outline-offset: 1px; }
  .cell b { font-size: 1.05rem; } .cell i { display: none; font-style: normal; font-size: .8em; }
  .cell span { font-size: .8rem; line-height: 1.25; color: var(--secondary-text-color); overflow: hidden;
    display: -webkit-box; -webkit-box-orient: vertical; -webkit-line-clamp: 2; }
  .cell.now { outline: 2px solid var(--primary-color); }
  .cell.changed { --c: var(--warning-color, #ffa600); }
  .cell.cancelled { --c: var(--error-color, #db4437); background: none; box-shadow: none; border: 2px dashed var(--c); }
  .cell.cancelled b { color: var(--c); text-decoration: line-through; }
  .cell.special { text-align: center; align-items: center; }
  .cell.off { --c: var(--disabled-text-color, #999); text-align: center; align-items: center; box-shadow: none; }
  .empty { z-index: 1; border-radius: 10px; border: 1px dashed var(--divider-color); opacity: .5; }
  .none { padding: 24px; text-align: center; color: var(--secondary-text-color); }
  dialog { border: 0; border-radius: 18px; padding: 0; width: min(400px, 90vw); color: var(--primary-text-color);
    background: var(--card-background-color, #fff); box-shadow: 0 12px 48px #0006; }
  dialog::backdrop { background: #0008; }
  dialog .top { padding: 18px 20px; background: color-mix(in srgb, var(--c) 24%, var(--card-background-color, #fff)); border-left: 6px solid var(--c); }
  dialog h3 { margin: 0 0 4px; font-size: 1.25rem; }
  dl { display: grid; grid-template-columns: auto 1fr; gap: 10px 16px; margin: 0; padding: 18px 20px; }
  dt { color: var(--secondary-text-color); } dd { margin: 0; overflow-wrap: anywhere; }
  .close { display: block; margin: 0 12px 12px auto; padding: 8px 16px; border: 0; border-radius: 18px; background: none; color: var(--primary-color); font-weight: 600; }
  @container (max-width: 620px) {
    .grid { gap: 4px; } .cell { padding: 4px; min-height: 48px; text-align: center; align-items: center; box-shadow: inset 0 3px 0 var(--c); }
    .cell:not(.special):not(.off) span { display: none; } .cell i { display: inline; }
    .cell.special b, .cell.off b { font-size: .74rem; overflow-wrap: anywhere; hyphens: auto; }
    .cell.special span { display: none; } .hour { min-width: 34px; padding: 0; } .hour .end { display: none; }
  }`;

class SchoolTimetableCard extends HTMLElement {
  setConfig(config) {
    if (!config.entity) throw new Error("Set entity: the timetable sensor");
    this._config = config;
    this._state = undefined;
    this._week = null; // null = follow today
  }

  set hass(hass) {
    const state = hass.states[this._config.entity];
    const minute = Math.floor(Date.now() / 60000); // moves the "now" mark
    if (state === this._state && minute === this._minute) return;
    if (state !== this._state) this._weeks = readWeeks(state?.attributes?.timetable);
    this._state = state;
    this._minute = minute;
    this._render();
  }

  getCardSize() { return 8; }
  getGridOptions() { return { columns: "full" }; }

  _setup() {
    const root = this.attachShadow({ mode: "open" });
    root.innerHTML = `<style>${STYLE}</style><ha-card lang="cs"><div id="body"></div></ha-card><dialog></dialog>`;
    root.getElementById("body").addEventListener("click", (e) => {
      const nav = e.target.closest("[data-nav]"), cell = e.target.closest("[data-cell]");
      if (nav) {
        this._week = nav.dataset.nav === "0" ? null : this._shown + Number(nav.dataset.nav);
        this._render();
      } else if (cell) this._details(...cell.dataset.cell.split(",").map(Number));
    });
    const dialog = root.querySelector("dialog");
    dialog.addEventListener("click", (e) => { if (e.target === dialog || e.target.closest(".close")) dialog.close(); });
  }

  _look(b) {
    if (/^(canceled|cancelled|removed)$/i.test(b.change?.change_type || "")) return { cls: "cancelled", color: "var(--error-color, #db4437)" };
    if (b.change) return { cls: "changed", color: "var(--warning-color, #ffa600)" };
    return { cls: "", color: `hsl(${hue(b.subject.abbrev, b.subject.name)} 65% 52%)` };
  }

  _render() {
    if (!this.shadowRoot) this._setup();
    const body = this.shadowRoot.getElementById("body");
    const title = `<h2>${esc(this._config.title || "Timetable")}</h2>`;
    if (!this._weeks?.length) {
      body.innerHTML = `<header>${title}</header><div class="none">No timetable yet</div>`;
      return;
    }
    const now = new Date(), today = dateKey(now), mins = now.getHours() * 60 + now.getMinutes();
    const home = currentWeek(this._weeks, today);
    const shown = (this._shown = Math.min(Math.max(this._week ?? home, 0), this._weeks.length - 1));
    const { hours, days } = this._weeks[shown];
    const [first, last] = rowRange(this._weeks);
    const at = (col, from, to) => `grid-column:${col + 2};grid-row:${from - first + 2}/${to - first + 3}`;

    let html = "";
    hours.slice(first, last + 1).forEach((h, i) => {
      html += `<div class="hour" style="grid-column:1;grid-row:${i + 2}"><b>${esc(h.caption)}</b><small>${esc(h.begin_time)}</small><small class="end">${esc(h.end_time)}</small></div>`;
    });
    days.forEach((d, col) => {
      const isToday = d.key === today;
      if (isToday) html += `<div class="today" style="grid-column:${col + 2};grid-row:1/${last - first + 3}"></div>`;
      html += `<div class="day${isToday ? " is-today" : ""}" style="grid-column:${col + 2};grid-row:1">${DAYS[localDate(d.key).getDay()]}<small>${dayLabel(d.key)}</small></div>`;
      if (d.off) {
        html += `<div class="cell off" style="${at(col, first, last)}"><b>${esc(d.off)}</b></div>`;
        return;
      }
      const taken = new Set();
      d.blocks.forEach((b, i) => {
        const from = Math.max(b.from, first), to = Math.min(b.to, last);
        if (from > to || taken.has(from)) return;
        for (let r = from; r <= to; r++) taken.add(r);
        const { cls, color } = this._look(b);
        const live = isToday && mins >= minutes(hours[from].begin_time) && mins < minutes(hours[to].end_time);
        const head = b.subject ? b.subject.abbrev || b.subject.name : b.change.type_name || b.change.description || "Change";
        const sub = b.subject ? (b.change ? `⚠ ${b.change.type_name || b.change.description || "changed"}` : b.subject.name) : "";
        html += `<button class="cell ${cls}${b.subject ? "" : " special"}${live ? " now" : ""}" data-cell="${col},${i}" style="--c:${color};${at(col, from, to)}"><b>${esc(head)}${b.subject && b.change ? '<i> ⚠</i>' : ""}</b>${sub ? `<span>${esc(sub)}</span>` : ""}</button>`;
      });
      for (let r = first; r <= last; r++) if (!taken.has(r)) html += `<div class="empty" style="${at(col, r, r)}"></div>`;
    });

    body.innerHTML = `<header>${title}
      <button class="nav" data-nav="-1" aria-label="Previous week" ${shown ? "" : "disabled"}>‹</button>
      <button class="nav range" style="width:auto;border-radius:20px;font-size:1rem" data-nav="0" title="Back to the current week">${dayLabel(days[0].key)} – ${dayLabel(days[days.length - 1].key)}</button>
      <button class="nav" data-nav="1" aria-label="Next week" ${shown < this._weeks.length - 1 ? "" : "disabled"}>›</button></header>
      <div class="grid" style="--days:${days.length}">${html}</div>`;
  }

  _details(col, i) {
    const { hours, days } = this._weeks[this._shown];
    const day = days[col], b = day.blocks[i], c = b.change;
    const lessons = b.from === b.to ? `lesson ${hours[b.from].caption}` : `lessons ${hours[b.from].caption}–${hours[b.to].caption}`;
    const rows = [
      ["Teacher", b.teacher?.name],
      ["Room", [b.room?.abbrev, b.room?.name].filter(Boolean).join(" · ")],
      ["Group", b.groups.join(", ")],
      ["Topic", b.theme],
      ["Change", c && [...new Set([b.subject && c.type_name, c.description].filter(Boolean))].join(" · ")],
    ].filter(([, v]) => v);
    const dialog = this.shadowRoot.querySelector("dialog");
    dialog.innerHTML = `<div class="top" style="--c:${this._look(b).color}"><h3>${esc(b.subject?.name || c?.type_name || "Change")}</h3>
      ${DAYS[localDate(day.key).getDay()]} ${dayLabel(day.key)} · ${esc(hours[b.from].begin_time)}–${esc(hours[b.to].end_time)} · ${esc(lessons)}</div>
      <dl>${rows.map(([k, v]) => `<dt>${k}</dt><dd>${esc(v)}</dd>`).join("")}</dl><button class="close">Close</button>`;
    dialog.showModal();
  }
}

customElements.define("school-timetable-card", SchoolTimetableCard);
(window.customCards ||= []).push({ type: "school-timetable-card", name: "School timetable", description: "Weekly timetable from Bakaláři" });

// ---------- Events ----------
//   type: custom:school-events-card
//   entity: calendar.…_school_events_anna
//   title: Events               (optional)
//   limit: 8                    (optional, the rest is behind "Show more")
//   days: 180                   (optional, how far ahead)

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const HHMM = (iso) => iso.slice(11, 16).replace(/^0/, "");
const RELOAD_MS = 30 * 60000;

// Calendar API event -> what the card shows. The integration writes "type · rooms and teachers" on the first
// line of the description and the school's own text below it. Whole days end on the next day there.
export function readEvent(e) {
  const allDay = !e.start.dateTime;
  const [first, ...text] = (e.description || "").split("\n");
  const [type, ...who] = first.split(" · ");
  let last = (e.end.dateTime || e.end.date).slice(0, 10);
  if (allDay) { const d = localDate(last); d.setDate(d.getDate() - 1); last = dateKey(d); }
  return { title: e.summary, type, who: who.join(", "), text: text.join("\n"), allDay, last,
    start: e.start.dateTime || e.start.date, end: e.end.dateTime || e.end.date };
}

export function eventWhen(e) {
  const from = e.start.slice(0, 10);
  if (from !== e.last) return `${dayLabel(from)} – ${dayLabel(e.last)}`;
  return e.allDay ? "All day" : `${HHMM(e.start)}–${HHMM(e.end)}`;
}

export function daysAway(key, today) {
  const n = Math.round((localDate(key) - localDate(today)) / 86400000);
  return n < 0 ? "now" : n === 0 ? "today" : n === 1 ? "tomorrow" : n < 14 ? `in ${n} days` : `in ${Math.round(n / 7)} weeks`;
}

const EVENTS_STYLE = `
  :host { display: block; }
  ha-card { padding: 16px; color: var(--primary-text-color); }
  h2 { margin: 0 0 12px; font-size: 1.25rem; font-weight: 600; }
  details { border-radius: 12px; margin-top: 8px; background: color-mix(in srgb, var(--primary-text-color) 5%, transparent); }
  details.next { background: color-mix(in srgb, var(--primary-color) 16%, transparent); }
  summary { display: flex; align-items: center; gap: 12px; padding: 10px 12px; cursor: pointer; list-style: none; border-radius: 12px; }
  summary::-webkit-details-marker { display: none; }
  summary:hover { background: color-mix(in srgb, var(--primary-text-color) 5%, transparent); }
  summary:focus-visible, .more:focus-visible { outline: 2px solid var(--primary-color); }
  .leaf { flex: none; width: 44px; text-align: center; line-height: 1.2; }
  .leaf b { display: block; font-size: 1.3rem; }
  .leaf small, .when { color: var(--secondary-text-color); font-size: .8rem; }
  .what { flex: 1; min-width: 0; }
  .what b { display: block; font-weight: 600; overflow-wrap: anywhere; }
  .away { color: var(--primary-color); font-weight: 600; }
  .arrow { flex: none; color: var(--secondary-text-color); transition: transform .15s; }
  details[open] .arrow { transform: rotate(90deg); }
  .info { padding: 2px 14px 14px 68px; }
  .info p { margin: 0 0 10px; white-space: pre-line; overflow-wrap: anywhere; }
  .info .no { color: var(--secondary-text-color); font-style: italic; }
  dl { display: grid; grid-template-columns: auto 1fr; gap: 6px 14px; margin: 0; font-size: .88rem; }
  dt { color: var(--secondary-text-color); } dd { margin: 0; overflow-wrap: anywhere; }
  .more { margin-top: 10px; padding: 8px 12px; border: 0; border-radius: 16px; background: none; color: var(--primary-color); font: inherit; font-weight: 600; cursor: pointer; }
  .none { padding: 16px; text-align: center; color: var(--secondary-text-color); }`;

class SchoolEventsCard extends HTMLElement {
  setConfig(config) {
    if (!config.entity?.startsWith("calendar.")) throw new Error("Set entity: one of the school events calendars");
    this._config = config;
    this._loaded = 0;
    this._drawn = undefined;
  }

  set hass(hass) {
    this._hass = hass;
    const state = hass.states[this._config.entity];
    if (state === this._state && Date.now() - this._loaded < RELOAD_MS) return;
    this._state = state;
    this._load();
  }

  async _load() {
    this._loaded = Date.now();
    const { entity, days = 180 } = this._config;
    const from = new Date(), to = new Date(from.getTime() + days * 86400000);
    let events, error = "";
    try {
      const url = `calendars/${entity}?start=${encodeURIComponent(from.toISOString())}&end=${encodeURIComponent(to.toISOString())}`;
      events = (await this._hass.callApi("GET", url)).map(readEvent);
    } catch {
      this._loaded = Date.now() - RELOAD_MS + 60000; // try again in a minute, keep what we have
      events = this._events || [];
      error = this._events ? "" : `Can't load ${entity}`;
    }
    const drawn = dateKey(new Date()) + error + JSON.stringify(events); // redraw only on real changes, so open ones stay open
    if (drawn === this._drawn) return;
    this._drawn = drawn;
    this._error = error;
    if (!error) this._events = events;
    this._render();
  }

  getCardSize() { return 6; }

  _render() {
    if (!this.shadowRoot) {
      this.attachShadow({ mode: "open" }).innerHTML = `<style>${EVENTS_STYLE}</style><ha-card><div id="body"></div></ha-card>`;
      this.shadowRoot.addEventListener("click", (e) => {
        if (e.target.closest(".more")) { this._all = true; this._render(); }
      });
    }
    const today = dateKey(new Date());
    const events = this._events || [];
    const shown = this._all ? events : events.slice(0, this._config.limit || 8);
    const items = shown.map((e, i) => {
      const key = e.start.slice(0, 10), d = localDate(key);
      const rows = [["When", `${DAYS[d.getDay()]} ${dayLabel(key)} · ${eventWhen(e)}`], ["Type", e.type], ["Who / where", e.who]];
      return `<details class="${i ? "" : "next"}"><summary>
        <div class="leaf"><b>${d.getDate()}</b><small>${DAYS[d.getDay()]}<br>${MONTHS[d.getMonth()]}</small></div>
        <div class="what"><b>${esc(e.title)}</b><span class="when">${eventWhen(e)}${i ? "" : ` · <span class="away">${daysAway(key, today)}</span>`}</span></div>
        <span class="arrow">›</span></summary>
        <div class="info">${e.text ? `<p>${esc(e.text)}</p>` : '<p class="no">The school added no text.</p>'}
        <dl>${rows.filter(([, v]) => v).map(([k, v]) => `<dt>${k}</dt><dd>${esc(v)}</dd>`).join("")}</dl></div></details>`;
    }).join("");
    const rest = events.length - shown.length;
    this.shadowRoot.getElementById("body").innerHTML = `<h2>${esc(this._config.title || "Events")}</h2>
      ${items || `<div class="none">${esc(this._error || "Nothing coming up")}</div>`}${rest ? `<button class="more">Show ${rest} more</button>` : ""}`;
  }
}

customElements.define("school-events-card", SchoolEventsCard);
window.customCards.push({ type: "school-events-card", name: "School events", description: "Upcoming school events, click for details" });

// ---------- Messages ----------
// The messages card from "Bakaláři Cards", with unread messages highlighted (it only gives them a small dot).
//   type: custom:school-messages-card, everything else = options of custom:bakalari-messages-card

const UNREAD_STYLE = new CSSStyleSheet();
UNREAD_STYLE.replaceSync(`
  .item:has(.bullet) { background: color-mix(in srgb, var(--primary-color) 20%, var(--card-background-color, #fff));
    border-color: var(--primary-color); box-shadow: inset 4px 0 0 var(--primary-color); }
  .item:has(.bullet) .titleline { font-weight: 800; }
  .item .bullet { background: var(--primary-color); }`);

class SchoolMessagesCard extends HTMLElement {
  setConfig(config) {
    if (!config.entity) throw new Error("Set entity: the messages sensor");
    this._config = { ...config, type: "custom:bakalari-messages-card" };
    this._build();
  }

  async _build() {
    await customElements.whenDefined("bakalari-messages-card");
    const card = document.createElement("bakalari-messages-card");
    card.setConfig(this._config);
    if (this._hass) card.hass = this._hass;
    this.replaceChildren(card);
    this._card = card;
    await card.updateComplete;
    card.shadowRoot.adoptedStyleSheets = [...card.shadowRoot.adoptedStyleSheets, UNREAD_STYLE];
  }

  set hass(hass) {
    this._hass = hass;
    if (this._card) this._card.hass = hass;
  }

  getCardSize() { return 6; }
}

customElements.define("school-messages-card", SchoolMessagesCard);
window.customCards.push({ type: "school-messages-card", name: "School messages", description: "Bakaláři messages, unread highlighted" });

// "Bakaláři Cards" v0.10.0 shows a whole-number average as 1000 (it strips the zeros of "1.000" and loses the dot)
customElements.whenDefined("bakalari-grades-all").then(() => {
  customElements.get("bakalari-grades-all").prototype._safeNum = (n, digits = 3) =>
    n == null || n === "" || !Number.isFinite(Number(n)) ? "—" : String(+Number(n).toFixed(digits));
});

// ---------- Progress ----------
// Week, month, school half and school year as lines of blocks: a day, a day, a week and a month each.
//   type: custom:school-progress-card
//   half_end: "2027-01-28"      (optional, last day of the first half; default = last Thursday of January)
//   year_end: "2027-06-30"      (optional, last school day; default = 30 June)

const dayStart = (y, m, d) => new Date(y, m, d);
const addDays = (date, n) => new Date(date.getFullYear(), date.getMonth(), date.getDate() + n);

// -> [{name, goal, blocks: [{from, to, label}], left}], `to` is exclusive
export function progressLines(now, config = {}) {
  const today = dayStart(now.getFullYear(), now.getMonth(), now.getDate());
  const parse = (key, fallback) => (key ? addDays(localDate(key), 0) : fallback);
  const days = (from, to) => { const out = []; for (let d = from; d < to; d = addDays(d, 1)) out.push({ from: d, to: addDays(d, 1), label: `${DAYS[d.getDay()]} ${dayLabel(dateKey(d))}` }); return out; };
  const monday = addDays(today, -((today.getDay() + 6) % 7));

  const start = today.getMonth() >= 8 ? today.getFullYear() : today.getFullYear() - 1; // school year starts 1 September
  const yearFrom = dayStart(start, 8, 1), yearTo = addDays(parse(config.year_end, dayStart(start + 1, 5, 30)), 1);
  const jan31 = dayStart(start + 1, 0, 31);
  const halfTo = addDays(parse(config.half_end, addDays(jan31, -((jan31.getDay() + 3) % 7))), 1);
  const secondHalf = today >= dayStart(start + 1, 1, 1); // the days between the halves still belong to the first
  const [halfFrom, halfEnd] = secondHalf ? [dayStart(start + 1, 1, 1), yearTo] : [yearFrom, halfTo];

  const weeks = [];
  for (let d = halfFrom; d < halfEnd;) {
    const next = addDays(d, 7 - ((d.getDay() + 6) % 7)), to = next < halfEnd ? next : halfEnd;
    weeks.push({ from: d, to, label: `${dayLabel(dateKey(d))} – ${dayLabel(dateKey(addDays(to, -1)))}` });
    d = to;
  }
  const months = [];
  for (let d = yearFrom; d < yearTo;) {
    const next = dayStart(d.getFullYear(), d.getMonth() + 1, 1), to = next < yearTo ? next : yearTo;
    months.push({ from: d, to, label: MONTHS[d.getMonth()] });
    d = to;
  }
  const line = (name, goal, blocks, done) => {
    const from = blocks[0].from, to = blocks[blocks.length - 1].to;
    const left = Math.max(0, Math.round((to - today) / 86400000)); // today counts, it isn't over yet
    return { name, goal, blocks, percent: Math.min(100, Math.max(0, Math.floor(((now - from) / (to - from)) * 100))),
      left: left ? `${left} ${left === 1 ? "day" : "days"} left` : done };
  };
  return [
    line("Week", "🎉", days(monday, addDays(monday, 5)), "weekend!"),
    line(new Intl.DateTimeFormat("en", { month: "long" }).format(today), "📅",
      days(dayStart(today.getFullYear(), today.getMonth(), 1), dayStart(today.getFullYear(), today.getMonth() + 1, 1)), ""),
    line(secondHalf ? "2nd half" : "1st half", "📜", weeks, "report card!"),
    line("School year", "🏖️", months, "summer holidays!"),
  ];
}

const PROGRESS_STYLE = `
  :host { display: block; }
  ha-card { padding: 14px 16px; color: var(--primary-text-color); container-type: inline-size; }
  .row { display: grid; grid-template-columns: 92px 1fr 28px 150px; align-items: center; gap: 12px; padding: 5px 0; }
  .name { font-weight: 600; }
  .line { display: flex; gap: 3px; height: 14px; }
  .block { position: relative; min-width: 0; border-radius: 4px; overflow: hidden; background: color-mix(in srgb, var(--c) 17%, transparent); }
  .block:first-child { border-radius: 8px 4px 4px 8px; } .block:last-child { border-radius: 4px 8px 8px 4px; }
  .block i { position: absolute; inset: 0 auto 0 0; background: var(--c); }
  .block.now { box-shadow: 0 0 0 2px color-mix(in srgb, var(--c) 55%, transparent); animation: pulse 2.4s ease-in-out infinite; }
  @keyframes pulse { 50% { box-shadow: 0 0 0 4px color-mix(in srgb, var(--c) 18%, transparent); } }
  @media (prefers-reduced-motion: reduce) { .block.now { animation: none; } }
  .goal { font-size: 1.15rem; text-align: center; filter: grayscale(1); opacity: .55; }
  .goal.reached { filter: none; opacity: 1; }
  .num { text-align: right; white-space: nowrap; font-variant-numeric: tabular-nums; }
  .num small { color: var(--secondary-text-color); margin-left: 6px; }
  @container (max-width: 620px) {
    .row { grid-template-columns: 1fr auto 22px; gap: 4px 8px; padding: 6px 0; }
    .name { order: 1; } .num { order: 2; } .goal { order: 3; } .line { order: 4; grid-column: 1 / -1; gap: 2px; height: 12px; }
  }`;
const LINE_HUES = [165, 200, 265, 325];

class SchoolProgressCard extends HTMLElement {
  setConfig(config) { this._config = config; this._minute = null; }

  set hass(_) {
    const minute = Math.floor(Date.now() / 60000);
    if (minute === this._minute) return;
    this._minute = minute;
    this._render();
  }

  getCardSize() { return 3; }
  getGridOptions() { return { columns: "full" }; }

  _render() {
    if (!this.shadowRoot) this.attachShadow({ mode: "open" }).innerHTML = `<style>${PROGRESS_STYLE}</style><ha-card><div id="body"></div></ha-card>`;
    const now = new Date();
    this.shadowRoot.getElementById("body").innerHTML = progressLines(now, this._config).map((l, i) => `
      <div class="row" style="--c:hsl(${LINE_HUES[i]} 65% 52%)">
        <div class="name">${esc(l.name)}</div>
        <div class="line" role="progressbar" aria-label="${esc(l.name)}" aria-valuenow="${l.percent}">${l.blocks.map((b) => {
          const done = Math.min(1, Math.max(0, (now - b.from) / (b.to - b.from)));
          return `<div class="block${done > 0 && done < 1 ? " now" : ""}" style="flex:${Math.round((b.to - b.from) / 86400000)}" title="${esc(b.label)}"><i style="width:${(done * 100).toFixed(1)}%"></i></div>`;
        }).join("")}</div>
        <div class="goal${l.percent === 100 ? " reached" : ""}">${l.goal}</div>
        <div class="num"><b>${l.percent} %</b><small>${esc(l.left)}</small></div>
      </div>`).join("");
  }
}

customElements.define("school-progress-card", SchoolProgressCard);
window.customCards.push({ type: "school-progress-card", name: "School progress", description: "Week, month, half and school year as progress lines" });

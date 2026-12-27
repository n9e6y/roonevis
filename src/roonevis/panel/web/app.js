// The panel holds no truth. Once a second it asks Python for the state and draws it.
"use strict";

const $ = (id) => document.getElementById(id);
const api = () => window.pywebview.api;

let state = null;
let view = "list"; // "list", "read" or "settings"
let choice = "local"; // always starts here: sending sound out must be her decision
let reading = null;
let drawn = ""; // what is on screen now, so that we redraw only when something changed

// Build an element. Text always goes in as text, never as HTML.
function el(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  for (const [name, value] of Object.entries(props)) {
    if (value === undefined || value === null || value === false) continue;
    if (name.startsWith("on")) node.addEventListener(name.slice(2), value);
    else if (name === "class") node.className = value;
    else if (name in node && name !== "list") node[name] = value;
    else node.setAttribute(name, value);
  }
  node.append(...children.flat(Infinity).filter((c) => c !== null && c !== undefined && c !== false));
  return node;
}

const button = (text, onclick, kind = "", more = {}) =>
  el("button", { type: "button", class: "button " + kind, onclick, "data-key": text, ...more }, text);
const link = (text, onclick, kind = "") =>
  el("button", { type: "button", class: "link " + kind, onclick, "data-key": text }, text);

function icon(path, colour, fill) {
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  for (const [k, v] of Object.entries({ width: 22, height: 22, viewBox: "0 0 22 22", "aria-hidden": "true",
    fill: fill ? colour : "none", stroke: fill ? "none" : colour, "stroke-width": 3, "stroke-linecap": "round", "stroke-linejoin": "round" })) svg.setAttribute(k, v);
  const p = document.createElementNS("http://www.w3.org/2000/svg", "path");
  p.setAttribute("d", path);
  svg.append(p);
  return svg;
}
const TICK = "M4 12l5 5L18 5", PLAY = "M6 3l13 8-13 8z", PAUSE = "M5 3h4v16H5zM13 3h4v16h-4z";

// Do something, then show the new state at once instead of waiting for the next second.
async function act(work) {
  try {
    await work();
  } catch (error) {
    console.error(error);
    notice("این کار انجام نشد. دوباره امتحان کنید.");
  }
  await refresh(true);
}

let noticeTimer;
function notice(text) {
  $("notice").textContent = text;
  $("notice").hidden = !text;
  clearTimeout(noticeTimer);
  if (text) noticeTimer = setTimeout(() => notice(""), 12000);
}

function ask(title, text, yes) {
  $("ask-title").textContent = title;
  $("ask-text").textContent = text;
  $("ask-yes").textContent = yes;
  const box = $("ask");
  return new Promise((resolve) => {
    $("ask-yes").onclick = () => box.close("yes");
    $("ask-no").onclick = () => box.close("");
    box.onclose = () => { const answer = box.returnValue === "yes"; box.returnValue = ""; resolve(answer); };
    box.showModal();
    $("ask-no").focus();
  });
}

// Adding recordings. Python calls these two when files are dropped.
window.adding = () => notice("در حال نگاه کردن به فایل‌ها…");
window.added = (answer) => {
  if (!answer) return notice("");
  const parts = [];
  if (answer.added) parts.push(`${count(answer.added)} اضافه شد.`);
  if (answer.known) parts.push(`${count(answer.known)} از قبل در فهرست بود.`);
  for (const s of answer.skipped.slice(0, 3)) parts.push(`\u2068${s.name}\u2069: ${FAILED[s.why]}.`);
  if (answer.skipped.length > 3) parts.push(`${count(answer.skipped.length - 3)} دیگر هم خوانده نشد.`);
  if (!parts.length) parts.push("فایل صوتی پیدا نشد.");
  notice(parts.join(" "));
  view = "list";
  refresh(true);
};
const chooseFiles = () => act(async () => window.added(await api().choose_files()));

// Estimates
const started = (f) => f.state === "waiting" && f.progress > 0;
function timeFor(f, engine) {
  const speed = state[engine].speed;
  return speed ? (f.seconds * (1 - f.progress)) / speed : null;
}
function total(files, engine) {
  let sum = 0;
  for (const f of files) {
    const t = timeFor(f, started(f) || f.state !== "waiting" ? f.engine : engine);
    if (t === null) return null;
    sum += t;
  }
  return sum;
}
const cost = (files) => files.reduce((sum, f) => sum + (f.seconds / 3600) * state.online.price, 0);

// List screens
function row(f, index) {
  const busy = f.state === "writing" || f.state === "preparing";
  let status, kind = "";
  if (f.state === "done") {
    status = link("خواندن متن", () => read(f.id), "strong");
    status.setAttribute("aria-label", `خواندن متن ${f.name}`);
    status.dataset.key = "read" + f.id;
  } else if (f.state === "preparing") status = "آماده شدن", kind = "now";
  else if (f.state === "writing") status = f.engine === "online" ? "منتظر جواب" : `${whole.format(Math.floor(f.progress * 100))}٪ نوشته شد`, kind = "now";
  else if (f.state === "failed") {
    const away = link("برداشتن", () => act(() => api().remove(f.id)), "quiet");
    away.setAttribute("aria-label", `برداشتن ${f.name}`);
    status = [FAILED[f.error] || FAILED.internal, el("br"), away];
    kind = "bad";
  }
  else if (f.state === "unknown") status = "نامشخص", kind = "bad";
  else if (state.running) status = "در نوبت", kind = "soft";
  else if (started(f)) status = `${whole.format(Math.floor(f.progress * 100))}٪، ادامه دارد`, kind = "soft";
  else {
    status = link("برداشتن", () => act(() => api().remove(f.id)), "quiet");
    status.setAttribute("aria-label", `برداشتن ${f.name}`);
    status.dataset.key = "remove" + f.id;
  }
  return el("li", { class: busy ? "busy" : "" },
    el("div", { class: "number" }, f.state === "done" ? el("span", { "aria-label": "نوشته شد" }, icon(TICK, "#1F3E9E")) : whole.format(index + 1)),
    el("div", { class: "title", title: f.name }, el("bdi", {}, f.name)),
    el("div", { class: "long" }, lasting(f.seconds)),
    el("div", { class: "status " + kind }, status),
    f.progress > 0 && f.state !== "done" && f.state !== "failed" && el("div", { class: "line" }, el("i", { style: `width:${f.progress * 100}%` })));
}

function book(title, under) {
  return el("section", { class: "book" },
    el("div", { class: "head" }, el("h1", {}, title), el("p", { class: "soft" }, under)),
    el("ol", { "data-scroll": "list" }, state.files.map(row)));
}

function startScreen() {
  return el("section", { class: "start" },
    el("h1", {}, "فایل‌های صوتی کلاس را اینجا بیندازید"),
    el("p", { class: "lead" }, "برنامه به آن‌ها گوش می‌دهد و متن فارسی‌شان را برایتان می‌نویسد."),
    el("div", { class: "do" }, button("انتخاب فایل‌ها", chooseFiles, "main big")),
    el("p", { class: "soft" }, "فایل ضبط گوشی، MP3، M4A، WAV و ویدیو هم قبول است."),
    el("p", { class: "soft" }, "تا وقتی خودتان «آنلاین» را انتخاب نکنید، صدایی از این کامپیوتر بیرون نمی‌رود."));
}

function option(engine, title, lines, usable) {
  return el("label", { class: "choice" + (usable ? "" : " off") },
    el("input", { type: "radio", name: "engine", checked: choice === engine && usable, disabled: !usable, "data-key": engine,
      onchange: () => { choice = engine; draw(); } }),
    el("span", {}, el("b", {}, title), lines));
}

function modelLines() {
  const { download, download_failed } = state.local;
  if (download !== null) return el("span", {}, `در حال دانلود فایل زبان فارسی: ${whole.format(download * 100)}٪`);
  return [
    el("span", {}, download_failed ? "دانلود نیمه‌کاره ماند. اینترنت را نگاه کنید و دوباره بزنید." : "یک بار باید فایل زبان فارسی دانلود شود. بعد از آن اینترنت لازم نیست."),
    button("دانلود", () => act(() => api().get_model()), "short"),
  ];
}

function chooseSide(waiting) {
  const { local, online } = state;
  if (choice === "online" && !online.ready) choice = "local";
  const movable = waiting.filter((f) => !started(f));
  const estimate = (engine) => {
    const t = total(waiting, engine);
    return t === null ? "زمان هنوز معلوم نیست" : about(t);
  };
  const soft = (text) => el("span", { class: "soft small" }, text);
  const begun = waiting.some(started);
  const go = choice === "online" && movable.length
    ? button(`فرستادن ${count(movable.length)} و شروع`, () => act(() => api().start("online")), "main")
    : button(begun ? "ادامهٔ نوشتن" : "شروع نوشتن", () => act(() => api().start(choice)), "main",
        { disabled: (!local.ready && waiting.some((f) => !started(f) || f.engine === "local")) || state.stopping });
  return el("aside", {},
    el("h2", {}, "کجا نوشته شود؟"),
    option("local", "روی همین کامپیوتر", local.ready
      ? [el("span", { class: "time" }, local.measuring ? "در حال اندازه‌گیری…" : estimate("local")), el("span", {}, "رایگان، بدون اینترنت"), soft("صدا از کامپیوتر شما بیرون نمی‌رود.")]
      : modelLines(), local.ready),
    option("online", "آنلاین", online.ready
      ? [el("span", { class: "time" }, estimate("online")), el("span", {}, dollars(cost(movable))), soft("صدا برای سرویس ElevenLabs فرستاده می‌شود.")]
      : soft("برای این کار، یک بار باید کلید سرویس را در تنظیمات وارد کرد."), online.ready),
    begun && el("p", { class: "soft small" }, "فایل نیمه‌کاره همان‌جا که شروع شده تمام می‌شود."),
    el("div", { class: "actions" }, go, link("افزودن فایل دیگر", chooseFiles)));
}

function workingSide(waiting, busy) {
  const other = busy && busy.engine === "online" ? "local" : "online";
  const move = waiting.filter((f) => !started(f) && f.engine !== other);
  const can = move.length && state[other].ready;
  const switchTo = async () => {
    if (other === "online" && !(await ask("صدا فرستاده شود؟",
      `${count(move.length)} برای سرویس ElevenLabs فرستاده می‌شود و ${dollars(cost(move))} هزینه دارد.`, "بله، بفرست"))) return;
    act(() => api().start(other));
  };
  return el("aside", {},
    busy && busy.engine === "local"
      ? [el("h2", {}, "آخرین جمله‌ها"), el("p", { class: "ruled" }, state.recent || "در حال گوش دادن…")]
      : [el("h2", {}, "فرستاده شد"), el("p", {}, "سرویس آنلاین دارد گوش می‌دهد. جواب هر فایل معمولاً چند دقیقه طول می‌کشد.")],
    el("p", { class: "soft" }, "اگر برنامه را ببندید یا لپ‌تاپ خاموش شود، چیزی از دست نمی‌رود. دفعهٔ بعد از همین‌جا ادامه می‌دهد."),
    state.battery && el("p", {}, "لپ‌تاپ به برق وصل نیست. بهتر است شارژر را بزنید."),
    el("div", { class: "actions" },
      button("توقف موقت", () => act(() => api().pause())),
      can && link(other === "online" ? `${count(move.length)} بعدی را آنلاین بنویس` : `${count(move.length)} بعدی را روی همین کامپیوتر بنویس`, switchTo, "strong")));
}

function problemSide(kind, waiting) {
  const p = PROBLEM[kind] || PROBLEM.crash;
  return el("aside", {},
    el("h2", { class: "bad" }, p.title),
    el("p", { style: "font-size:19px" }, p.text(waiting.length)),
    p.model && modelLines(),
    el("div", { class: "actions" },
      p.retry && button(p.retry, () => act(() => api().resume()), "main"),
      p.local && state.local.ready && button("نوشتن روی همین کامپیوتر", () => act(() => api().start("local")), p.retry ? "" : "main"),
      p.settings && button("رفتن به تنظیمات", () => go("settings"))));
}

function unknownSide(f) {
  return el("aside", {},
    el("h2", { class: "bad" }, "جواب نرسید"),
    el("p", { style: "font-size:19px" }, "فایل «", el("bdi", {}, f.name), "» فرستاده شد ولی جواب نرسید. شاید هزینه‌اش کم شده باشد."),
    el("p", { class: "soft" }, "اگر دوباره بفرستید، ممکن است دو بار حساب شود."),
    el("div", { class: "actions" },
      state.local.ready && button("نوشتن روی همین کامپیوتر", () => act(() => api().settle(f.id, "local")), "main"),
      button(`فرستادن دوباره، ${dollars(cost([f]))}`, () => act(() => api().settle(f.id, "online")))));
}

function doneSide(done) {
  const failed = state.files.length - done.length;
  const yellow = done.reduce((n, f) => n + f.marks, 0);
  return el("aside", {},
    failed ? el("h2", { class: "bad" }, `${count(failed)} نوشته نشد`) : el("h2", {}, "همه نوشته شد"),
    failed > 0 && el("p", {}, "دلیلش کنار نام فایل نوشته شده است. خود فایل صدا دست نخورده است."),
    done.length > 0 && el("p", { style: "font-size:19px" }, "متن‌ها در این پوشه‌اند: ", el("bdi", {}, state.folder)),
    yellow > 0 && el("p", { class: "soft" }, `${whole.format(yellow)} جا خوب شنیده نشده و زرد است. موقع خواندن می‌توانید همان‌جا را گوش کنید.`),
    el("div", { class: "actions" },
      button("افزودن فایل دیگر", chooseFiles, "main"),
      done.length > 0 && link("پاک کردن این فهرست (متن‌ها می‌مانند)", () => act(() => api().clear_finished()))));
}

function listScreen() {
  const files = state.files;
  if (!files.length) return [startScreen()];
  const done = files.filter((f) => f.state === "done");
  const waiting = files.filter((f) => f.state === "waiting");
  const busy = files.find((f) => f.state === "writing" || f.state === "preparing");
  const unknown = files.find((f) => f.state === "unknown");
  const soFar = done.length ? `${count(done.length)} نوشته شد، ` : "";

  if (unknown && !busy) return [book(`${soFar}${whole.format(1)} فایل نامشخص`, "باید تصمیم بگیرید"), unknownSide(unknown)];
  const left = [...waiting, ...(busy ? [busy] : [])]; // while it retries, one of them is busy for a moment
  if (state.hold && left.length) return [book(`${soFar}${count(left.length)} مانده`, "متوقف شده"), problemSide(state.hold.kind, left)];
  if (state.running && (busy || waiting.length)) {
    const time = total(left, "local");
    const nth = files.indexOf(busy) + 1;
    return [book(time === null ? "در حال نوشتن" : `${about(time)} مانده`,
      busy ? `فایل ${whole.format(nth)} از ${whole.format(files.length)}، ${busy.engine === "online" ? "آنلاین" : "روی همین کامپیوتر"}` : "در حال شروع"),
      workingSide(waiting, busy)];
  }
  if (waiting.length || busy) {
    return [book(state.stopping ? "در حال ذخیره و توقف" : `${soFar}${count(left.length)} آماده است`,
      `در مجموع ${lasting(left.reduce((s, f) => s + f.seconds, 0))}`), chooseSide(left)];
  }
  return [book(`${count(done.length)} نوشته شد`, `در مجموع ${lasting(done.reduce((s, f) => s + f.seconds, 0))}`), doneSide(done)];
}

// Reading
const sound = $("sound");
let triedCopy = false;

async function read(id) {
  const text = await api().transcript(id);
  if (!text) return;
  reading = { ...text, at: -1 };
  triedCopy = false;
  sound.src = text.sound || "";
  go("read");
}

// Some phone formats don't play in a window. Then ask Python for a copy that does.
sound.addEventListener("error", async () => {
  if (!reading || triedCopy || !reading.sound) return;
  triedCopy = true;
  const at = sound.wanted || 0;
  notice("در حال آماده کردن صدا…");
  const copy = await api().playable(reading.id);
  notice(copy ? "" : "صدای این فایل پخش نمی‌شود.");
  if (copy) { sound.src = copy; if (sound.wanted !== undefined) playFrom(at); }
});

function playFrom(seconds) {
  sound.wanted = Math.max(0, seconds);
  sound.currentTime = sound.wanted;
  sound.play().catch(() => {});
}

function readScreen() {
  const yellows = [];
  const parts = reading.paragraphs.map((p) => el("div", { class: "part" },
    el("button", { type: "button", class: "link", "aria-label": `پخش از ${clock(p.start)}`, onclick: () => playFrom(p.start) }, clock(p.start)),
    el("p", {}, p.runs.map((r, i) => {
      const space = i ? " " : "";
      if (r.at === null || r.at === undefined) return space + r.text;
      // A link, because a button can't wrap over two lines.
      const spot = el("a", { href: "#", role: "button", class: "yellow", title: YELLOW[r.reason], onclick: (e) => { e.preventDefault(); show(yellows.indexOf(spot)); } },
        r.text || `[${YELLOW[r.reason]}]`);
      spot.at = r.at;
      yellows.push(spot);
      return [space, spot];
    }))));

  function show(index) {
    if (!yellows.length) return;
    yellows[reading.at]?.classList.remove("now");
    reading.at = (index + yellows.length) % yellows.length;
    const spot = yellows[reading.at];
    spot.classList.add("now");
    spot.scrollIntoView({ block: "center" });
    playFrom(spot.at - 2);
  }

  const play = el("button", { type: "button", class: "play", "aria-label": "پخش", onclick: () => (sound.paused ? sound.play().catch(() => {}) : sound.pause()) }, icon(PLAY, "#fff", true));
  const bar = el("input", { type: "range", min: 0, max: Math.floor(reading.seconds), step: 1, value: 0, "aria-label": "جای پخش", oninput: () => { sound.wanted = sound.currentTime = Number(bar.value); } });
  const now = el("span", {}, clock(0));
  sound.ontimeupdate = () => { bar.value = sound.currentTime; now.textContent = clock(sound.currentTime); };
  sound.onplay = sound.onpause = () => {
    play.replaceChildren(icon(sound.paused ? PLAY : PAUSE, "#fff", true));
    play.setAttribute("aria-label", sound.paused ? "پخش" : "توقف");
  };
  const file = (work) => async () => { if (!(await work(reading.id))) notice("فایل متن سر جایش نیست. شاید جابه‌جا یا پاک شده باشد."); };

  return [el("section", { class: "read" },
    el("div", { class: "head" },
      el("div", {}, el("h1", {}, el("bdi", {}, reading.name)),
        el("p", { class: "soft" }, yellows.length ? `${whole.format(yellows.length)} جای زرد را برنامه خوب نشنیده است. رویشان بزنید و گوش کنید.` : "برنامه جای نامطمئنی پیدا نکرد.")),
      el("div", { class: "row" }, button("نشان دادن در پوشه", file((id) => api().show_text(id))), button("باز کردن فایل متن", file((id) => api().open_text(id)), "main"))),
    el("div", { class: "page" }, el("div", { class: "sheet" }, parts)),
    reading.sound
      ? el("div", { class: "player" }, play, now, bar, el("span", { class: "soft" }, clock(reading.seconds)), yellows.length > 0 && link("جای زرد بعدی", () => show(reading.at + 1), "strong"))
      : el("div", { class: "player" }, "فایل صدا جابه‌جا شده است، پس پخش نمی‌شود. متن سر جایش است."))];
}

// Settings
function settingsScreen() {
  const { local, online } = state;
  const section = (title, ...items) => el("section", {}, el("h2", {}, title), el("div", {}, items));
  const item = (text, control) => el("div", { class: "item" }, el("div", {}, text), control);

  const localItem = !local.ready ? item(modelLines(), "")
    : item(local.measuring ? "در حال اندازه‌گیری…" : local.speed ? ["این لپ‌تاپ هر یک ساعت صدا را در ", el("b", {}, about(3600 / local.speed)), " می‌نویسد."] : "سرعت اندازه‌گیری نشد.",
        button("اندازه‌گیری دوباره", () => act(() => api().measure()), "short", { disabled: local.measuring || state.running }));

  const keyBox = el("input", { type: "password", id: "key", autocomplete: "off", dir: "ltr", "data-key": "key" });
  const keyItem = online.ready
    ? item(["کلید ElevenLabs ذخیره شده است.", el("br"), el("span", { class: "soft" }, "کلید در بخش امن ویندوز نگه‌داری می‌شود.")],
        button("پاک کردن کلید", () => act(() => api().forget_key()), "short"))
    : item([el("label", { htmlFor: "key" }, "کلید ElevenLabs"), el("br"), el("span", { class: "soft" }, "کلید در بخش امن ویندوز نگه‌داری می‌شود.")],
        el("div", { class: "row" }, keyBox, button("ذخیرهٔ کلید", () => act(async () => { if (!(await api().save_key(keyBox.value))) notice("کلید ذخیره نشد."); }), "short")));

  const cap = el("input", { type: "text", inputMode: "decimal", id: "cap", value: whole.format(online.cap), style: "width:110px;text-align:center", "data-key": "cap",
    onchange: () => {
      const n = Number(cap.value.replace(/[۰-۹]/g, (d) => "۰۱۲۳۴۵۶۷۸۹".indexOf(d)).replace("٫", "."));
      if (cap.value.trim() && n >= 0 && n <= 1000) act(() => api().set_cap(n));
      else { notice("سقف هزینه باید عددی بین ۰ و ۱۰۰۰ باشد."); cap.value = whole.format(online.cap); }
    } });

  return [el("section", { class: "settings" }, el("div", {},
    el("h1", {}, "تنظیمات"),
    section("محل متن‌ها", item(["متن‌ها در این پوشه ذخیره می‌شوند:", el("br"), el("bdi", { dir: "ltr" }, state.folder)], button("عوض کردن پوشه", () => act(() => api().choose_folder()), "short"))),
    section("روی همین کامپیوتر", localItem),
    section("آنلاین", keyItem, item([el("label", { htmlFor: "cap" }, "سقف هزینه در ماه (دلار)"), el("br"),
      el("span", { class: "soft" }, `این ماه ${online.spent ? dollars(online.spent) : "چیزی"} خرج ${online.spent ? "شده" : "نشده"}. به سقف که برسد، برنامه چیزی نمی‌فرستد.`)], cap)),
    el("p", { class: "soft small", style: "padding-top:16px" }, `نسخهٔ ${state.version.replace(/\d/g, (d) => whole.format(d))}`)))];
}

// Drawing
function go(where) {
  view = where;
  if (where !== "read") { sound.pause(); reading = null; }
  drawn = "";
  draw();
}

function draw() {
  if (!state) return;
  // The reading screen never changes by itself, and redrawing it would lose her place.
  const key = view === "read" ? "read" + reading.id : JSON.stringify([view, choice, state]);
  if (key === drawn) return;
  // Don't take a field away while she is typing in it.
  if (view === "settings" && drawn && document.activeElement?.tagName === "INPUT") return;
  drawn = key;
  const focus = document.activeElement?.dataset?.key;
  const scroll = document.querySelector("[data-scroll]")?.scrollTop;
  $("main").replaceChildren(...(view === "read" ? readScreen() : view === "settings" ? settingsScreen() : listScreen()));
  if (focus) [...document.querySelectorAll("[data-key]")].find((n) => n.dataset.key === focus)?.focus({ preventScroll: true });
  if (scroll) { const list = document.querySelector("[data-scroll]"); if (list) list.scrollTop = scroll; }
  $("go").textContent = view === "list" ? "تنظیمات" : "برگشت به فهرست";
  $("demo").hidden = !state.demo;
}

let asking = false;
async function refresh(now = false) {
  if (asking && !now) return;
  asking = true;
  try {
    state = await api().state();
    draw();
  } catch (error) {
    console.error(error);
  } finally {
    asking = false;
  }
}

$("go").onclick = () => go(view === "list" ? "settings" : "list");
let leaving;
document.addEventListener("dragover", (e) => {
  e.preventDefault();
  document.body.classList.add("dropping");
  clearTimeout(leaving);
  leaving = setTimeout(() => document.body.classList.remove("dropping"), 300);
});
document.addEventListener("drop", (e) => e.preventDefault());

function begin() { refresh(); setInterval(refresh, 1000); }
if (window.pywebview?.api?.state) begin();
else window.addEventListener("pywebviewready", begin, { once: true });

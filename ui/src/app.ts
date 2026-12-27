// The panel holds no truth. Once a second it asks Python for the state and draws it.

const CROWD = 7; // more recordings than this don't fit in the window: then the list scrolls

type View = "list" | "read" | "guide" | "settings";

const api = (): PanelApi => window.pywebview!.api;

let state: PanelState | null = null;
let view: View = "list";
let choice: Engine = "local"; // always starts here: sending sound out must be her decision
let capTyped: string | null = null; // the limit she typed but didn't save yet
let lastPlace = ""; // the lines of the last choice, so they can move to the new one
let reading: (Transcript & { spot: number }) | null = null;
let drawn = ""; // what is on screen now, so that we redraw only when something changed

// Do something, then show the new state at once instead of waiting for the next second.
async function act(work: () => Promise<unknown>): Promise<void> {
  try {
    await work();
  } catch (error) {
    console.error(error);
    notice(say().failedAction);
  }
  await refresh(true);
}

let noticeTimer: number | undefined;
function notice(text: string): void {
  $("notice").textContent = text;
  $("notice").hidden = !text;
  clearTimeout(noticeTimer);
  if (text) noticeTimer = window.setTimeout(() => notice(""), 12000);
}

function ask(title: string, facts: string[], text: string, yes: string, no: string): Promise<boolean> {
  $("ask-title").textContent = title;
  $("ask-facts").replaceChildren(...facts.map((fact) => el("span", {}, fact)));
  $("ask-text").textContent = text;
  $("ask-yes").textContent = yes;
  $("ask-no").textContent = no;
  const box = $<HTMLDialogElement>("ask");
  return new Promise((resolve) => {
    $("ask-yes").onclick = () => box.close("yes");
    $("ask-no").onclick = () => box.close("");
    box.onclose = () => { const answer = box.returnValue === "yes"; box.returnValue = ""; resolve(answer); };
    box.showModal();
    $("ask-no").focus();
  });
}

// Adding recordings. Python calls these two when files are dropped.
window.adding = () => notice(say().looking);
window.added = (answer) => {
  if (!answer) return notice("");
  const w = say(), parts: string[] = [];
  if (answer.added) parts.push(w.wasAdded(answer.added));
  if (answer.known) parts.push(w.wasKnown(answer.known));
  for (const s of answer.skipped.slice(0, 3)) parts.push(`\u2068${s.name}\u2069: ${w.failed[s.why]}`);
  if (answer.skipped.length > 3) parts.push(w.moreSkipped(answer.skipped.length - 3));
  notice(parts.join(" ") || w.nothingFound);
  go("list");
  refresh(true);
};
const chooseFiles = () => act(async () => window.added(await api().choose_files()));
const openFolder = () => act(async () => { if (!(await api().open_folder())) notice(say().noFolderYet); });

// Estimates
const started = (f: Recording) => f.state === "waiting" && f.progress > 0;
function timeFor(f: Recording, engine: Engine): number | null {
  const speed = state![engine].speed;
  return speed ? (f.seconds * (1 - f.progress)) / speed : null;
}
function total(files: Recording[], engine: Engine): number | null {
  let sum = 0;
  for (const f of files) {
    const t = timeFor(f, started(f) || f.state !== "waiting" ? f.engine : engine);
    if (t === null) return null;
    sum += t;
  }
  return sum;
}
const cost = (files: Recording[]) => files.reduce((sum, f) => sum + (f.seconds / 3600) * state!.online.price, 0);
const lengthOf = (files: Recording[]) => files.reduce((sum, f) => sum + f.seconds, 0);

// Every screen is a stage with a bar under it: the list and its drawing, the panel, and in the bar the next thing to do.

interface Look { kind?: keyof typeof STATUS; words: Child; bar?: number; read?: boolean; remove?: boolean; retry?: string }

function row(f: Recording, look: Look, drawn?: SVGSVGElement): HTMLElement {
  const w = say();
  return el("li", {},
    el("div", { class: "who" },
      el("div", {}, fileName(f.name), el("span", { class: `state ${look.kind ?? ""}` }, look.kind && icon(STATUS[look.kind]), look.words)),
      look.read && link(w.read, () => read(f.id), "read", { "aria-label": `${w.read}: ${f.name}`, "data-key": `read${f.id}` }),
      look.remove && el("button", { type: "button", class: "remove", title: w.remove, "aria-label": `${w.remove}: ${f.name}`, "data-key": `remove${f.id}`,
        onclick: () => act(() => api().remove(f.id)) }, icon(CROSS))),
    look.retry && el("div", { class: "why" }, el("span", {}, look.retry),
      button(w.retry, () => act(() => api().retry(f.id)), "outlined", { "aria-label": `${w.retry}: ${f.name}`, "data-key": `retry${f.id}` })),
    drawn,
    look.bar ? el("i", { class: "line", style: `width:${look.bar * 100}%` }) : null);
}

function lookOf(f: Recording): Look {
  const w = say();
  switch (f.state) {
    case "done": return { kind: "done", words: w.isDone, read: true };
    case "preparing": return { kind: "now", words: w.preparing, bar: f.progress };
    case "writing": return { kind: "now", words: f.engine === "online" ? w.awaiting : w.soFarOf(f.progress, f.seconds), bar: f.engine === "online" ? 0 : f.progress };
    case "failed": return { kind: "bad", words: w.notWritten, retry: w.failed[f.error!] ?? w.failed.internal, remove: true };
    case "unknown": return { kind: "bad", words: w.noReply };
    case "waiting": return started(f) ? { kind: "stop", words: w.soFarOf(f.progress, f.seconds), bar: f.progress } : { kind: "wait", words: w.queued(f.seconds), remove: !state!.running };
  }
}

// What one recording looks like in the drawing: `middle` and `high` are its place in it.
type Lines = [string, string][];
const wordsOf = (f: Recording, middle: number, high: number, to: number, showDoubts: boolean): Lines => {
  const rows = 1.5 + Math.min(1.5, f.seconds / 3600) * (0.7 + 0.3 * rnd(f.id, 1));
  const { plain, doubtful } = writing(f.id, middle, rows, high * 0.15, 0, to, showDoubts ? Math.min(0.3, (f.marks * 60) / Math.max(60, f.seconds) / 4) : 0);
  return [["doubt-back", doubtful], ["word", doubtful + plain]];
};
const waitingOf = (f: Recording, middle: number, high: number): Lines =>
  [["wait", waves(f.id, middle, high * 0.38, Math.max(4, Math.min(26, Math.round(f.seconds / 204))), 0, 0.34)]];

type Special = (f: Recording, middle: number, high: number, crowd: boolean) => Lines | null;

// In a long list every row carries its own small drawing, because the rows scroll.
function stage(files: Recording[], look: (f: Recording) => Look, special: Special, wordsTo: number, panel: Child, whole?: string): HTMLElement {
  const crowd = files.length > CROWD, high = crowd ? 160 : Math.min(260, 1000 / files.length);
  const lines = (f: Recording, middle: number): Lines => special(f, middle, high, crowd)
    ?? (f.state === "done" ? wordsOf(f, middle, high, wordsTo, wordsTo > 0.5) : f.state === "waiting" && whole === undefined ? waitingOf(f, middle, high) : []);
  const middle = (i: number) => ((i + 0.5) / files.length) * 1000;
  return el("div", { class: `stage ${crowd ? "crowd" : ""}` },
    el("ul", { class: "list", "aria-label": say().list, "data-scroll": "list", tabIndex: crowd ? 0 : -1 },
      files.map((f) => row(f, look(f), crowd && whole === undefined ? drawing("0 0 1000 160", lines(f, 80)) : undefined))),
    !crowd && drawing("0 0 1000 1000", files.flatMap((f, i) => lines(f, middle(i)))),
    whole !== undefined && moving(whole),
    panel);
}

// The lines run over to the place she chooses. Only then: a changed list appears at once.
function moving(d: string): SVGSVGElement {
  const picture = drawing("0 0 1000 1000", [["wave", d]]), line = picture.querySelector("path");
  const before = lastPlace;
  lastPlace = d;
  if (line && before !== d && before.length && before.split("Q").length === d.split("Q").length) {
    line.setAttribute("d", before);
    requestAnimationFrame(() => requestAnimationFrame(() => { line.classList.add("moves"); line.setAttribute("d", d); }));
  }
  return picture;
}

const bar = (left: Child, main: Child) => el("div", { class: "bar" }, el("div", { class: "side" }, left), main);
const summary = (files: Recording[], tag: "h1" | "h2") => el(tag, { class: "sum" }, el("span", {}, count(files.length)), el("span", {}, lasting(lengthOf(files))));
const plus = (text: string, kind = "") => el("button", { type: "button", class: `plus ${kind}`, "data-key": "add", onclick: chooseFiles }, icon(PLUS, 15), text);

function time(seconds: number | null, tail: string, tag: "h1" | "span" | "div" = "span"): HTMLElement {
  const w = say(), big = seconds === null ? null : large(seconds);
  if (big) return el(tag, { class: "time" }, el("span", {}, upper(w.about)), el("b", {}, big.n), el("span", {}, `${big.unit} ${tail}`.trim()));
  return el(tag, { class: "time words" }, seconds === null ? w.noTimeYet : `${upper(w.underMinute)} ${tail}`.trim());
}

function startScreen(): Child[] {
  const w = say();
  return [el("div", { class: "start" },
    el("h1", { class: "side" }, el("span", { class: "calm" }, w.startTitle), el("span", { class: "over" }, w.startDrop)),
    story(),
    el("div", { class: "side do" }, button(w.chooseFiles, chooseFiles, "main"), el("p", {}, w.startFormats, el("br"), w.startPrivacy)))];
}

function chooseScreen(files: Recording[], waiting: Recording[]): Child[] {
  const { local, online, stopping } = state!, w = say(), isOnline = choice === "online";
  const place = (engine: Engine, title: string, usable: boolean, lines: Child) => el("label", { class: `place ${engine} ${usable ? "" : "off"}` },
    el("span", { class: "pick" }, el("input", { type: "radio", name: "where", checked: choice === engine, disabled: !usable, "data-key": engine,
      onchange: () => { choice = engine; draw(); } }), title), lines);
  const go = isOnline ? button(w.sendAndBegin(waiting.length), () => begin("online"), "main", { "data-key": "go", disabled: stopping })
    : button(stopping ? w.saving : w.begin, () => begin("local"), "main", { "data-key": "go", disabled: stopping || !local.ready });
  return [
    stage(files, (f) => (f.state === "waiting" ? { words: minutes(f.seconds), remove: true } : lookOf(f)), () => null, 0.42,
      el("div", { class: "panel", role: "radiogroup", "aria-label": w.where },
        place("local", w.here, true, local.ready
          ? [local.measuring ? el("span", { class: "time words" }, w.measuring) : time(total(waiting, "local"), ""), el("span", { class: "cost" }, w.free), el("span", {}, w.hereSound)]
          : el("span", {}, w.hereLater)),
        place("online", w.online, online.ready, online.ready
          ? [time(total(waiting, "online"), ""), el("span", { class: "cost" }, upper(dollars(cost(waiting)))), el("span", {}, w.onlineSound)]
          : el("span", {}, w.onlineNoKey))),
      toPlace(files, files.length, isOnline ? 750 : 250)),
    bar([summary(waiting, "h1"), plus(w.addMore, "last")], go)];
}

// Sending is chosen again each time, so the choice goes back to this computer.
const begin = (engine: Engine) => { choice = "local"; act(() => api().start(engine)); };

function workingScreen(files: Recording[], left: Recording[], busy: Recording | undefined): Child[] {
  const w = say(), { running, stopping, recent, battery } = state!;
  const lead = busy ?? left.find(started) ?? left[0], paused = !running;
  const others = left.filter((f) => f !== lead && !started(f) && f.engine !== lead.engine);
  const elsewhere = (engine: Engine) => left.filter((f) => f !== busy && !started(f) && f.engine !== engine);
  // Offer the other place. If everything is already going there, offer the way back.
  let other: Engine = lead.engine === "online" ? "local" : "online";
  if (!elsewhere(other).length) other = lead.engine;
  const move = elsewhere(other);
  const toSend = left.filter((f) => f !== busy && f.engine === "online").length;
  const switchTo = async () => {
    if (other === "online" && !(await ask(w.askTitle(move.length), [upper(about(total(move, "online") ?? 0)), upper(dollars(cost(move)))],
      [w.askText(move.length), lead.engine === "local" ? w.askStays : ""].join(" ").trim(), w.askYes(move.length), w.askNo))) return;
    begin(other);
  };
  const now = stopping ? w.saving : paused ? w.paused : busy ? w.nth(files.indexOf(busy) + 1, files.length) : w.starting;
  // The end of the last sentence is black, what came before it is grey.
  const cut = Math.max(...[". ", "؟ ", "! "].map((end) => recent.lastIndexOf(end))) + 1;
  return [
    battery && running && el("div", { class: "strip side", role: "status" }, batterySign(), w.battery),
    stage(files, lookOf, (f, middle, high, crowd) => {
      if (f !== lead) return null;
      const kind = paused ? "wait" : "wave";
      return [[kind, crowd ? waves(f.id, middle, high * 0.46, 30, 0, 0.98) : river(f.id, middle, high * 0.44, 60, 750, 98)]];
    }, 0.42,
      el("div", { class: "panel" },
        el("div", {}, time(total(left, "local"), w.left, "h1"), el("span", { class: "now" }, now),
          el("span", {}, lead.engine === "online" ? w.online : w.hereFree),
          others.length > 0 && el("span", {}, lead.engine === "local" ? w.othersOnline(others.length) : w.othersHere(others.length))),
        el("div", { class: `latest ${paused ? "" : "on"}` }, el("h2", {}, w.latest),
          busy?.engine === "online" // only then: between two recordings nothing is busy, and nothing was sent
            ? el("p", { class: "live" }, w.serviceListens)
            : recent ? el("div", { class: "live", lang: "fa", dir: "rtl" }, cut > 0 && el("span", { class: "old" }, recent.slice(0, cut)),
                el("span", {}, recent.slice(cut).trim(), el("i", { class: "caret" })))
              : el("p", { class: "live" }, paused ? "" : w.listening)))),
    bar([el("p", {}, w.safe), move.length > 0 && state![other].ready && !stopping && link(other === "online" ? w.restOnline : w.restHere, switchTo, "last")],
      paused ? button(toSend ? w.sendAndGoOn(toSend) : w.goOn, () => act(() => api().resume()), "main", { "data-key": "go", disabled: stopping })
        : button(w.pause, () => act(() => api().pause()), "main", { "data-key": "go" }))];
}

interface Alarm { title: string; what: string; kept: string; next: string; loading?: number; mark?: string; ways: [string, () => void][] }

function alarmScreen(files: Recording[], left: Recording[], alarm: Alarm, look: (f: Recording) => Look, special: Special): Child[] {
  const [main, ...rest] = alarm.ways;
  return [
    stage(files, look, special, 0.42, el("section", { class: "panel alarm", role: "alert", "data-scroll": "alarm" },
      sign(alarm.mark ?? ALERT), el("h1", {}, alarm.title), el("p", {}, alarm.what),
      alarm.loading !== undefined && el("div", { class: "load" },
        el("div", { role: "progressbar", "aria-valuemin": 0, "aria-valuemax": 100, "aria-valuenow": Math.floor(alarm.loading * 100), "aria-label": alarm.title },
          el("i", { style: `width:${alarm.loading * 100}%` })), el("span", {}, say().language.part(alarm.loading))),
      el("p", { class: "point" }, icon(TICK, 18), el("span", {}, alarm.kept)),
      el("p", { class: "point" }, icon(ONWARD, 18, "flow"), el("span", {}, alarm.next)),
      el("div", { class: "ways" }, rest.map(([text, work]) => button(text, work, "outlined"))))),
    bar(summary(left, "h2"), main && button(main[0], main[1], "main", { "data-key": "go" }))];
}

function languageScreen(files: Recording[], left: Recording[]): Child[] {
  const w = say().language, { download, download_failed } = state!.local, loading = download !== null;
  const ways: [string, () => void][] = [loading ? [w.stop, () => act(() => api().stop_model())] : [w.download, () => act(() => api().get_model())]];
  if (!loading && state!.online.ready && !left.some(started)) ways.push([w.online, () => { choice = "online"; draw(); }]);
  return alarmScreen(files, left, {
    title: loading ? w.loading : download_failed ? w.failed : w.title, what: w.what, kept: w.kept(left.length),
    next: loading ? w.nextLoading : download_failed ? w.nextFailed : w.next, loading: download ?? undefined, mark: loading ? ARRIVING : undefined, ways,
  }, lookOf, () => null);
}

function problemScreen(files: Recording[], left: Recording[], kind: Trouble): Child[] {
  const w = say(), p = w.trouble[kind] ?? w.trouble.crash, broken = left[0];
  const words = kind === "offline" || kind === "disk" || kind === "folder" || kind === "crash" ? w.halted : w.notSent;
  const does: Record<Way, [string, () => void]> = {
    retry: [p.retry ?? w.retry, () => act(() => api().resume())],
    local: [w.writeRestHere, () => begin("local")],
    settings: [p.settings ?? w.toSettings, () => go("settings")],
  };
  const ways = (WAYS_OUT[kind] ?? ["retry"]).filter((way) => way !== "local" || state!.local.ready);
  return alarmScreen(files, left, { title: p.title, what: p.what(left.length, limit(state!.online.cap)), kept: p.kept, next: p.next, ways: ways.map((way) => does[way]) },
    (f) => (f === broken ? { kind: "stop", words, bar: f.engine === "local" ? f.progress : 0 } : { ...lookOf(f), remove: false }),
    (f, middle, high, crowd) => {
      if (f !== broken) return null;
      if (crowd) return [["broken", "M1000 80H20"]];
      return words === w.notSent ? [["broken", missing(middle, 500, 0)]]
        : [["wave", river(f.id, middle, high * 0.44, 60, 500, 98, 0.5)], ["broken", missing(middle, 500, 0.56)]];
    });
}

function unknownScreen(files: Recording[], f: Recording): Child[] {
  const w = say().noAnswer, price = dollars(cost([f]));
  const ways: [string, () => void][] = [[w.again(price), () => act(() => api().settle(f.id, "online"))]];
  if (state!.local.ready) ways.unshift([w.here, () => act(() => api().settle(f.id, "local"))]);
  return alarmScreen(files, [f], { title: w.title(files.indexOf(f) + 1), what: w.what(price), kept: w.kept, next: w.next, ways },
    (one) => ({ ...lookOf(one), remove: false }),
    (one, middle, high, crowd) => one !== f ? null : crowd ? [["broken", "M1000 80H20"]]
      : [["wave", river(f.id, middle, high * 0.44, 60, 500, 98, 0.8)], ["broken", missing(middle, 500, 0.86)]]);
}

function doneScreen(files: Recording[], done: Recording[]): Child[] {
  const w = say(), bad = files.length - done.length, doubts = done.reduce((n, f) => n + f.marks, 0);
  return [
    stage(files, (f) => (f.state === "done" && f.marks ? { ...lookOf(f), words: w.doubts(f.marks) } : lookOf(f)), () => null, 0.95,
      el("div", { class: "panel" },
        el("div", { class: "end" }, el("h1", {}, bad ? w.someWritten(done.length, bad) : w.allWritten),
          done.length ? [el("span", {}, w.savedIn), path(state!.folder)] : el("span", {}, w.notWrittenWhy)),
        done.length > 0 && el("div", { class: doubts ? "tint" : "" },
          doubts > 0 && el("span", { class: "time" }, el("b", {}, whole(doubts)), el("span", {}, w.doubtPlaces(doubts))),
          el("span", {}, doubts ? w.doubtNote : w.noDoubts)))),
    done.length
      ? bar([plus(w.addMore, "text"), link(w.clearList, () => act(() => api().clear_finished())), el("span", { class: "soft" }, w.clearNote)],
          button(w.openFolder, openFolder, "main", { "data-key": "go" }))
      : bar(summary(files, "h2"), button(w.addMore, chooseFiles, "main", { "data-key": "go" }))];
}

function listScreen(): Child[] {
  const { files, hold, running, local, online } = state!;
  if (!files.length) return startScreen();
  if (!online.ready) choice = "local";
  const busy = files.find((f) => f.state === "writing" || f.state === "preparing");
  const left = files.filter((f) => f === busy || f.state === "waiting"); // while it retries, one of them is busy for a moment
  const unknown = files.find((f) => f.state === "unknown");
  if (unknown && !busy) return unknownScreen(files, unknown);
  if (!left.length) return doneScreen(files, files.filter((f) => f.state === "done"));
  if (hold && hold.kind !== "no_model") return problemScreen(files, left, hold.kind);
  if (!running && !local.ready && choice === "local") return languageScreen(files, left);
  if (running || busy || left.some(started)) return workingScreen(files, left, busy);
  return chooseScreen(files, left);
}

// Reading
const sound = $<HTMLAudioElement>("sound");
let wanted: number | undefined; // where she asked to listen, also before the sound is ready
let triedCopy = false;

async function read(id: number): Promise<void> {
  const text = await api().transcript(id);
  if (!text) return;
  reading = { ...text, spot: -1 };
  triedCopy = false;
  wanted = undefined;
  sound.src = text.sound ?? "";
  go("read");
}

// Some phone formats don't play in a window. Then ask Python for a copy that does.
sound.addEventListener("error", async () => {
  if (!reading || triedCopy || !reading.sound) return;
  triedCopy = true;
  const id = reading.id, at = wanted;
  notice(say().preparingSound);
  const copy = await api().playable(id);
  notice(copy ? "" : say().cantPlay);
  if (!copy || reading?.id !== id) return; // she may have opened another text meanwhile
  sound.src = copy;
  if (at !== undefined) playFrom(at);
});

function playFrom(seconds: number): void {
  wanted = Math.max(0, seconds);
  sound.currentTime = wanted;
  sound.play().catch(() => {});
}

function readScreen(): Child[] {
  const w = say(), text = reading!;
  const doubts: { node: HTMLElement; tick: HTMLElement; at: number }[] = [];
  const place = (at: number) => `${Math.max(0, Math.min(100, (at / text.seconds) * 100))}%`;
  const parts = text.paragraphs.map((p) => el("div", { class: "part" },
    el("button", { type: "button", "aria-label": w.playFrom(clock(p.start)), onclick: () => playFrom(p.start) }, clock(p.start)),
    el("p", { lang: "fa", dir: "rtl" }, p.runs.map((r, i): Child => {
      const space = i ? " " : "";
      if (r.at === null) return space + r.text;
      const index = doubts.length;
      // A link, because a button can't wrap over two lines.
      const node = el("a", { href: "#", role: "button", class: "doubt", title: `${w.doubt[r.reason!]}${lang === "fa" ? "،" : ","} ${w.clickToHear}`, onclick: (e: Event) => { e.preventDefault(); show(index); } },
        r.text || el("span", { lang, dir: "auto" }, `[${w.doubt[r.reason!]}]`), "\u2060", doubtSign());
      doubts.push({ node, tick: el("b", { style: `top:${place(r.at)}` }), at: r.at });
      return [space, node];
    }))));

  const counter = el("span", { class: "counter" }, whole(doubts.length));
  function show(index: number, listen = true): void {
    if (!doubts.length) return;
    const mark = (on: boolean) => { for (const n of [doubts[text.spot]?.node, doubts[text.spot]?.tick]) n?.classList.toggle("now", on); };
    mark(false);
    text.spot = (index + doubts.length) % doubts.length;
    mark(true);
    counter.textContent = `${whole(text.spot + 1)} / ${whole(doubts.length)}`;
    doubts[text.spot].node.scrollIntoView({ block: "center" });
    if (listen) playFrom(doubts[text.spot].at - 2);
  }

  const play = el("button", { type: "button", class: "play", onclick: () => (sound.paused ? sound.play().catch(() => {}) : sound.pause()) });
  const seek = el("input", { type: "range", dir: "ltr", min: 0, max: Math.floor(text.seconds), step: 1, value: 0, "aria-label": w.position, "aria-orientation": "vertical",
    oninput: () => { wanted = sound.currentTime = Number(seek.value); showTime(); } });
  const now = el("span"), handle = el("div", { class: "handle", "aria-hidden": "true" }, now);
  const wave = ribbon(text.id);
  const picture = svg("0 0 380 1000", [["path", { class: "wait", d: wave }], ["path", { class: "wave heard", d: wave }]], { preserveAspectRatio: "none" });
  const heard = picture.querySelector<SVGPathElement>(".heard")!;
  function showTime(): void {
    const at = place(sound.currentTime);
    seek.value = String(sound.currentTime);
    seek.setAttribute("aria-valuetext", clock(sound.currentTime));
    handle.style.top = at;
    heard.style.clipPath = `polygon(0 0, 100% 0, 100% ${at}, 0 ${at})`;
    now.textContent = clock(sound.currentTime);
  }
  const showPlay = () => {
    play.replaceChildren(playIcon(sound.paused));
    play.setAttribute("aria-label", sound.paused ? w.play : w.stopPlaying);
  };
  sound.ontimeupdate = showTime;
  sound.onplay = sound.onpause = showPlay;
  showTime();
  showPlay();

  if (text.spot >= 0) requestAnimationFrame(() => show(text.spot, false)); // after changing the language
  const file = (work: (id: number) => Promise<boolean>) => async () => { if (!(await work(text.id))) notice(w.textGone); };
  return [el("div", { class: "reading" },
    el("section", {},
      el("div", { class: "side head" }, el("h1", {}, el("bdi", {}, text.name)),
        link(w.openText, file((id) => api().open_text(id))), link(w.showInFolder, file((id) => api().show_text(id)))),
      el("div", { class: "page", tabIndex: 0, role: "group", "aria-label": w.text }, el("div", { class: "sheet", dir: "rtl" }, parts))),
    text.sound
      ? el("aside", { class: "player", "aria-label": w.play },
          el("div", { class: "track" }, picture, doubts.map((d) => d.tick), handle, seek),
          el("div", { class: "keys" }, play, doubts.length
            ? el("button", { type: "button", class: "next", onclick: () => show(text.spot + 1) }, el("span", {}, w.nextDoubt), counter)
            : el("p", {}, w.noDoubts)))
      : el("aside", { class: "player" }, el("p", {}, w.soundMoved)))];
}

// Settings
function settingsScreen(): Child[] {
  const { local, online, folder, version, running } = state!, w = say();
  const section = (title: string, ...items: Child[]) => el("section", { class: "side" }, el("h2", {}, title), items);
  const { download, download_failed } = local;

  const keyBox = el("input", { type: "password", id: "key", autocomplete: "off", dir: "ltr", "data-key": "key" });
  const saveKey = () => act(async () => { if (!(await api().save_key(keyBox.value))) notice(w.keyNotSaved); });
  const shown = UP_TO_TWO[lang].format(online.cap);
  const wide = () => { capBox.style.width = `${Math.max(1.4, 0.62 * capBox.value.length + 0.3)}em`; };
  const capBox = el("input", { type: "text", inputMode: "decimal", id: "cap", value: capTyped ?? shown, "data-key": "cap", oninput: () => { capTyped = capBox.value; wide(); } });
  wide();
  const save = async () => {
    const typed = capBox.value.replace(/[۰-۹]/g, (d) => String("۰۱۲۳۴۵۶۷۸۹".indexOf(d))).replace("٫", ".").trim(), n = Number(typed);
    if (!typed || !(n >= 0 && n <= 1000)) return notice(w.capWrong);
    let kept = true;
    await act(async () => {
      if (!online.ready && keyBox.value.trim()) kept = await api().save_key(keyBox.value);
      await api().set_cap(n);
      capTyped = null;
      drawn = ""; // also when she is still in the field
      notice(kept ? w.saved : w.keyNotSaved);
    });
  };
  for (const box of [keyBox, capBox]) box.addEventListener("keydown", (e) => { if (e.key === "Enter") save(); });

  return [el("div", { class: "settings", "data-scroll": "settings" },
    section(w.folderTitle, path(folder), el("div", { class: "row" }, link(w.openFolder, openFolder), link(w.change, () => act(() => api().choose_folder())))),
    section(w.speed, local.ready
      ? [local.measuring ? el("div", { class: "time words" }, w.measuring) : local.speed ? time(3600 / local.speed, w.perHour, "div") : el("p", {}, w.noSpeed),
          el("div", {}, link(w.measureAgain, () => act(() => api().measure()), "", { disabled: local.measuring || running }))]
      : download !== null
        ? [el("p", {}, w.language.loading), el("p", {}, w.language.part(download)), el("div", {}, link(w.language.stop, () => act(() => api().stop_model())))]
        : [el("p", {}, download_failed ? w.language.nextFailed : w.language.what), el("div", {}, link(w.language.download, () => act(() => api().get_model())))]),
    section(w.key, online.ready
      ? [el("p", { class: "thin" }, w.keySaved), el("p", {}, w.keyNote), el("div", {}, link(w.forgetKey, () => act(() => api().forget_key())))]
      : [el("label", { htmlFor: "key" }, w.keyLabel), keyBox, el("div", {}, link(w.saveKey, saveKey))]),
    section(w.cap, el("label", { class: "time" }, capBox, el("span", {}, w.perMonth)),
      el("div", { class: "spent" }, el("div", { "aria-hidden": "true" }, el("i", { style: `width:${online.cap ? Math.min(100, (online.spent / online.cap) * 100) : 100}%` })), el("span", {}, w.spent(online.spent))))),
    bar([el("p", {}, w.capNote), el("span", { class: "soft last" }, w.version(version))], button(w.save, save, "main", { "data-key": "go" }))];
}

// Drawing
function go(where: View): void {
  view = where;
  if (where !== "read") { sound.pause(); reading = null; }
  if (where !== "settings") capTyped = null;
  drawn = "";
  draw();
}

function speak(language: Lang): void {
  lang = language;
  drawn = "";
  notice("");
  draw();
}

function drawTop(): void {
  const w = say();
  document.documentElement.lang = lang;
  document.documentElement.dir = lang === "fa" ? "rtl" : "ltr";
  document.title = w.name;
  $("name").textContent = w.name;
  $("places").setAttribute("aria-label", w.sections);
  $("demo").textContent = w.demo;
  $("demo").hidden = !state!.demo;
  const places: [View, string][] = [["list", w.recordings], ["guide", w.guide], ["settings", w.settings]];
  $("places").replaceChildren(...places.map(([where, text]) => el("button", { type: "button", "data-key": `go-${where}`,
    "aria-current": view === where || (view === "read" && where === "list") ? "page" : null, onclick: () => go(where) }, text)));
  for (const node of document.querySelectorAll<HTMLElement>("[data-lang]")) node.setAttribute("aria-pressed", String(node.dataset.lang === lang));
}

function draw(): void {
  if (!state) return;
  // The reading screen never changes by itself, and redrawing it would lose her place.
  const key = view === "read" ? `read${reading!.id}${lang}` : JSON.stringify([view, choice, topic, lang, state]);
  if (key === drawn) return;
  // Don't take a field away while she is typing in it.
  if (view === "settings" && drawn && document.activeElement?.matches("#cap, #key")) return;
  drawn = key;
  const focus = (document.activeElement as HTMLElement | null)?.dataset?.key;
  const places = new Map([...document.querySelectorAll<HTMLElement>("[data-scroll]")].map((n) => [n.dataset.scroll, n.scrollTop]));
  drawTop();
  const screen = view === "read" ? readScreen() : view === "guide" ? guideScreen() : view === "settings" ? settingsScreen() : listScreen();
  $("main").replaceChildren(...flat(screen));
  if (focus) [...document.querySelectorAll<HTMLElement>("[data-key]")].find((n) => n.dataset.key === focus)?.focus({ preventScroll: true });
  for (const n of document.querySelectorAll<HTMLElement>("[data-scroll]")) n.scrollTop = places.get(n.dataset.scroll) ?? 0;
}

let asking = false;
let changes = 0; // when she changes the language, an older answer must not switch it back
async function refresh(now = false): Promise<void> {
  if (asking && !now) return;
  asking = true;
  const before = changes;
  try {
    state = await api().state();
    if (before === changes && state.language !== lang) speak(state.language);
    draw();
  } catch (error) {
    console.error(error);
  } finally {
    asking = false;
  }
}

for (const node of document.querySelectorAll<HTMLElement>("[data-lang]")) node.onclick = async () => {
  changes++;
  speak(node.dataset.lang as Lang);
  await api().set_language(lang);
  changes++;
};

let leaving: number | undefined;
document.addEventListener("dragover", (e) => {
  e.preventDefault();
  document.body.classList.add("dropping");
  clearTimeout(leaving);
  leaving = window.setTimeout(() => document.body.classList.remove("dropping"), 300);
});
document.addEventListener("drop", (e) => e.preventDefault());

function wake(): void { refresh(); setInterval(refresh, 1000); }
if (window.pywebview?.api?.state) wake();
else window.addEventListener("pywebviewready", wake, { once: true });

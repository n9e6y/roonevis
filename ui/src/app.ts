// The panel holds no truth. Once a second it asks Python for the state and draws it.

const CROWD = 7; // more recordings than this don't fit in the window: then the list scrolls

type View = "list" | "read" | "search" | "guide" | "settings";

const api = (): PanelApi => window.pywebview!.api;

let state: PanelState | null = null;
let view: View = "list";
let choice: Engine | null = null; // what she chose this time. Until then the place from the settings is selected.
const chosen = (): Engine => (state!.online.ready ? choice ?? state!.place : "local");
let credit: Credit | "asking" | null = null; // asked when she opens the settings, not every second
let lastPlace = ""; // the lines of the last choice, so they can move to the new one
let reading: (Transcript & { spot: number; editing: boolean; found?: Hit }) | null = null; // `found`: show this place first
let readFrom: "list" | "search" = "list"; // where she opened the text
let choosing = false; // the list of models may be open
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
const chooseFolder = () => act(async () => { if (!(await api().choose_folder())) notice(say().folderClosed); });
const openFolder = () => act(async () => { if (!(await api().open_folder())) notice(say().noFolderYet); });

// Estimates
const started = (f: Recording) => f.state === "waiting" && f.progress > 0;
const staysHere = (f: Recording) => f.engine === "local" && (started(f) || f.again); // begun here, or she has its online text already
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
// Without what is already answered: a long recording can go online in parts.
const cost = (files: Recording[]) => files.reduce((sum, f) => sum + (f.seconds / 3600) * (f.engine === "online" ? 1 - f.progress : 1) * state!.online.price, 0);
const lengthOf = (files: Recording[]) => files.reduce((sum, f) => sum + f.seconds, 0);

// Every screen is a stage with a bar under it: the list and its drawing, the panel, and in the bar the next thing to do.

interface Look { kind?: keyof typeof STATUS; words: Child; bar?: number; read?: boolean; remove?: boolean; retry?: string; again?: boolean }

function row(f: Recording, look: Look, drawn?: SVGSVGElement): HTMLElement {
  const w = say();
  return el("li", {},
    el("div", { class: "who" },
      el("div", {}, fileName(f.name), el("span", { class: `state ${look.kind ?? ""}` }, look.kind && icon(STATUS[look.kind]), look.words)),
      look.read && link(w.read, () => read(f.id), "read", { "aria-label": `${w.read}: ${f.name}`, "data-key": `read${f.id}` }),
      look.remove && el("button", { type: "button", class: "remove", title: f.again ? w.keepText : w.remove, "aria-label": `${f.again ? w.keepText : w.remove}: ${f.name}`, "data-key": `remove${f.id}`,
        onclick: () => act(() => api().remove(f.id)) }, icon(CROSS))),
    look.retry && el("div", { class: "why" }, el("span", {}, look.retry),
      button(f.again ? w.keepText : w.retry, () => act(() => (f.again ? api().remove(f.id) : api().retry(f.id))), "outlined", { "aria-label": `${f.again ? w.keepText : w.retry}: ${f.name}`, "data-key": `retry${f.id}` })),
    drawn,
    look.bar ? el("i", { class: "line", style: `width:${look.bar * 100}%` }) : null);
}

function lookOf(f: Recording): Look {
  const w = say();
  switch (f.state) {
    case "done": return { kind: "done", words: w.isDone, read: true };
    case "preparing": return { kind: "now", words: w.preparing, bar: f.progress };
    case "writing": return { kind: "now", words: f.engine === "online" && !f.progress ? w.awaiting : w.soFarOf(f.progress, f.seconds), bar: f.progress };
    case "failed": return { kind: "bad", words: w.notWritten, retry: w.failed[f.error!] ?? w.failed.internal, remove: !f.again };
    case "unknown": return { kind: "bad", words: w.noReply };
    case "waiting": return f.held ? { kind: started(f) ? "stop" : "wait", words: minutes(f.seconds), bar: f.progress } : started(f) ? { kind: "stop", words: w.soFarOf(f.progress, f.seconds), bar: f.progress } : { kind: "wait", words: w.queued(f.seconds), remove: !state!.running };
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
  const { local, online, stopping } = state!, w = say(), isOnline = chosen() === "online";
  const going = isOnline ? waiting.filter((f) => !staysHere(f)) : waiting;
  const place = (engine: Engine, title: string, usable: boolean, lines: Child) => el("label", { class: `place ${engine} ${usable ? "" : "off"}` },
    el("span", { class: "pick" }, el("input", { type: "radio", name: "where", checked: chosen() === engine, disabled: !usable, "data-key": engine,
      onchange: () => { choice = engine; draw(); } }), title), lines);
  const go = isOnline ? button(w.sendAndBegin(going.length), () => begin("online"), "main", { "data-key": "go", disabled: stopping })
    : button(stopping ? w.saving : w.begin, () => begin("local"), "main", { "data-key": "go", disabled: stopping || !local.ready });
  return [
    stage(files, (f) => (f.state === "waiting" ? { words: minutes(f.seconds), remove: true } : lookOf(f)), () => null, 0.42,
      el("div", { class: "panel", role: "radiogroup", "aria-label": w.where },
        place("local", w.here, true, local.ready
          ? [local.measuring ? el("span", { class: "time words" }, w.measuring) : time(total(waiting, "local"), ""), el("span", { class: "cost" }, w.free), el("span", {}, w.hereSound)]
          : el("span", {}, w.hereLater)),
        place("online", w.online, online.ready, online.ready
          ? [time(total(waiting, "online"), ""), el("span", { class: "cost" }, upper(dollars(cost(waiting.filter((f) => !staysHere(f)))))), el("span", {}, w.onlineSound(online.service))]
          : el("span", {}, w.onlineNoKey))),
      toPlace(files, files.length, isOnline ? 750 : 250)),
    bar([summary(waiting, "h1"), plus(w.addMore, "last")], go)];
}

// Sending is agreed to again each time, with the number on the button.
const begin = (engine: Engine, which: Recording[] = []) => {
  choice = null;
  const only = state!.files.some((f) => f.held) ? which.map((f) => f.id) : null; // she wasn't asked about those now
  act(() => api().start(engine, only));
};

function workingScreen(files: Recording[], left: Recording[], busy: Recording | undefined): Child[] {
  const w = say(), { running, stopping, recent, battery } = state!;
  const lead = busy ?? left.find(started) ?? left[0], paused = !running;
  const others = left.filter((f) => f !== lead && !started(f) && f.engine !== lead.engine);
  // One begun here stays here. One begun online can still come here: its answers are kept, in case it goes back.
  const elsewhere = (engine: Engine) => left.filter((f) => f !== busy && !staysHere(f) && f.engine !== engine);
  // Offer the other place. If everything is already going there, offer the way back.
  let other: Engine = lead.engine === "online" ? "local" : "online";
  if (!elsewhere(other).length) other = lead.engine;
  const move = elsewhere(other);
  const toSend = left.filter((f) => f !== busy && f.engine === "online").length;
  const switchTo = async () => {
    if (other === "online" && !(await ask(w.askTitle(move.length), [upper(about(total(move, "online") ?? 0)), upper(dollars(cost(move)))],
      [w.askText(move.length, state!.online.service), lead.engine === "local" ? w.askStays : ""].join(" ").trim(), w.askYes(move.length), w.askNo))) return;
    begin(other, move);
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
    bar([el("p", {}, w.safe), move.length > 0 && state![other].ready && !stopping && link(other === "online" ? w.restOnline : move.every((f) => f.again) ? w.keepText : w.restHere, switchTo, "last")],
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
  const w = say(), p = w.trouble[kind] ?? w.trouble.crash, broken = left.find((f) => f.id === state!.hold!.file) ?? left[0];
  const words = kind === "offline" || kind === "disk" || kind === "folder" || kind === "crash" || broken.progress > 0 ? w.halted : w.notSent;
  // Halfway online, a part of this recording is already paid for. Then "no charge for what is left" would be untrue.
  const halfway = broken.engine === "online" && broken.progress > 0 && !["disk", "folder", "crash"].includes(kind);
  // One she has a text of already: the way out is that text, not writing it here once more.
  const second = left.filter((f) => f.again), onlySecond = second.length === left.length;
  const keep: [string, () => void] = [w.keepText, () => act(() => Promise.all(second.map((f) => api().remove(f.id))))];
  const does: Record<Way, [string, () => void]> = {
    retry: [p.retry ?? w.retry, () => act(() => api().resume())],
    local: [w.writeRestHere, () => begin("local", left)],
    settings: [p.settings ?? w.toSettings, () => go("settings")],
  };
  const out = WAYS_OUT[kind] ?? ["retry"];
  const ways = out.flatMap((way) => way !== "local" ? [does[way]] : onlySecond ? [keep] : state!.local.ready ? [does.local] : []);
  if (second.length && !ways.includes(keep)) ways.push(keep);
  return alarmScreen(files, left, { title: p.title, what: p.what(left.length), kept: halfway ? w.keptParts : p.kept, next: onlySecond ? w.keepNext : p.next, ways },
    (f) => (f === broken ? { kind: "stop", words, bar: f.progress } : { ...lookOf(f), remove: false }),
    (f, middle, high, crowd) => {
      if (f !== broken) return null;
      if (crowd) return [["broken", "M1000 80H20"]];
      return words === w.notSent ? [["broken", missing(middle, 500, 0)]]
        : [["wave", river(f.id, middle, high * 0.44, 60, 500, 98, 0.5)], ["broken", missing(middle, 500, 0.56)]];
    });
}

function unknownScreen(files: Recording[], f: Recording): Child[] {
  const { noAnswer: w, keepText } = say(), price = dollars(cost([f]));  // the rest of it. What is in doubt is only the last part.
  const ways: [string, () => void][] = [[w.again(price), () => act(() => api().settle(f.id, "online"))]];
  if (f.again || state!.local.ready) ways.unshift([f.again ? keepText : w.here, () => act(() => api().settle(f.id, "local"))]);
  return alarmScreen(files, [f], { title: w.title(files.indexOf(f) + 1), what: w.what(dollars(f.lost)), kept: w.kept, next: f.again ? w.nextKeep : w.next, ways },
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
  if (!online.ready) choice = null;
  const busy = files.find((f) => f.state === "writing" || f.state === "preparing");
  const left = files.filter((f) => f === busy || (f.state === "waiting" && !f.held)); // while it retries, one of them is busy for a moment
  const unknown = files.find((f) => f.state === "unknown");
  if (unknown && !busy) return unknownScreen(files, unknown);
  if (!left.length) return doneScreen(files, files.filter((f) => f.state === "done"));
  if (hold && hold.kind !== "no_model") return problemScreen(files, left, hold.kind);
  if (!running && !local.ready && chosen() === "local") return languageScreen(files, left);
  if (running || busy || left.some(started) || left.every((f) => f.again)) return workingScreen(files, left, busy);
  return chooseScreen(files, left);
}

// Reading
const sound = $<HTMLAudioElement>("sound");
let wanted: number | undefined; // where she asked to listen, also before the sound is ready
let triedCopy = false;
const SKIP = 15; // seconds
const SPEEDS = [1, 2];
let followTimer: number | undefined;

const JUST_IN = 0.02; // the player rounds times, and must not stand at the end of the word before
let startAt: number | undefined; // the place she found. Not `wanted`, because that one plays.

async function read(id: number, found?: Hit, from: "list" | "search" = "list"): Promise<void> {
  await saveEdits();
  const text = await api().transcript(id);
  if (!text) { if (from === "search") notice(say().searchGone); return; }
  if (!waiting(id)) forgetTyped(id);
  if (text.behind) notice(say().editKept);
  steps = [];
  reading = { ...text, spot: -1, editing: false, found };
  readFrom = from;
  triedCopy = false;
  wanted = undefined;
  startAt = found?.at;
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
  else if (startAt !== undefined) sound.currentTime = startAt + JUST_IN;
});

function playFrom(seconds: number): void {
  wanted = Math.max(0, seconds);
  sound.currentTime = wanted;
  sound.play().catch(() => {});
}

// Stays for the next recording too: a new sound starts with the default speed.
function setSpeed(times: number): void {
  sound.defaultPlaybackRate = sound.playbackRate = times;
}

// Correcting. What she types is saved after a short pause, paragraph by paragraph, and once more when she leaves.
// `kept`: Python has it. `text` belongs to a paragraph, `done` to a doubtful place she dealt with.
type Typed = { id: number; place: Engine; kept?: boolean } & ({ of: number; text: string } | { at: number; done: boolean });
const typed = new Map<string, Typed>(); // the latest of every paragraph since she began, so that a redraw can't lose it
const unsaved = new Map<string, Typed>();
let saveTimer: number | undefined;
let typingSince = 0;
let saving: Promise<void> = Promise.resolve(); // one at a time, or an older text could arrive last
let afterSave = () => {};
type Of = Pick<Transcript, "id" | "place">; // a recording can have two texts, and a change belongs to one of them
const keyOf = ({ id, place }: Of, of: number) => `${id}${place}/${of}`;
const waiting = (id: number) => [...unsaved.values()].some((t) => t.id === id);

const typedIn = (text: Of, of: number) => { const t = typed.get(keyOf(text, of)); return t && "text" in t ? t : undefined; };

const type = ({ id, place }: Of, of: number, text: string) => change(keyOf({ id, place }, of), { id, place, of, text });
const hear = ({ id, place }: Of, at: number, done: boolean) => change(`${id}${place}@${at}`, { id, place, at, done });
function change(key: string, what: Typed): void {
  if (!unsaved.size) { typingSince = Date.now(); api().typing(true); } // closing the window waits for it
  typed.set(key, what);
  unsaved.set(key, what);
  clearTimeout(saveTimer);
  saveTimer = window.setTimeout(saveEdits, Date.now() - typingSince > 3000 ? 0 : 800); // also when she never pauses
}

function saveEdits(): Promise<void> {
  clearTimeout(saveTimer);
  const changes = [...unsaved];
  unsaved.clear();
  if (!changes.length) return saving;
  return (saving = saving.then(async () => {
    let drawAgain = false; // once, after all of them: a text and its doubtful place change together
    for (const [key, change] of changes) {
      try {
        const kept = "text" in change ? await api().edit(change.id, change.of, change.text, change.place) : await api().heard(change.id, change.at, change.done, change.place);
        if (!kept) { // never into the other text, however often we try
          if (typed.get(key) === change) typed.delete(key);
          notice(say().lateEdit);
          continue;
        }
        change.kept = true;
        if (kept.text.behind) notice(say().editKept);
        if (kept.other) notice(say().otherFile(kept.other));
        if (reading?.id === change.id && reading.place === change.place) { Object.assign(reading, kept.text); drawAgain = true; }
      } catch (error) {
        console.error(error);
        notice(say().editNotKept);
        if (typed.get(key) === change && !unsaved.has(key)) unsaved.set(key, change); // never an older text
      }
    }
    if (drawAgain) afterSave();
    if (!unsaved.size) await api().typing(false);
    else { clearTimeout(saveTimer); saveTimer = window.setTimeout(saveEdits, 3000); }
  }));
}

function forgetTyped(id: number): void {
  for (const list of [typed, unsaved]) for (const [key, t] of list) if (t.id === id) list.delete(key);
}

async function editAll(): Promise<void> {
  const id = reading!.id;
  await saveEdits();
  if (reading?.id !== id) return;
  if (!waiting(id)) forgetTyped(id);
  steps = [];
  reading.editing = true;
  draw();
}

async function finishEditing(): Promise<void> {
  const id = reading!.id;
  await saveEdits();
  if (reading?.id !== id || waiting(id)) return;
  if (reading.behind) { // asking for the text also tries to write the file again
    Object.assign(reading, await api().transcript(id));
    if (reading?.id !== id) return;
    if (reading.behind) return notice(say().editKept);
    notice("");
  }
  forgetTyped(id);
  reading.editing = false;
  draw();
}

async function undoEdits(): Promise<void> {
  const w = say(), { id, place } = reading!;
  if (!(await ask(w.undoTitle, [], w.undoText, w.undoYes, w.undoNo))) return;
  forgetTyped(id);
  steps = [];
  await saving;
  await act(async () => {
    const kept = await api().restore(id, place);
    if (!kept) return notice(w.lateEdit);
    if (!unsaved.size) await api().typing(false);
    if (kept.text.behind) notice(w.editKept);
    if (kept.other) notice(w.otherFile(kept.other));
    if (reading?.id !== id) return;
    reading = { ...kept.text, spot: -1, editing: false };
    drawn = "";
  });
}

let making = false;
async function saveAs(kind: FileKind): Promise<void> {
  if (making) return;
  making = true;
  const w = say();
  notice(w.making);
  try {
    const { name, error } = await api().export(reading!.id, kind);
    notice(name ? w.made(name) : error === "no_browser" ? w.noBrowser : w.notMade);
  } catch (error) {
    console.error(error);
    notice(w.notMade);
  } finally {
    making = false;
  }
}

// What she changed without the button, one step at a time, so that each can be taken back.
interface Step { of: number | null; before: string; after: string; at: number | null }
let steps: Step[] = [];
let stepBack = () => {};
document.addEventListener("keydown", (e) => { // by the key's place, because a Persian keyboard has another letter there
  if (!(e.ctrlKey || e.metaKey) || e.shiftKey || e.code !== "KeyZ" || view !== "read" || reading!.editing) return;
  if ((e.target as HTMLElement).closest("textarea, [contenteditable]")) return; // there it takes back letters
  e.preventDefault();
  stepBack();
});

// Leaving a field saves it and draws it again. Not between pressing and letting go of the mouse: the click would be lost.
let pressed = false, inText = false, whenLetGo: (() => void) | null = null;
const calmly = (work: () => void) => { if (pressed) whenLetGo = work; else work(); };
document.addEventListener("pointerdown", (e) => { pressed = true; inText = !!(e.target as Element).closest?.(".page"); }, true);
for (const end of ["pointerup", "pointercancel"]) document.addEventListener(end, () => setTimeout(() => {
  pressed = inText = false;
  const work = whenLetGo;
  whenLetGo = null;
  work?.();
}), true);

// Each paragraph as one text to type in, and where in it everything is. `at` is a doubtful place.
interface Stretch { at: number | null; from: number; to: number }
interface Block { of: number; start: number; text: string; runs: Stretch[]; doubts: (Stretch & { at: number })[] }
function blocksOf(text: Transcript): Block[] {
  const blocks: Block[] = [];
  for (const p of text.paragraphs) {
    if (p.of === null) continue;
    let block = blocks.at(-1);
    if (block?.of === p.of) block.text += "\n";
    else blocks.push((block = { of: p.of, start: p.start, text: "", runs: [], doubts: [] }));
    for (const r of p.runs) {
      if (r.text && block.text && !block.text.endsWith("\n")) block.text += " ";
      const from = block.text.length;
      block.text += r.text;
      block.runs.push({ at: r.at, from, to: block.text.length });
      if (r.at !== null) block.doubts.push({ at: r.at, from, to: block.text.length });
    }
  }
  return blocks;
}

interface Doubt { node?: HTMLElement; tick: HTMLElement; at: number; reach: () => void; offer?: () => void }
interface Said { at: number; words?: Text; from: number; to: number } // a word, when it is said and where it stands. Without `words` it can't be shown now.
interface Group { of: number | null; box: HTMLElement; drawn: string; doubts: Doubt[]; said: Said[] } // one paragraph of the engine, also when she split it

function readScreen(): Child[] {
  const w = say(), text = reading!, editing = text.editing;
  let doubts: Doubt[] = [];
  const place = (at: number) => `${Math.max(0, Math.min(100, (at / text.seconds) * 100))}%`;
  const tickAt = (at: number) => el("b", { style: `top:${place(at)}` });
  const clockAt = (start: number) => el("button", { type: "button", "aria-label": w.playFrom(clock(start)), onclick: () => playFrom(start) }, clock(start));

  const boxes = new Map<number, HTMLTextAreaElement>();
  const grow = (box: HTMLTextAreaElement) => { box.style.height = "0"; box.style.height = `${box.scrollHeight}px`; };
  const page = el("div", { class: "page", tabIndex: editing ? -1 : 0, role: "group", "aria-label": w.text });
  const track = el("div", { class: "track" });
  function layDoubts(): void { // while editing: again after each save, because she may have dealt with one
    const now = doubts[text.spot]?.at ?? -1;
    for (const d of doubts) d.tick.remove();
    doubts = blocksOf(text).flatMap((block) => block.doubts.map(({ at, from, to }) => ({ at, tick: tickAt(at), reach: () => {
      const box = boxes.get(block.of)!;
      box.focus({ preventScroll: true });
      const word = block.text.slice(from, to);
      let start = from;
      if (box.value !== block.text && word) { // she typed since: the same words, as near as possible, or nothing
        const found = [...box.value.matchAll(new RegExp(word.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"), "g"))].map((m) => m.index);
        start = found.sort((a, b) => Math.abs(a - from) - Math.abs(b - from))[0] ?? -1;
      }
      if (start < 0) box.setSelectionRange(from, from);
      else box.setSelectionRange(start, start + word.length);
      page.scrollTop = box.parentElement!.offsetTop + box.offsetHeight * (from / Math.max(1, box.value.length)) - page.clientHeight / 2;
    } })));
    text.spot = doubts.findLastIndex((d) => d.at <= now);
    track.append(...doubts.map((d) => d.tick));
    showKeys();
  }
  const blocks = () => blocksOf(text).map((block) => {
    const box = el("textarea", { value: typedIn(text, block.of)?.text ?? block.text, lang: "fa", dir: "rtl", spellcheck: false, rows: 1, "aria-label": w.editPart(clock(block.start)),
      oninput: () => { grow(box); type(text, block.of, box.value); }, onblur: () => saveEdits() });
    boxes.set(block.of, box);
    return el("div", { class: "part" }, clockAt(block.start), box);
  });

  // Reading. A click on a doubtful place plays it and offers what she can do. A click on other words opens their paragraph.
  // Only a paragraph that changed is drawn again, and never the one she is typing in, so she doesn't lose her place.
  let typingIn: Group | null = null;
  let chosen: number | null = null; // the doubtful place with the frame
  let reached = -1; // the last one she was at, also when it is gone: the next one comes after it
  let offerLater = false;
  const offsets = new WeakMap<Node, number>(); // where plain words are in their paragraph
  const tools = el("div", { class: "tools", role: "toolbar", hidden: true });
  const groups: Group[] = editing ? [] : [...new Set(text.paragraphs.map((p) => p.of))].map((of) => ({ of, box: el("div", { class: "group" }), drawn: "", doubts: [], said: [] }));

  // What she typed there and Python doesn't have yet. Until then the paragraph on screen is older than her text.
  const notKept = (g: Group): string | undefined => { const t = g.of === null ? undefined : typedIn(text, g.of); return t && !t.kept ? t.text : undefined; };

  const asIs = (g: Group) => text.paragraphs.filter((p) => p.of === g.of);
  const older = (g: Group) => notKept(g) !== undefined || g.drawn !== JSON.stringify(asIs(g)); // the screen is a moment behind

  function lay(): void {
    const blocks = new Map(blocksOf(text).map((b) => [b.of, b]));
    for (const g of groups) {
      const mine = asIs(g), now = JSON.stringify(mine);
      if (g === typingIn || g.drawn === now) continue;
      if (notKept(g) !== undefined) { if (!g.box.querySelector(".here, .typing")) openBox(g); continue; } // not saved yet: keep showing her words
      g.drawn = now;
      drawGroup(g, mine, g.of === null ? undefined : blocks.get(g.of));
    }
    layTicks();
    const again = doubts.find((d) => d.at === chosen);
    if (again?.node && (offerLater || !tools.hidden)) again.offer!();
    undo.hidden = !text.edited;
    showKeys();
  }

  function layTicks(): void {
    for (const d of doubts) d.tick.remove();
    doubts = groups.flatMap((g) => g.doubts);
    track.append(...doubts.map((d) => d.tick));
    spoken = groups.flatMap((g) => g.said).sort((a, b) => a.at - b.at);
    follow();
    text.spot = doubts.findLastIndex((d) => d.at <= reached);
    const again = doubts.find((d) => d.at === chosen);
    for (const n of [again?.node, again?.tick]) n?.classList.add("now");
  }

  // While she listens: the word that is said, and the page goes along with it. The browser colours it over the text, so the
  // text itself stays as it is. Never away from what she is doing: not while she types, decides or presses the mouse there, and not after she
  // scrolled somewhere else herself, until that word is on the screen again or she chooses another place to listen.
  let spoken: Said[] = [], along = true, scrolled = -Infinity, wentTo = -1;
  function follow(): void {
    clearTimeout(followTimer);
    if (!("highlights" in CSS)) return; // an old browser part: everything else works
    CSS.highlights.delete("spoken");
    if (!state!.follow || !page.isConnected || !spoken.length) return;
    const now = sound.currentTime, next = spoken.findIndex((s) => s.at > now), word = spoken[(next < 0 ? spoken.length : next) - 1];
    if (!sound.paused) followTimer = window.setTimeout(follow, next < 0 ? 500 : Math.max(30, Math.min(500, ((spoken[next].at - now) / sound.playbackRate) * 1000)));
    if (!word?.words?.isConnected || (!now && sound.paused)) return;
    const range = document.createRange();
    range.setStart(word.words, word.from);
    range.setEnd(word.words, word.to);
    CSS.highlights.set("spoken", new Highlight(range));
    if (performance.now() - scrolled < 700) return;
    const line = range.getBoundingClientRect(), frame = page.getBoundingClientRect();
    if (line.top >= frame.top && line.bottom <= frame.bottom - 30) along = true;
    else if (along && !typingIn && !inText && (tools.hidden || tools.querySelector("[role=status]"))) {
      page.scrollTop += line.top - frame.top - frame.height / 5;
      wentTo = page.scrollTop;
    }
  }
  // The place she found in the search: on the screen, coloured, and the sound stands there. It doesn't play by itself.
  function showFound({ at, until }: Hit): void {
    const words = spoken.filter((s) => s.words?.isConnected && s.at >= Math.min(at, until) - 0.005 && s.at <= Math.max(at, until) + 0.005);
    if (!words.length) return;
    const ranges = words.map((s) => { const range = document.createRange(); range.setStart(s.words!, s.from); range.setEnd(s.words!, s.to); return range; });
    page.scrollTop += ranges[0].getBoundingClientRect().top - page.getBoundingClientRect().top - page.clientHeight / 3;
    wentTo = page.scrollTop;
    if ("highlights" in CSS) CSS.highlights.set("found", new Highlight(...ranges));
    if (text.sound) { sound.currentTime = at + JUST_IN; showTime(); }
  }
  page.addEventListener("scroll", () => { if (Math.abs(page.scrollTop - wentTo) > 2) { along = false; scrolled = performance.now(); } });
  const saidIn = (r: Run, words: Text): Said[] => !r.text ? [{ at: r.at!, words, from: 0, to: words.length }]
    : [...words.data.matchAll(/\S+/g)].slice(0, r.times.length).map((m, i) => ({ at: r.times[i], words, from: m.index, to: m.index + m[0].length }));

  // A link, because a button can't wrap over two lines.
  const doubtful = (r: Run, onclick: (e: MouseEvent) => void) => el("a", { href: "#", role: "button", draggable: false, class: "doubt", title: `${w.doubt[r.reason!]}${lang === "fa" ? "،" : ","} ${w.clickToHear}`,
    onclick: (e: MouseEvent) => { e.preventDefault(); onclick(e); } }, r.text || el("span", { lang, dir: "auto" }, `[${w.doubt[r.reason!]}]`), "\u2060", doubtSign());

  function drawGroup(g: Group, paragraphs: Transcript["paragraphs"], block?: Block): void {
    let n = 0;
    g.doubts = [];
    g.said = [];
    g.box.replaceChildren(...paragraphs.filter((p) => p.runs.length).map((p) => el("div", { class: "part" }, clockAt(p.start),
      el("p", { lang: "fa", dir: "rtl", title: block && w.clickToEdit, class: block && "typable", onclick: (e: MouseEvent) => {
        if (block && !(e.target as HTMLElement).closest(".doubt, .typing") && getSelection()!.isCollapsed) openBox(g, block.text.length - caretAt(e, block), block.text); // selecting is for copying
      } }, p.runs.map((r, i): Child => {
        const space = i ? " " : "", { from, to } = block?.runs[n++] ?? { from: 0, to: 0 };
        if (r.at === null) {
          const words = document.createTextNode(space + r.text);
          offsets.set(words, from - space.length);
          g.said.push(...saidIn(r, words));
          return words;
        }
        const at = r.at;
        const node = doubtful(r, (e) => {
          show(doubts.findIndex((d) => d.at === at));
          if (!e.detail) tools.querySelector("button")?.focus({ preventScroll: true }); // with the keyboard
        });
        g.said.push(...saidIn(r, (r.text ? node : node.firstChild!).firstChild as Text));
        g.doubts.push({ node, tick: tickAt(at), at, reach: () => node.scrollIntoView({ block: "center" }), offer: () => offer(g, node, at, r.text, block, from, to) });
        return [space, node];
      })))));
  }

  const caretAt = (e: MouseEvent, block: Block): number => {
    const spot = document.caretPositionFromPoint?.(e.clientX, e.clientY), range = spot ? null : document.caretRangeFromPoint?.(e.clientX, e.clientY);
    const node = spot?.offsetNode ?? range?.startContainer, start = node && offsets.get(node);
    return start === undefined ? block.text.length : Math.max(0, start + (spot?.offset ?? range?.startOffset ?? 0));
  };

  // She left a field. `after` is null when nothing changed.
  function leave(g: Group, before: string, after: string | null, at: number | null = null): void {
    if (typingIn === g) typingIn = null;
    g.drawn = "";
    if (after !== null) steps.push({ of: g.of, before, after, at });
    if (after !== null && at !== null) { hear(text, at, true); chosen = null; }
    if (unsaved.size) saveEdits();
    else calmly(lay);
  }

  // Her paragraph as it stands, but to type in. The doubtful places stay where they are, each as one piece: a click on one
  // does the same as always. Always with the newest text: a click can come before the paragraph was drawn again.
  // `fromEnd` is where she clicked in the text `seen` on the screen, counted from its end.
  function openBox(g: Group, fromEnd?: number, seen = ""): void {
    const block = blocksOf(text).find((b) => b.of === g.of)!, unkept = notKept(g);
    let before = unkept ?? block.text;
    // \uE000 and \uE001 stand for the edges of a doubtful place. A letter typed right against one is a word of its own: on the
    // screen the edge looks like a gap. A comma or a half-space there does belong to it.
    const plain = (t: string) => t.replace(/\u2060/g, "").replace(/(?<=[\p{L}\p{N}])\uE000|\uE001(?=[\p{L}\p{N}])/gu, " ").replace(/[\uE000\uE001]/g, "").replace(/[^\S\n]+/g, " ").replace(/ ?\n ?/g, "\n").trim();
    const read = (node: Node): string => node instanceof Text ? node.data : node instanceof HTMLElement && node.dataset.words !== undefined ? `\uE000${node.dataset.words}\uE001`
      : node.nodeName === "BR" ? "\n" : (node.nodeName === "DIV" && node !== box ? "\n" : "") + [...node.childNodes].map(read).join("");
    const box = el("div", { class: "here", role: "textbox", "aria-multiline": "true", contentEditable: "plaintext-only", lang: "fa", dir: "rtl", spellcheck: false, "aria-label": w.editPart(clock(block.start)),
      oninput: () => type(text, block.of, plain(read(box))),
      onfocus: () => { typingIn = g; tools.hidden = true; },
      onblur: () => { const now = plain(read(box)); leave(g, before, now === plain(before) ? null : now); before = now; },
      oncopy: (e: ClipboardEvent) => take(e), oncut: (e: ClipboardEvent) => { take(e); setTimeout(() => document.execCommand("delete")); },
      onkeydown: (e: KeyboardEvent) => { if (e.key === "Escape") box.blur(); } });
    const take = (e: ClipboardEvent) => { // only words of the text, not what the panel says about a place without words
      e.preventDefault();
      e.clipboardData!.setData("text/plain", plain(read(getSelection()!.getRangeAt(0).cloneContents())));
    };
    const places: Text[] = [];
    const words = (t: string, at: number) => { const node = document.createTextNode(t); offsets.set(node, at); places.push(node); box.append(node); };
    g.doubts = [];
    g.said = g.said.map(({ at }) => ({ at, from: 0, to: 0 })); // her letters move while she types
    g.drawn = "";
    if (unkept !== undefined) words(unkept, 0); // the places come back with the next save
    else {
      let n = 0;
      asIs(g).forEach((p, line) => p.runs.forEach((r, i) => {
        const { from, to } = block.runs[n++], space = i ? " " : line ? "\n" : "";
        if (r.at === null) return words(space + r.text, from - space.length);
        const at = r.at;
        const node = doubtful(r, () => { box.blur(); show(doubts.findIndex((d) => d.at === at)); });
        node.contentEditable = "false";
        node.dataset.words = r.text;
        words(space || "\u2060", from - space.length); // the caret needs a letter beside it, even one that nobody sees
        box.append(node);
        if (i === p.runs.length - 1) words("\u2060", to);
        g.doubts.push({ node, tick: tickAt(at), at, reach: () => node.scrollIntoView({ block: "center" }), offer: () => { offerLater = true; } });
      }));
    }
    g.box.replaceChildren(el("div", { class: "part" }, clockAt(block.start), box));
    layTicks();
    if (fromEnd === undefined) return;
    const after = before.endsWith(seen.slice(seen.length - fromEnd)); // what changed was before the caret
    const caret = Math.max(0, Math.min(before.length, after ? before.length - fromEnd : seen.length - fromEnd));
    box.focus({ preventScroll: true });
    const node = places.findLast((t) => offsets.get(t)! <= caret) ?? places[0];
    if (node) getSelection()!.collapse(node, Math.max(0, Math.min(node.data.length, caret - offsets.get(node)!)));
  }

  // What she can do with one doubtful place, right under it.
  function offer(g: Group, node: HTMLElement, at: number, words: string, block: Block | undefined, from: number, to: number): void {
    if (!node.isConnected) return; // drawn again in the meantime, for example in the other language
    offerLater = older(g);
    if (offerLater) { tools.hidden = true; return; } // an instant, until the change before this one is saved
    const tool = (picture: string, name: string, onclick: () => void) => el("button", { type: "button", onclick }, icon(picture, 17), name);
    const withWords = (now: string) => block ? [block.text.slice(0, from), now, block.text.slice(to)].join(" ").replace(/ +/g, " ") : "";
    const settle = (said: string, now: string) => {
      const before = block?.text ?? "", after = now === words ? before : withWords(now);
      steps.push({ of: g.of, before, after, at });
      if (after !== before) type(text, g.of!, after);
      hear(text, at, true);
      chosen = null;
      saveEdits();
      tools.replaceChildren(el("span", { role: "status" }, said), el("button", { type: "button", onclick: () => stepBack() }, w.undo));
      page.focus({ preventScroll: true });
    };
    const write = () => {
      tools.hidden = true;
      const before = block!.text;
      let cancelled = false, ended = false, changed = false;
      const clean = () => field.innerText.replace(/\s+/g, " ").trim();
      const field = el("span", { class: "typing", role: "textbox", "aria-label": w.fix, contentEditable: "plaintext-only", spellcheck: false,
        onfocus: () => { ended = false; typingIn = g; },
        oninput: () => { changed = true; type(text, block!.of, withWords(clean())); },
        onkeydown: (e: KeyboardEvent) => {
          if (e.isComposing || (e.key !== "Enter" && e.key !== "Escape")) return;
          e.preventDefault();
          cancelled = e.key === "Escape";
          field.blur();
        },
        onblur: () => {
          if (ended) return;
          ended = true;
          if (changed && (cancelled || clean() === words)) type(text, block!.of, before); // some of it may be saved already
          leave(g, before, changed && !cancelled && clean() !== words ? withWords(clean()) : null, at);
        } }, words);
      node.replaceWith(field);
      field.focus({ preventScroll: true });
      getSelection()!.selectAllChildren(field);
    };
    tools.setAttribute("aria-label", w.thisDoubt);
    tools.replaceChildren(...flat([block && tool(PENCIL, words ? w.fix : w.write, write),
      tool(BIN, words ? w.bin : w.noise, () => settle(words ? w.binned : w.settled, "")), words && tool(TICK, w.right, () => settle(w.settled, words))]));
    tools.onkeydown = (e) => { if (e.key === "Escape") { tools.hidden = true; node.focus(); } };
    tools.hidden = false;
    const line = [...node.getClientRects()].at(-1)!, frame = page.getBoundingClientRect();
    tools.style.top = `${line.bottom - frame.top + page.scrollTop + 7}px`;
    tools.style.left = `${Math.max(8, Math.min(line.right - frame.left - page.clientLeft, page.clientWidth - 8) - tools.offsetWidth)}px`;
  }

  if (!editing) stepBack = () => {
    const step = steps.pop();
    if (!step) return;
    if (step.after !== step.before) type(text, step.of!, step.before);
    if (step.at !== null) { hear(text, step.at, false); chosen = reached = step.at; }
    tools.hidden = true;
    saveEdits();
  };

  const counter = el("span", { class: "counter" }, whole(doubts.length));
  function show(index: number, listen = true): void {
    if (!doubts.length) return;
    const mark = (on: boolean) => { for (const n of [doubts[text.spot]?.node, doubts[text.spot]?.tick]) n?.classList.toggle("now", on); };
    mark(false);
    text.spot = (index + doubts.length) % doubts.length;
    chosen = reached = doubts[text.spot].at;
    mark(true);
    counter.textContent = `${whole(text.spot + 1)} / ${whole(doubts.length)}`;
    doubts[text.spot].reach();
    tools.hidden = true;
    doubts[text.spot].offer?.();
    if (listen) playFrom(doubts[text.spot].at - 2);
  }

  const play = el("button", { type: "button", class: "play", onclick: () => (sound.paused ? sound.play().catch(() => {}) : sound.pause()) });
  const seek = el("input", { type: "range", dir: "ltr", min: 0, max: Math.floor(text.seconds), step: 1, value: 0, "aria-label": w.position, "aria-orientation": "vertical",
    oninput: () => { wanted = sound.currentTime = Number(seek.value); showTime(); } });
  const now = el("span"), handle = el("div", { class: "handle", "aria-hidden": "true" }, now);
  const wave = ribbon(text.loud);
  const picture = svg("0 0 380 1000", [["path", { class: "wait", d: wave }], ["path", { class: "wave heard", d: wave }]], { preserveAspectRatio: "none" });
  if (!text.loud && text.sound) api().loudness(text.id).then((loud) => {
    text.loud = loud;
    for (const line of picture.children) line.setAttribute("d", ribbon(loud));
  }).catch(console.error); // it stays thin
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
  const skip = (by: number) => el("button", { type: "button", title: w.skip(by), "aria-label": w.skip(by), "data-key": `skip${by}`,
    onclick: () => { wanted = sound.currentTime = Math.max(0, Math.min(text.seconds, sound.currentTime + by)); showTime(); } }, icon(by < 0 ? BACK : FORTH, 20), whole(SKIP));
  const speeds = SPEEDS.map((times) => el("button", { type: "button", title: w.playSpeed(times), "aria-label": w.playSpeed(times), "data-key": `speed${times}`, onclick: () => setSpeed(times) }, `${whole(times)}×`));
  const showSpeed = () => speeds.forEach((b, i) => b.setAttribute("aria-pressed", String(sound.playbackRate === SPEEDS[i])));
  sound.ontimeupdate = showTime;
  sound.onplay = () => { showPlay(); along = true; follow(); };
  sound.onpause = () => { showPlay(); follow(); };
  sound.onratechange = () => { showSpeed(); follow(); };
  sound.onseeking = () => { along = true; scrolled = -Infinity; follow(); };
  showTime();
  showPlay();
  showSpeed();

  const keys = el("div", { class: "keys" });
  function showKeys(): void {
    counter.textContent = text.spot < 0 ? whole(doubts.length) : `${whole(text.spot + 1)} / ${whole(doubts.length)}`;
    if (doubts.length && counter.isConnected) return; // the button keeps the focus
    keys.replaceChildren(play, doubts.length
      ? el("button", { type: "button", class: "next", onclick: () => show(text.spot + 1) }, el("span", {}, w.nextDoubt), counter)
      : el("p", {}, w.noDoubts));
  }
  const undo = link(w.undoAll, undoEdits, "", { hidden: !text.edited });
  track.append(picture, handle, seek);
  if (!editing) {
    const spot = text.spot;
    lay();
    text.spot = spot; // after changing the language she is still where she was
    reached = doubts[spot]?.at ?? -1;
    showKeys();
    afterSave = () => calmly(lay);
    page.addEventListener("click", (e) => { if (!e.composedPath().includes(tools) && !(e.target as HTMLElement).closest(".doubt")) tools.hidden = true; }); // the button itself may be gone already
  } else {
    showKeys();
    afterSave = () => { layDoubts(); undo.hidden = !text.edited; };
    layDoubts();
    requestAnimationFrame(() => boxes.forEach(grow)); // their height is known only on the page
  }
  if (text.spot >= 0) requestAnimationFrame(() => show(text.spot, false)); // after changing the language, or beginning to edit
  if ("highlights" in CSS) CSS.highlights.delete("found");
  const found = text.found;
  delete text.found; // once: after changing the language she stays where she is
  if (found && !editing) requestAnimationFrame(() => showFound(found));
  requestAnimationFrame(follow); // it may be playing already, for example after changing the language
  page.append(el("div", { class: "sheet", dir: "rtl" }, editing ? blocks() : groups.map((g) => g.box)), tools);
  const file = (work: (id: number) => Promise<boolean>) => async () => { if (!(await work(text.id))) notice(w.textGone); };
  return [el("div", { class: "reading" },
    el("section", {},
      el("div", { class: "side head" },
        el("div", { class: "title" }, el("h1", {}, el("bdi", {}, text.name)),
          !editing && el("div", { class: "versions", role: "group", "aria-label": w.versions }, (["local", "online"] as Engine[]).map((place) =>
            el("button", { type: "button", "aria-pressed": String(text.place === place), "data-key": `from-${place}`, onclick: () => otherText(place) },
              place === "online" ? w.online : w.here)))),
        el("div", { class: "row" }, editing ? [link(w.editDone, finishEditing), undo]
          : [text.paragraphs.some((p) => p.of !== null) && link(w.edit, editAll), undo,
              link(w.asWord, () => saveAs("docx")), link(w.asPdf, () => saveAs("pdf")),
              text.paragraphs.some((p) => p.of !== null) && link(w.asSubtitles, () => saveAs("srt")),
              link(w.openText, file((id) => api().open_text(id))), link(w.showInFolder, file((id) => api().show_text(id)))])),
      page),
    text.sound
      ? el("aside", { class: "player", "aria-label": w.play },
          track, el("div", { class: "pace", dir: "ltr" }, skip(-SKIP), skip(SKIP), speeds), keys) // like every player, not mirrored
      : el("aside", { class: "player" }, el("p", {}, w.soundMoved)))];
}

// The text of the same recording from the other place. The first time it has to be written; then she can go back and forth.
async function otherText(place: Engine): Promise<void> {
  const { id, seconds, place: from } = reading!, w = say(), { online, local } = state!;
  if (place === from) return;
  await saveEdits();
  if (reading?.id !== id) return;
  if (unsaved.size) return; // the notice says so. Her words must be safe in the text they belong to.
  if (reading.others.includes(place)) return still(async () => {
    const kept = await api().switch_text(id, place);
    forgetTyped(id);
    steps = [];
    reading = { ...kept.text, spot: -1, editing: false };
    notice(kept.text.behind ? w.editKept : kept.other ? w.otherFile(kept.other) : w.nowText(place));
  });
  if (place === "online" && !online.ready) return notice(w.onlineNoKey);
  if (place === "local" && !local.ready) return notice(w.hereLater);
  const time = state![place].speed ? [upper(about(seconds / state![place].speed!))] : [];
  if (!(await ask(w.otherTitle(place), [...time, place === "online" ? upper(dollars((seconds / 3600) * online.price)) : w.free],
    w.otherText(place, online.service), w.otherYes(place), w.otherNo))) return;
  await still(async () => { await api().write_again(id, place); go("list"); });
}
// Nothing can be typed until the page shows the other text.
async function still(work: () => Promise<unknown>): Promise<void> {
  const key = (document.activeElement as HTMLElement | null)?.dataset?.key;
  $("main").inert = true;
  try { await act(work); } finally { $("main").inert = false; }
  if (key) [...document.querySelectorAll<HTMLElement>("[data-key]")].find((n) => n.dataset.key === key)?.focus({ preventScroll: true });
}

async function askCredit(): Promise<void> {
  credit = "asking";
  const answer = await api().credit().catch((): Credit => ({ left: null, used: null, problem: "busy" }));
  credit = answer;
  drawn = "";
  draw();
}

// About, and new versions
const update = () => act(async () => {
  const w = say(), found = state!.update!;
  if (!found.installs) return api().open_link("releases"); // not the installed app
  if (state!.running || state!.stopping) return notice(w.updateNotNow);
  const size = found.here ? [] : [w.megabytes(found.megabytes)];
  if (await ask(w.updateTitle(found.version), size, w.updateText, w.updateYes, w.updateNo) && !(await api().update())) notice(w.updateNotNow);
});

function aboutSection(): Child {
  const { version, author, newest, update: found } = state!, w = say(), leads = { role: "link" };
  const news = found && (found.part !== null ? w.updating(found.part) : found.failed ? w.updateFailed : w.newVersion(found.version));
  return el("section", { class: "side about", "aria-label": w.aboutTitle },
    el("div", { class: "row" }, el("h2", {}, w.aboutTitle), el("span", { class: "soft" }, w.version(version)), newest && el("span", { class: "soft" }, w.newest),
      news && el("p", { class: "last", role: "status" }, news),
      found?.part === null && link(found.failed ? w.retry : w.update, update, "", { "data-key": "update" })),
    el("div", { class: "row" },
      el("p", {}, w.madeBy, " ", el("bdi", {}, link(author, () => act(() => api().open_link("author")), "inline", leads))),
      link(w.project, () => act(() => api().open_link("project")), "inline", leads),
      el("p", { class: "soft" }, w.thanks)));
}

// Searching all texts. It stays as it was when she comes back from reading.
const look = { query: "", asked: "", answer: null as Answer | "asking" | null, turn: 0, all: new Set<number>(), top: 0 }; // `all`: recordings with every place shown
async function search(): Promise<void> {
  const turn = ++look.turn;
  if (look.asked !== look.query.trim()) { look.all.clear(); look.top = 0; }
  look.asked = look.query.trim();
  if (!look.asked) { look.answer = null; return showSearch(); }
  if (!look.answer) { look.answer = "asking"; showSearch(); }
  try {
    await saveEdits(); // what she just corrected counts
    const asked = look.asked, answer = await api().search(asked, null);
    for (const id of look.all) {
      const all = (await api().search(asked, id)).found?.[0];
      if (all) answer.found = answer.found!.map((f) => (f.id === id ? all : f));
    }
    if (turn === look.turn) look.answer = answer;
  } catch (error) {
    console.error(error);
    if (turn === look.turn) look.answer = null;
    notice(say().failedAction);
  }
  showSearch();
}
function showSearch(): void {
  if (view !== "search") return;
  const box = $<HTMLInputElement>("query"), caret = document.activeElement === box ? box.selectionStart : null;
  drawn = "";
  draw();
  document.querySelector(".search .page")!.scrollTop = look.top;
  if (caret !== null) $<HTMLInputElement>("query").setSelectionRange(caret, caret);
}
async function searchAll(id: number): Promise<void> {
  const turn = look.turn, all = (await api().search(look.asked, id)).found?.[0], shown = look.answer;
  if (!all || turn !== look.turn || !shown || shown === "asking") return;
  look.all.add(id);
  shown.found = shown.found!.map((f) => (f.id === id ? all : f));
  showSearch();
}

function searchScreen(): Child[] {
  const w = say(), { answer, asked } = look, found = answer && answer !== "asking" ? answer.found : null;
  const box = el("input", { type: "search", id: "query", value: look.query, "aria-label": w.searchFor, placeholder: w.searchFor, dir: look.query ? "auto" : document.documentElement.dir, autocomplete: "off", spellcheck: false, "data-key": "query",
    oninput: () => { look.query = box.value; box.dir = box.value ? "auto" : document.documentElement.dir; }, onkeydown: (e: KeyboardEvent) => { if (e.key === "Enter" && !e.isComposing) search(); } });
  const words = (h: Hit) => el("p", { lang: "fa", dir: "rtl" }, h.before && `${h.before} `, el("mark", {}, h.words), h.after && ` ${h.after}`);
  const said = !answer ? w.searchNote : answer === "asking" ? w.searching : !found ? w.searchShort : !found.length ? w.searchNothing(asked) : "";
  return [
    el("div", { class: "search" },
      el("div", { class: "side" }, box),
      el("div", { class: "page", onscroll: (e: Event) => { look.top = (e.target as HTMLElement).scrollTop; }, role: "region", "aria-label": w.search },
        el("div", { class: "sheet" }, said && el("p", { role: "status" }, said),
          found && !found.length && (answer as Answer).aside > 0 && el("p", { class: "soft" }, w.searchAside((answer as Answer).aside)),
          found?.map((f) => el("section", {},
            el("div", { class: "row" }, el("h2", {}, el("bdi", {}, f.name)), el("span", { class: "soft" }, f.count ? w.places(f.count) : w.inName),
              link(w.read, () => act(() => read(f.id, undefined, "search")), "read last", { "aria-label": `${w.read}: ${f.name}`, "data-key": `read${f.id}` })),
            f.hits.map((h) => el("button", { type: "button", class: "part hit", "data-key": `hit${f.id}/${h.at}`, onclick: () => act(() => read(f.id, h, "search")) }, el("span", {}, clock(h.at)), words(h))),
            f.hits.length < f.count && link(w.searchAll(f.count), () => act(() => searchAll(f.id)), "inline", { "data-key": `all${f.id}` })))))),
    bar([found?.length ? el("h2", { class: "sum" }, w.searchFound(found.reduce((n, f) => n + f.count, 0), found.length)) : null,
      answer && answer !== "asking" && answer.busy > 0 && el("p", {}, w.searchBusy(answer.busy))],
      button(w.search, () => search(), "main", { "data-key": "go" }))];
}

// Settings
function settingsScreen(): Child[] {
  const { local, online, folder, running, stopping } = state!, w = say();
  const section = (title: string, ...items: Child[]) => el("section", { class: "side" }, el("h2", {}, title), items);
  const { download, download_failed } = local;
  // While the list may be open nothing is drawn, or it would close under her hand.
  const open = () => { choosing = true; }, closed = () => { choosing = false; };
  const models = el("span", { class: "choose" }, el("select", { id: "model", "aria-label": w.speed, "data-key": "model",
    disabled: running || stopping || local.measuring || download !== null,
    onpointerdown: open, onkeydown: open, onblur: closed,
    onchange: (e: Event) => {
      const name = (e.target as HTMLSelectElement).value;
      closed();
      act(async () => {
        const half = state!.files.filter((f) => started(f) && f.engine === "local").length;
        if ((!half || await ask(w.modelTitle, [], w.modelText(half), w.modelYes, w.modelNo)) && !(await api().choose_model(name))) notice(w.notNow);
        drawn = "";
      });
    } },
    local.models.map((m, n) => el("option", { value: m.name, selected: m.name === local.model },
      [m.title, !n && w.recommended, !m.here && w.megabytes(m.megabytes)].filter(Boolean).join(lang === "fa" ? "، " : ", ")))), icon(DOWN));

  const keyBox = el("input", { type: "password", id: "key", autocomplete: "off", dir: "ltr", "data-key": "key" });
  const saveKey = () => act(async () => {
    if (!(await api().save_key(keyBox.value))) return notice(w.keyNotSaved);
    keyBox.blur(); // or the new state would not be drawn
    drawn = "";
    askCredit();
  });
  keyBox.addEventListener("keydown", (e) => { if (e.key === "Enter") saveKey(); });

  // The place that is selected first. The circles are the titles of the two sections it is about.
  const first = online.ready ? state!.place : "local";
  const place = (engine: Engine, title: string, model: string, ...items: Child[]) => el("section", { class: "side", "aria-label": title },
    el("h2", {}, el("label", { class: "pick" }, el("input", { type: "radio", name: "place", checked: first === engine, disabled: engine === "online" && !online.ready,
      "data-key": `place-${engine}`, onchange: () => { choice = null; act(() => api().set_place(engine)); } }), title), el("bdi", { class: "soft" }, model)), items);
  const money = (): Child[] => {
    if (!online.ready) return [el("p", {}, w.creditNoKey)];
    if (credit === null || credit === "asking") return [el("p", {}, w.creditAsking)];
    const { left, used, problem } = credit;
    const again = link(w.creditAgain, () => { askCredit(); drawn = ""; draw(); }, "last");
    if (left !== null) return [el("div", { class: "time" }, el("b", {}, amount(left)), el("span", {}, w.creditUnit), again),
      el("p", {}, [w.creditHours(Math.floor(left / online.price)), used !== null ? w.creditUsed(used) : ""].join(" "))];
    return [
      el("p", {}, problem === "not_told" || !problem ? w.creditNotTold(online.service) : problem === "bad_key" ? w.trouble.bad_key!.what(0)
        : problem === "offline" ? w.trouble.offline!.title : w.creditNoAnswer),
      problem === "not_told" ? el("p", {}, w.spent(online.spent)) : used !== null ? el("p", {}, w.creditUsed(used)) : null,
      problem !== "not_told" ? el("div", {}, again) : null];
  };

  return [el("div", { class: "settings", "data-scroll": "settings" },
    place("local", w.speed, local.title, local.ready
      ? [local.measuring ? el("div", { class: "time words" }, w.measuring) : local.speed ? time(3600 / local.speed, w.perHour, "div") : el("p", {}, w.noSpeed),
          el("div", { class: "row" }, models, link(w.measureAgain, () => act(() => api().measure()), "last", { disabled: local.measuring || running }))]
      : download !== null
        ? [el("p", {}, w.language.loading), el("p", {}, w.language.part(download)), models, el("div", {}, link(w.language.stop, () => act(() => api().stop_model())))]
        : [el("p", {}, download_failed ? w.language.nextFailed : w.language.what), models, el("div", {}, link(w.language.download, () => act(() => api().get_model())))]),
    place("online", w.onlineTitle, "ElevenLabs Scribe v3", online.ready
      ? [el("p", { class: "thin" }, w.keySaved(online.service)), el("p", {}, w.onlineSound(online.service)), el("div", {}, link(w.forgetKey, () => act(async () => { await api().forget_key(); credit = null; })))]
      : [el("label", { htmlFor: "key" }, w.keyLabel), keyBox, el("div", {}, link(w.saveKey, saveKey))]),
    section(w.folderTitle, path(folder), el("div", { class: "row" }, link(w.openFolder, openFolder), link(w.change, chooseFolder),
      el("label", { class: "pick last" }, el("input", { type: "checkbox", checked: state!.follow, "data-key": "follow", onchange: (e: Event) => { const on = (e.target as HTMLInputElement).checked; act(() => api().set_follow(on)); } }), w.follow))),
    section(w.credit, money()), aboutSection()),
    bar(el("p", {}, w.placeNote), button(w.toList, () => go("list"), "main", { "data-key": "go" }))];
}

// Drawing
function go(where: View): void {
  view = where;
  choosing = false;
  if (where !== "read") { sound.pause(); saveEdits(); reading = null; }
  if (where === "settings" && state?.online.ready) askCredit();
  const top = look.top; // drawing begins at the top
  drawn = "";
  draw();
  if (where === "search") {
    document.querySelector(".search .page")!.scrollTop = look.top = top;
    const box = $<HTMLInputElement>("query");
    box.focus({ preventScroll: true });
    if (look.query) search(); // she may have corrected something since
  }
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
  $<HTMLImageElement>("logo").alt = w.name; // the bar shows only the logo
  $("places").setAttribute("aria-label", w.sections);
  $("demo").textContent = w.demo;
  $("demo").hidden = !state!.demo;
  $("news").textContent = w.news;
  $("news").hidden = !state!.update;
  $("news").onclick = () => { go("settings"); document.querySelector(".about")?.scrollIntoView(); };
  const places: [View, string][] = [["list", w.recordings], ["search", w.search], ["guide", w.guide], ["settings", w.settings]];
  $("places").replaceChildren(...places.map(([where, text]) => el("button", { type: "button", "data-key": `go-${where}`,
    "aria-current": view === where || (view === "read" && where === readFrom) ? "page" : null, onclick: () => go(where) }, text)));
  for (const node of document.querySelectorAll<HTMLElement>("[data-lang]")) node.setAttribute("aria-pressed", String(node.dataset.lang === lang));
}

function draw(): void {
  if (!state) return;
  // The reading screen never changes by itself, and redrawing it would lose her place.
  const key = view === "read" ? `read${reading!.id}${lang}${reading!.editing}${reading!.place}` : view === "search" ? `search${lang}` : JSON.stringify([view, choice, topic, lang, state]);
  if (key === drawn) return;
  // Don't take a field away while she is typing in it.
  if (view === "settings" && drawn && (choosing || document.activeElement?.matches("#key"))) return;
  drawn = key;
  const focus = (document.activeElement as HTMLElement | null)?.dataset?.key;
  const places = new Map([...document.querySelectorAll<HTMLElement>("[data-scroll]")].map((n) => [n.dataset.scroll, n.scrollTop]));
  drawTop();
  const screen = view === "read" ? readScreen() : view === "search" ? searchScreen() : view === "guide" ? guideScreen() : view === "settings" ? settingsScreen() : listScreen();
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

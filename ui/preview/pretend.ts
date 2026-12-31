// A pretend Python, only for looking at the panel in a browser. It lives outside the app and is never shipped.
// Choose a moment with the small menu in the corner, or press the real buttons: they work.
// With a real sample (bench/sample.py) the names, lengths, texts, doubtful places and sound are those of your recordings.
// Moments that need more recordings than you have show the same ones again, with a number.

declare function notice(text: string): void; // the panel's own, from app.ts
interface Window { folder?: string; real?: { name: string; seconds: number; marks: number; words: [string, number, number, number | null][]; paragraphs: Transcript["paragraphs"]; loud: number[] }[] }

{
  const real = window.real ?? [];
  const sampleOf = (f: { id: number }) => real[(f.id - 1) % real.length];
  const name = (n: number) => `ریاضی، جلسهٔ ${n.toLocaleString("fa-IR")}`;
  const lengths = [2820, 3240, 2580, 5400, 3060, 4380];
  const recording = (i: number, more: Partial<Recording> = {}): Recording => {
    const f: Recording = { id: i + 1, name: name(i + 1), seconds: lengths[i % 6], engine: "local", state: "waiting", progress: 0, error: null, marks: 0, again: false, held: false, lost: 0, ...more };
    const mine = real.length ? sampleOf(f) : null;
    if (mine) Object.assign(f, { name: i < real.length ? mine.name : `${mine.name} ${i + 1}`, seconds: mine.seconds, marks: f.state === "done" ? mine.marks : 0 });
    return f;
  };
  const finished: Partial<Recording> = { state: "done", progress: 1, marks: 17 };
  const LONG = "Math_Grade11_Session05_Derivatives-and-Instantaneous-Velocity_Recorded-from-the-back-row_2026-11-14";
  const list = (...firsts: Partial<Recording>[]) => lengths.map((_, i) => recording(i, { ...(i === 4 ? { name: LONG } : {}), ...firsts[i] }));
  const SAID = "خب بچه‌ها، سلام. جلسهٔ پیش رسیدیم به سرعت متوسط، امروز می‌خواهیم ببینیم سرعت در یک لحظه یعنی چی. فرض کنید از خونه تا مدرسه ده کیلومتره و شما بیست دقیقه‌ای می‌رسید. این می‌شه متوسط. ولی وسط راه پشت چراغ قرمز وایسادید، اون‌جا سرعتتون صفر بوده. پس متوسط همه‌چیز رو به ما نمی‌گه. حالا دفترهاتون رو باز کنید، این شکل رو با هم بکشیم.".split(" ");
  // The last words before the place it has reached.
  const recentOf = (f: Recording): string => {
    if (f.engine === "online") return "";
    if (real.length) return sampleOf(f).words.filter(([, start]) => start < f.progress * f.seconds).slice(-24).map(([text]) => text).join(" ");
    const at = Math.floor(f.progress * 400);
    return Array.from({ length: 24 }, (_, i) => SAID[(at + i) % SAID.length]).join(" ");
  };

  const fresh = (): PanelState => ({
    version: "0.1.0", demo: true, language: (localStorage.getItem("language") as Lang) || "fa", files: [], running: false, stopping: false, hold: null, recent: "", battery: false,
    local: { ready: true, speed: 30, measuring: false, download: null, download_failed: false, model: "tinyasr", title: "TinyASR",
      models: [{ name: "tinyasr", title: "TinyASR", megabytes: 38, here: true }, { name: "shenava-transducer", title: "Shenava", megabytes: 136, here: false }] },
    online: { ready: true, service: "elevenlabs", speed: 40, price: 0.2, spent: 1.35 },
    place: "local", follow: localStorage.getItem("follow") !== "no",
    folder: window.folder ?? "C:\\Users\\Saa\\Documents\\roonevis", home: "C:\\Users\\Saa\\AppData\\Local\\Roonevis",
    author: "n9e6y", newest: true, update: null,
  });

  const newer: NonNullable<PanelState["update"]> = { version: "0.5.0", megabytes: 48, part: null, failed: false, here: false, installs: true };
  const moments: Record<string, () => Partial<PanelState>> = {
    "Start": () => ({}),
    "Ready": () => ({ files: list() }),
    "Writing": () => ({ files: list(finished, { state: "writing", progress: 0.42 }), running: true }),
    "Writing online, on battery": () => ({ files: list(finished, { state: "writing", engine: "online", progress: 0.1 }, { engine: "online" }), running: true, battery: true }),
    "Through OpenRouter, in parts": () => ({ files: list(finished, { state: "writing", engine: "online", progress: 0.35 }, { engine: "online" }), running: true, online: { ...fresh().online, service: "openrouter" } }),
    "OpenRouter, credit used up": () => ({ files: list(finished, { engine: "online", progress: 0.35 }, { engine: "online" }), hold: { kind: "no_credit", engine: "online" }, online: { ...fresh().online, service: "openrouter" } }),
    "OpenRouter, paused": () => ({ files: list(finished, { engine: "online", progress: 0.35 }), online: { ...fresh().online, service: "openrouter" } }),
    "OpenRouter, ready": () => ({ files: list(), online: { ...fresh().online, service: "openrouter" } }),
    "Half done": () => ({ files: list(finished, { progress: 0.42 }) }),
    "No internet": () => ({ files: list(finished, { engine: "online" }), hold: { kind: "offline", engine: "online" }, running: true }),
    "Too little credit": () => ({ files: list(finished, { engine: "online" }), hold: { kind: "no_credit", engine: "online" } }),
    "Online text failed": () => ({ files: list(finished, { state: "failed", error: "rejected", engine: "online", again: true }) }),
    "Second text, no credit": () => ({ files: list(finished, { engine: "online", again: true }, ...Array(4).fill(finished)), hold: { kind: "no_credit", engine: "online", file: 2 } }),
    "Second text, no answer": () => ({ files: list(finished, { state: "unknown", engine: "online", again: true, lost: 0.02 }), local: { ...fresh().local, ready: false } }),
    "Only the second text": () => ({ files: list({ engine: "online", held: true }, { state: "writing", progress: 0.3, again: true }, ...Array(4).fill(finished)), running: true }),
    "Prefers online": () => ({ files: list(), place: "online", online: { ...fresh().online, service: "openrouter" } }),
    "No answer": () => ({ files: list(finished, { state: "unknown", engine: "online", lost: 0.02 }) }),
    "No model yet": () => ({ files: list(), local: { ...fresh().local, ready: false, speed: null } }),
    "No key either": () => ({ files: list(), local: { ...fresh().local, ready: false, speed: null }, online: { ...fresh().online, ready: false } }),
    "Paused, rest online": () => ({ files: list(finished, { progress: 0.42 }, { engine: "online" }, { engine: "online" }), recent: recentOf(recording(1, { progress: 0.42 })) }),
    "One recording": () => ({ files: [recording(0)] }),
    "60 being written": () => ({ files: Array.from({ length: 60 }, (_, i) => recording(i, i < 3 ? finished : i === 3 ? { state: "writing", progress: 0.3 } : {})), running: true }),
    "All done": () => ({ files: list(finished, finished, finished, finished, finished, finished) }),
    "One failed": () => ({ files: list(finished, finished, { state: "failed", error: "broken" }, finished, finished, finished) }),
    "New version": () => ({ files: list(finished), newest: false, update: { ...newer } }),
    "New version, no internet": () => ({ files: list(finished), newest: false, update: { ...newer, failed: true } }),
    "New version, while writing": () => ({ files: list(finished, { state: "writing", progress: 0.42 }), running: true, newest: false, update: { ...newer, here: true } }),
    "60 recordings, long names": () => ({ files: Array.from({ length: 60 }, (_, i) => recording(i, { ...(i < 9 ? finished : {}), ...(i === 2 ? { name: "Voice recording 2026-11-14 physics second term, extra session with questions from the whole class (copy)" } : {}) })) }),
  };

  let now = fresh();
  const show = (moment: string) => { now = { ...fresh(), ...moments[moment]() }; };

  setInterval(() => { // a pretend minute passes every second
    const { files, local } = now;
    if (local.download !== null) {
      local.download += 0.08;
      if (local.download >= 1) { Object.assign(local, { download: null, ready: true, speed: 30 }); local.models.find((m) => m.name === local.model)!.here = true; }
    }
    if (now.update && now.update.part !== null && (now.update.part += 0.08) >= 1) { now.update.part = null; now.update.here = true; onlyHere("nothing was installed"); }
    if (!now.running || now.hold) return;
    let busy = files.find((f) => f.state === "writing");
    if (!busy) {
      busy = files.find((f) => f.state === "waiting");
      if (!busy) { now.running = false; return; }
      busy.state = "writing";
    }
    busy.progress = Math.min(1, busy.progress + (60 * local.speed!) / busy.seconds / 20);
    now.recent = recentOf(busy);
    if (busy.progress === 1 && busy.again) { texts.set(busy.id, [...(texts.get(busy.id) ?? []), placeOf(busy.id)]); busy.again = false; keep(busy.id, places.get(busy.id) ?? "local"); places.set(busy.id, busy.engine); }
    else if (busy.progress === 1) places.set(busy.id, busy.engine);
    if (busy.progress === 1) Object.assign(busy, finished, real.length ? { marks: sampleOf(busy).marks } : {});
  }, 1000);

  function silence(seconds: number): string { // something the player can move through
    const rate = 3000, bytes = new Uint8Array(44 + seconds * rate).fill(128), view = new DataView(bytes.buffer);
    [..."RIFF"].forEach((c, i) => view.setUint8(i, c.charCodeAt(0)));
    view.setUint32(4, 36 + seconds * rate, true);
    [..."WAVEfmt "].forEach((c, i) => view.setUint8(8 + i, c.charCodeAt(0)));
    view.setUint32(16, 16, true); view.setUint16(20, 1, true); view.setUint16(22, 1, true);
    view.setUint32(24, rate, true); view.setUint32(28, rate, true); view.setUint16(32, 1, true); view.setUint16(34, 8, true);
    [..."data"].forEach((c, i) => view.setUint8(36 + i, c.charCodeAt(0)));
    view.setUint32(40, seconds * rate, true);
    return URL.createObjectURL(new Blob([bytes], { type: "audio/wav" }));
  }

  // What she typed replaces the part of the paragraph that she changed, with its doubtful places. The real rules are in editing.py.
  type Paragraphs = Transcript["paragraphs"];
  const edits = new Map<number, Map<number, Paragraphs>>(), settled = new Map<number, Set<number>>(), seen = new Map<string, Paragraphs>();
  // Two texts of one recording, each with its own corrections. `texts`: where the ones she isn't using were written.
  const places = new Map<number, Engine>(), texts = new Map<number, Engine[]>(), aside = new Map<string, [Map<number, Paragraphs> | undefined, Set<number> | undefined]>();
  const placeOf = (id: number) => places.get(id) ?? "local";
  const keep = (id: number, place: Engine) => { aside.set(`${id}${place}`, [edits.get(id), settled.get(id)]); edits.delete(id); settled.delete(id); };
  const swap = (id: number, place: Engine) => {
    const from = placeOf(id), [mine, done] = aside.get(`${id}${place}`) ?? [];
    keep(id, from);
    if (mine) edits.set(id, mine);
    if (done) settled.set(id, done);
    places.set(id, place);
    texts.set(id, [from]);
  };
  const textOf = (list: Paragraphs) => list.map((p) => p.runs.map((r) => r.text).join(" ").split(/ +/).filter(Boolean).join(" ")).join("\n");
  function transcript(id: number): Transcript {
    const text = original(id), mine = edits.get(id), done = settled.get(id);
    const settle = (runs: Run[]) => runs.flatMap((r): Run[] => (r.at === null || !done?.has(r.at) ? [r] : r.text ? [{ ...r, at: null, reason: null }] : []));
    const paragraphs = text.paragraphs.flatMap((p) => mine?.get(p.of!) ?? [p]).map((p) => ({ ...p, runs: settle(p.runs) }));
    now.files.find((f) => f.id === id)!.marks = paragraphs.flatMap((p) => p.runs).filter((r) => r.at !== null).length;
    return { ...text, edited: !!mine?.size || !!done?.size, paragraphs, place: placeOf(id), others: texts.get(id) ?? [] };
  }
  function edit(id: number, of: number, typed: string): void {
    if (!edits.has(id)) edits.set(id, new Map());
    const mine = edits.get(id)!, first = original(id).paragraphs.filter((p) => p.of === of), before = mine.get(of) ?? first;
    const lines = typed.split("\n").map((l) => l.split(/\s+/).filter(Boolean).join(" ")).filter((l, i) => l || !i), key = (t: string) => `${id}/${of}/${t}`;
    seen.set(key(textOf(before)), before); // so that taking a step back brings its doubtful places back too
    const known = lines.join("\n") === textOf(first) ? first : seen.get(key(lines.join("\n")));
    if (known) { known === first ? mine.delete(of) : mine.set(of, known); return; }
    if (lines.length > 1 || before.length > 1) { mine.set(of, lines.map((t) => ({ ...first[0], runs: t ? [{ text: t, at: null, reason: null, times: t.split(" ").map(() => first[0].start) }] : [] }))); return; }
    const words = lines[0].split(" ").filter(Boolean), old = before[0].runs.flatMap((r): Run[] => (r.text ? r.text.split(" ").map((t, i) => ({ ...r, text: t, times: [r.times[i]] })) : [r]));
    const said = old.filter((r) => r.text).length;
    let same = 0, end = 0;
    while (same < Math.min(said, words.length) && old.filter((r) => r.text)[same].text === words[same]) same++;
    while (end < Math.min(said, words.length) - same && old.filter((r) => r.text).at(-1 - end)!.text === words.at(-1 - end)) end++;
    let n = 0;
    const head: Run[] = [], tail: Run[] = [];
    for (const r of old) { if (r.text) n++; if (n <= same) head.push(r); else if (n > said - end) tail.push(r); }
    const runs: Run[] = [], near = head.findLast((r) => r.text)?.times[0] ?? before[0].start;
    for (const r of [...head, ...words.slice(same, words.length - end).map((t): Run => ({ text: t, at: null, reason: null, times: [near] })), ...tail]) {
      const last = runs.at(-1);
      if (last && last.at === r.at && last.text && r.text) { last.text += ` ${r.text}`; last.times.push(...r.times); } else runs.push({ ...r, times: [...r.times] });
    }
    mine.set(of, [{ ...before[0], runs }]);
  }
  function original(id: number): Transcript {
    const file = now.files.find((f) => f.id === id)!;
    if (real.length) return { id, name: file.name, seconds: file.seconds, paragraphs: sampleOf(file).paragraphs.map((p, of) => ({ ...p, of })), edited: false, behind: false, sound: `/sound/${(id - 1) % real.length}`, text_exists: true, loud: sampleOf(file).loud, place: "local", others: [] };
    const reasons: Reason[] = ["unsure", "unwritten", "seam", "repeat", "unsure"];
    const paragraphs = Array.from({ length: 17 }, (_, p) => {
      const start = (p * file.seconds) / 17, words = Array.from({ length: 58 }, (_, i) => SAID[(p * 9 + i) % SAID.length]);
      const reason = reasons[p % 5], cut = 12 + ((p * 7) % 30), at = start + cut * 0.45;
      const doubtful = reason === "unwritten" ? "" : words.splice(cut, reason === "seam" ? 3 : 1).join(" ");
      const times = (from: number, text: string) => (text ? text.split(" ").map((_, i) => from + i * 0.45) : []), left = words.slice(0, cut).join(" "), right = words.slice(cut).join(" ");
      return { of: p, start, runs: [{ text: left, at: null, reason: null, times: times(start, left) }, { text: doubtful, at, reason, times: times(at, doubtful) }, { text: right, at: null, reason: null, times: times(start + (cut + 3) * 0.45, right) }] };
    });
    return { id, name: file.name, seconds: file.seconds, paragraphs, edited: false, behind: false, sound: silence(file.seconds), text_exists: true, loud: null, place: "local", others: [] };
  }

  const begin = (engine: Engine) => {
    for (const f of now.files) if (f.state === "waiting" && f.engine !== engine && !(f.engine === "local" && f.progress)) Object.assign(f, { engine, progress: 0 });
    now.hold = null;
    now.running = true;
  };
  // The preview touches no files, and must not let anyone look for one. After the panel's own message, this one stays.
  const onlyHere = (what: string) => { setTimeout(() => notice(`Preview only: ${what}. The real window does it: uv run roonevis panel`), 50); };
  window.pywebview = { api: {
    state: async () => structuredClone(now),
    set_language: async (language) => { now.language = language; localStorage.setItem("language", language); },
    choose_files: async () => {
      if (real.length) { now.files = real.map((_, i) => recording(i)); return { added: real.length, known: 0, skipped: [] }; }
      now.files = list(); return { added: 6, known: 0, skipped: [{ name: "خراب.mp3", why: "broken" }] }; },
    remove: async (id) => { const f = now.files.find((f) => f.id === id)!; if (f.again) Object.assign(f, finished, { again: false, error: null, engine: placeOf(id) }); else now.files = now.files.filter((f) => f.id !== id); },
    retry: async (id) => { Object.assign(now.files.find((f) => f.id === id)!, { state: "waiting", engine: "local", error: null }); },
    clear_finished: async () => { now.files = now.files.filter((f) => f.state !== "done"); },
    start: async (engine) => begin(engine),
    resume: async () => { now.hold = null; now.running = true; },
    pause: async () => { now.running = false; for (const f of now.files) if (f.state === "writing") f.state = "waiting"; },
    settle: async (id, engine) => { Object.assign(now.files.find((f) => f.id === id)!, { state: "waiting", engine }); now.running = true; },
    transcript: async (id) => transcript(id),
    edit: async (id, of, text) => {
      edit(id, of, text);
      return { text: transcript(id), other: null };
    },
    heard: async (id, at, done) => {
      if (!settled.has(id)) settled.set(id, new Set());
      if (done) settled.get(id)!.add(at); else settled.get(id)!.delete(at);
      return { text: transcript(id), other: null };
    },
    typing: async () => {},
    restore: async (id) => { edits.delete(id); settled.delete(id); return { text: transcript(id), other: null }; },
    export: async (id, kind) => {
      const name = `${now.files.find((f) => f.id === id)!.name}.${kind}`;
      onlyHere(`no file was made (${name})`);
      return { name };
    },
    search: async (query, id) => { // the real rules are in search.py
      const plain = (t: string) => t.replace(/[^\p{L}\p{N}\u200c]/gu, ""), looked = query.split(/\s+/).map(plain).filter(Boolean);
      if (looked.join("").length < 2) return { found: null, busy: 0, aside: 0 };
      const found = now.files.filter((f) => f.state === "done" && (id === null || f.id === id)).map((f): Found => {
        const said = transcript(f.id).paragraphs.flatMap((p) => p.runs).flatMap((r) => r.text.split(" ").filter(Boolean).map((t, i): [string, number] => [t, r.times[i]]));
        const some = (from: number, to: number) => said.slice(Math.max(0, from), to).map(([t]) => t).join(" "), n = looked.length;
        const hits = said.flatMap(([, at], i): Hit[] => looked.every((q, k) => said[i + k] && plain(said[i + k][0]).startsWith(q))
          ? [{ at, until: said[i + n - 1][1], before: some(i - 8, i), words: some(i, i + n), after: some(i + n, i + n + 14) }] : []);
        return { id: f.id, name: f.name, seconds: f.seconds, named: f.name.includes(query.trim()), count: hits.length, hits: id === null ? hits.slice(0, 5) : hits };
      });
      return { found: found.filter((f) => f.count || f.named).reverse(), busy: 0, aside: 0 };
    },
    playable: async () => null,
    loudness: async (id) => Array.from({ length: 48 }, (_, i) => // invented, like the lesson
      Math.sin(i / 3 + id) + Math.sin(i / 7 + id * 2) < -0.9 ? 0.04 : 0.45 + 0.55 * Math.abs(Math.sin(i * 12.9 + id * 78.2))),
    open_text: async () => { onlyHere("no file was opened"); return true; },
    show_text: async () => { onlyHere("no folder was opened"); return true; },
    open_folder: async () => { onlyHere("no folder was opened"); return true; },
    choose_folder: async () => { // a browser can't open the real question, so type a folder here
      now.folder = prompt("Preview only. The real window opens the folder chooser of your computer.", now.folder) || now.folder;
      return true;
    },
    choose_model: async (name) => {
      if (now.running) return false;
      now.local.model = name;
      now.local.title = name === "tinyasr" ? "TinyASR" : "Shenava";
      now.local.ready = now.local.models.find((m) => m.name === name)!.here;
      return true;
    },
    set_place: async (place) => { now.place = place; },
    set_follow: async (on) => { now.follow = on; localStorage.setItem("follow", on ? "yes" : "no"); },
    credit: async () => { await new Promise((r) => setTimeout(r, 300)); return now.online.service === "openrouter" ? { left: 4.15, used: 0.85, problem: null } : { left: null, used: null, problem: "not_told" }; },
    write_again: async (id, engine) => { Object.assign(now.files.find((f) => f.id === id)!, { state: "waiting", engine, progress: 0, again: true }); now.running = true; return true; },
    switch_text: async (id, place) => { swap(id, place); return { text: transcript(id), other: null }; },
    save_key: async (key) => { now.online.service = key.trim().startsWith("sk-or-") ? "openrouter" : "elevenlabs"; return (now.online.ready = !!key.trim()); },
    forget_key: async () => { now.online.ready = false; },
    get_model: async () => { now.local.download = 0; },
    stop_model: async () => { now.local.download = null; },
    open_link: async (what) => { onlyHere(`no page was opened (${what})`); },
    update: async () => { if (now.running) return false; Object.assign(now.update!, { part: 0, failed: false }); return true; },
    measure: async () => { now.local.measuring = true; setTimeout(() => (now.local.measuring = false), 2000); },
  } };

  addEventListener("DOMContentLoaded", () => {
    const menu = document.createElement("select");
    menu.id = "moment";
    menu.title = "Preview only: jump to a moment";
    menu.style.cssText = "position:fixed;bottom:12px;left:12px;z-index:9;font:14px sans-serif;padding:7px 10px;border-radius:8px;border:1px solid #0B0D14;background:#fff;color:#0B0D14;direction:ltr";
    menu.append(...Object.keys(moments).map((m) => new Option(m)));
    menu.value = decodeURIComponent(location.hash.slice(1)) in moments ? decodeURIComponent(location.hash.slice(1)) : "Start";
    show(menu.value);
    menu.onchange = () => { location.hash = encodeURIComponent(menu.value); location.reload(); };
    document.body.append(menu);
  });
}

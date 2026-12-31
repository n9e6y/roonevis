// The guide: one subject at a time, in short sentences. Every claim here must be true of the code.

type Topic = "steps" | "where" | "during" | "listen" | "doubts" | "correct" | "files" | "trouble";
const TOPICS: Topic[] = ["steps", "where", "during", "listen", "doubts", "correct", "files", "trouble"];
let topic: Topic = "steps";

type Fact = [string, string];
interface GuideText {
  names: Record<Topic, string>;
  count: (n: number) => string;
  next: (name: string) => string;
  back: string;
  steps: Fact[];
  recording: string; textFile: string; lesson: string; files: string[];
  compared: string; where: [string, string, string][];
  during: Fact[];
  listen: [string | null, string, string][];
  doubts: Fact[];
  follows: string; saves: string; click: string; does: string; correct: [string | null, string, string][]; // a sign, what she clicks, what happens
  happened: string; todo: string; trouble: Fact[];
}

// The last answer from the service. Not known yet is also an answer. For this computer the guide only says that it depends:
// the settings show what was measured.
const onlineHour = () => { const speed = state?.online.speed; return speed ? upper(about(3600 / speed)) : say().noTimeYet; };
const hourPrice = () => dollars(state?.online.price ?? 0.2);

const guideFa = (): GuideText => ({
  names: { steps: "سه قدم", files: "متن‌ها کجا هستند", where: "کامپیوتر یا آنلاین", during: "وقتی می‌نویسد", listen: "گوش دادن", doubts: "جاهای نامطمئن", correct: "درست کردن متن", trouble: "اگر مشکلی پیش آمد" },
  count: (n) => `موضوع ${whole(n)} از ${whole(TOPICS.length)}`, next: (name) => `بعدی: ${name}`, back: "برگشت به فایل‌ها",
  steps: [
    ["۱. فایل‌ها را بیندازید", "فایل‌های صوتی کلاس را به داخل پنجره بکشید."],
    ["۲. جایش را انتخاب کنید", "روی همین کامپیوتر یا آنلاین."],
    ["۳. بخوانید و درست کنید", "جاهای آبی را بشنوید و غلط‌ها را همان‌جا در متن درست کنید."],
  ],
  recording: "فایل صوتی", textFile: "فایل متنی", lesson: "ریاضی، جلسهٔ ۱",
  files: [
    "نام متن همان نام فایل صوتی است. اگر آن نام گرفته شده باشد، یک شماره هم می‌گیرد.",
    "هر چه در «خواندن» درست کنید در همین فایل هم نوشته می‌شود. متن را به‌صورت Word، PDF یا زیرنویس هم می‌توانید ذخیره کنید.",
    "فایلی که بیرون از برنامه عوض کرده‌اید هیچ‌وقت بازنویسی نمی‌شود، و برداشتن از فهرست فایلی را پاک نمی‌کند. متن‌های قدیمی را با «جستجو» پیدا کنید.",
  ],
  compared: "مقایسه",
  where: [
    ["صدا", "همین‌جا می‌ماند", `${state!.online.service === "openrouter" ? "از راه OpenRouter " : ""}به ElevenLabs فرستاده می‌شود`],
    ["هزینه", "رایگان", `هر ساعت ${hourPrice()}`],
    ["اینترنت", "لازم نیست", "لازم است"],
    ["زمان هر ساعت صدا", "بستگی به کامپیوتر شما دارد", onlineHour()],
  ],
  during: [
    ["بستن برنامه", "دوباره بازش کنید و «ادامه» را بزنید تا از همان‌جا ادامه دهد."],
    ["رفتن برق", "آنچه نوشته شده می‌ماند و بقیه بعداً نوشته می‌شود."],
    ["بستن درِ لپ‌تاپ", "کار می‌ایستد و با باز کردن در ادامه پیدا می‌کند."],
    ["مکث", "هر وقت خواستید «ادامه» را بزنید."],
    ["افزودن فایل", "فایل‌های تازه به آخر فهرست می‌روند."],
  ],
  listen: [
    [null, "زمان کنار متن", "صدا از همان‌جا پخش می‌شود."],
    [null, "شکل صدا", "به همان‌جای صدا می‌روید. جاهای پهن بلندترند و جاهای باریک آرام یا ساکت."],
    [BACK, whole(SKIP), `${whole(SKIP)} ثانیه به عقب برمی‌گردد. دکمهٔ کنارش ${whole(SKIP)} ثانیه جلو می‌رود.`],
    [null, `${whole(2)}×`, `صدا دو برابر تند پخش می‌شود. \u2066${whole(1)}×\u2069 آن را به سرعت عادی برمی‌گرداند.`],
  ],
  doubts: [
    ["رنگ آبی روی متن", "برنامه اینجا مطمئن نبوده، یا صدایی بوده که نوشته نشده است."],
    ["رویش کلیک کنید", "صدا از ۲ ثانیه قبل از همان‌جا پخش می‌شود و زیرش می‌پرسد با آن چه کنید."],
    ["یادتان باشد", "اشتباه ممکن است جاهای دیگر هم باشد، نه فقط اینجا."],
  ],
  follows: "هنگام پخش، کلمه‌ای که گفته می‌شود در متن رنگی می‌شود و متن همراه صدا جلو می‌رود. در تنظیمات می‌توانید خاموشش کنید.",
  saves: "ذخیره کردن لازم نیست. هر تغییر خودش در برنامه و در فایل متنی ذخیره می‌شود.",
  click: "روی این کلیک کنید", does: "این می‌شود",
  correct: [
    [null, "هر کلمه‌ای در متن", "همان‌جا بنویسید. جاهای آبی سر جایشان می‌مانند."],
    [PENCIL, "ویرایش", "کلمه‌های آبی را عوض کنید و Enter را بزنید."],
    [BIN, "پاک کردن", "کلمه‌های آبی از متن پاک می‌شوند. برای وقتی که فقط سروصدا بوده است."],
    [TICK, "درست است", "کلمه‌ها می‌مانند و رنگ آبی برداشته می‌شود."],
    [null, "برگرداندن", "آخرین کارتان برمی‌گردد. Ctrl+Z هم همین کار را می‌کند."],
    [null, "برگرداندن متن اول", "همهٔ تغییرهای شما در این متن برداشته می‌شود. قبلش از شما می‌پرسد."],
  ],
  happened: "چه شده", todo: "چه کار کنید",
  trouble: [
    ["اینترنت قطع شده", "صبر کنید تا وصل شود، یا بقیه را روی همین کامپیوتر بنویسید."],
    ["اعتبار آنلاین کافی نیست", "روی همین کامپیوتر رایگان ادامه دهید، یا حساب را شارژ کنید. اعتبار مانده در تنظیمات است."],
    ["فرستاده شد، اما جوابی نیامد", "شاید هزینه‌اش حساب شده باشد. فرستادن دوباره با انتخاب شماست."],
    ["فایل زبان دانلود نشده", "«دانلود فایل» را بزنید. فقط یک بار لازم است."],
    ["یک فایل نوشته نشد", "ببینید در برنامهٔ دیگری پخش می‌شود یا نه، بعد «امتحان دوباره» را بزنید."],
  ],
});

const guideEn = (): GuideText => ({
  names: { steps: "Three steps", files: "Where your texts are", where: "Computer or online", during: "While it writes", listen: "Listening", doubts: "Doubtful places", correct: "Correcting the text", trouble: "If something goes wrong" },
  count: (n) => `Topic ${whole(n)} of ${whole(TOPICS.length)}`, next: (name) => `Next: ${name}`, back: "Back to recordings",
  steps: [
    ["1. Drop the files", "Drag your class recordings into the window."],
    ["2. Choose where", "On this computer, or online."],
    ["3. Read and correct", "Listen to the blue places and correct mistakes right in the text."],
  ],
  recording: "Recording", textFile: "Text file", lesson: "ریاضی، جلسهٔ ۱",
  files: [
    "The text has the same name as the recording. If that name is taken, it also gets a number.",
    "What you correct in “Read” is written to this file too. You can also save the text as Word, PDF or subtitles.",
    "A file you changed outside the app is never overwritten, and removing something from the list deletes no file. “Search” finds older texts.",
  ],
  compared: "Compared",
  where: [
    ["Sound", "Stays here", `Is sent to ElevenLabs${state!.online.service === "openrouter" ? " through OpenRouter" : ""}`],
    ["Cost", "Free", `${upper(hourPrice())} for each hour`],
    ["Internet", "Not needed", "Needed"],
    ["Time for one hour", "Depends on your computer", onlineHour()],
  ],
  during: [
    ["Closing the app", "Open it again and press “Continue”. It goes on from the same place."],
    ["A power cut", "What is written stays. The rest is written afterwards."],
    ["Closing the lid", "The work stops, and goes on when you open it."],
    ["Pausing", "Press “Continue” whenever you like."],
    ["Adding recordings", "New ones go to the end of the list."],
  ],
  listen: [
    [null, "A time beside the text", "The sound plays from there."],
    [null, "The shape of the sound", "Takes you to that place. Wide parts are louder, narrow parts are quiet or silent."],
    [BACK, whole(SKIP), `Goes ${whole(SKIP)} seconds back. The button beside it goes ${whole(SKIP)} seconds forward.`],
    [null, `${whole(2)}×`, `Plays twice as fast. ${whole(1)}× brings back the normal speed.`],
  ],
  doubts: [
    ["Blue on the text", "The app was not sure here, or there was sound that it did not write."],
    ["Click on it", "The sound plays from 2 seconds before that place. Under it you choose what to do with it."],
    ["Remember", "Mistakes can be in other places too, not only here."],
  ],
  follows: "While it plays, the word being said is marked in the text, and the page moves along. You can turn this off in the settings.",
  saves: "There is nothing to save. Every change is kept in the app and in the text file by itself.",
  click: "Click on this", does: "What happens",
  correct: [
    [null, "Any word in the text", "Type right there. The blue places stay where they are."],
    [PENCIL, "Edit", "Change the blue words and press Enter."],
    [BIN, "Delete", "The blue words are removed from the text. For when it was only noise."],
    [TICK, "It is right", "The words stay and the blue goes away."],
    [null, "Undo", "Takes back the last thing you did. Ctrl+Z does the same."],
    [null, "Bring back the first text", "Removes all your changes in this text. It asks you first."],
  ],
  happened: "What happened", todo: "What to do",
  trouble: [
    ["The internet is disconnected", "Wait until it is back, or write the rest on this computer."],
    ["Not enough online credit", "Go on for free on this computer, or top up the account. Settings shows what is left."],
    ["Sent, but no answer came", "You may have been charged. You decide whether to send it again."],
    ["Language file is missing", "Press “Download the file”. It is needed only once."],
    ["One recording was not written", "Check that it plays in another program, then press “Try again”."],
  ],
});

const facts = (list: (Fact | string)[]) => el("div", { class: "facts" }, list.map((fact) =>
  el("div", {}, typeof fact === "string" ? el("p", {}, fact) : [el("h2", {}, fact[0]), el("p", {}, fact[1])])));

// Two bundles of lines leave the same road, each to its own column of the table.
const fork = () => [[271, 24], [605, 78]].map(([x, y]) => upTo(28).map((q) => {
  const tx = (x + spread(q, 28) * 62).toFixed(1), ty = y + q * 1.75;
  return `M1000 ${ty.toFixed(1)}H${(Number(tx) + 34).toFixed(1)}Q${tx} ${ty.toFixed(1)} ${tx} ${(ty + 42).toFixed(1)}V200`;
}).join("")).join("");

const two = (left: string, right: string, rows: [Child, string][]) => el("table", { class: "two" },
  el("thead", {}, el("tr", {}, el("th", { scope: "col" }, left), el("th", { scope: "col" }, right))),
  el("tbody", {}, rows.map(([what, then]) => el("tr", {}, el("th", { scope: "row" }, what), el("td", {}, then)))));

function guideBody(g: GuideText): Child[] {
  const w = say(), scene = (paths: [string, string][]) => drawing("0 0 1000 1000", paths, "scene");
  switch (topic) {
    case "steps": return [story(), facts(g.steps)];
    case "files": {
      const lesson = (kind: string) => el("div", {}, el("bdi", { lang: "fa" }, g.lesson), el("span", { class: "soft" }, kind));
      return [
        el("div", { class: "row" }, path(state?.folder ?? ""), link(w.openFolder, openFolder), link(w.change, chooseFolder)),
        scene([["wave", waves(4, 500, 440, 34, 0, 0.4)], ["word thick", writing(4, 500, 4.5, 170, 0.55, 1).plain]]),
        el("div", { class: "pair" }, lesson(g.recording), lesson(g.textFile)), facts(g.files)];
    }
    case "where": return [
      drawing("0 0 1000 200", [["wave", fork()]], "fork"),
      el("table", {},
        el("thead", {}, el("tr", {}, el("th", { scope: "col" }, el("span", { class: "hidden" }, g.compared)), el("th", { scope: "col" }, w.here), el("th", { scope: "col" }, w.online))),
        el("tbody", {}, g.where.map(([what, here, online]) => el("tr", {}, el("th", { scope: "row" }, what), el("td", {}, here), el("td", {}, online)))))];
    case "during": return [
      scene([["wave", waves(6, 500, 440, 34, 0, 0.44) + waves(8, 500, 440, 34, 0.56, 1)], ["broken", "M550 500H450"]]), facts(g.during)];
    case "listen": return [two(g.click, g.does, g.listen.map(([sign, what, does]) => [[sign && icon(sign, 19), el("bdi", { dir: what.includes("×") ? "ltr" : undefined }, what)], does])), el("p", { class: "soft" }, g.follows)];
    case "doubts": {
      const doubt = (text: string) => el("span", { class: "doubt" }, text, "\u2060", doubtSign());
      return [el("div", { class: "sample", lang: "fa", dir: "rtl" }, el("p", {}, "فرض کنید از خونه تا مدرسه ", doubt("ده کیلومتره"), " و شما بیست دقیقه‌ای می‌رسید."),
        el("p", {}, doubt("[اینجا صدایی هست که نوشته نشده]"))), facts(g.doubts)];
    }
    case "correct": return [two(g.click, g.does, g.correct.map(([sign, what, does]) => [[sign && icon(sign, 17), what], does])), el("p", { class: "soft" }, g.saves)];
    case "trouble": return [two(g.happened, g.todo, g.trouble)];
  }
}

function guideScreen(): Child[] {
  const g = lang === "fa" ? guideFa() : guideEn(), at = TOPICS.indexOf(topic), next = TOPICS[at + 1];
  return [
    el("div", { class: "guide" },
      el("nav", { "aria-label": say().guide }, TOPICS.map((t) =>
        el("button", { type: "button", class: "side", "aria-current": t === topic ? "true" : null, "data-key": `topic-${t}`, onclick: () => showGuide(t) }, g.names[t]))),
      el("section", { class: "side", "data-scroll": `guide-${topic}` }, el("h1", {}, g.names[topic]), guideBody(g))),
    bar(el("span", { class: "soft" }, g.count(at + 1)),
      button(next ? g.next(g.names[next]) : g.back, () => (next ? showGuide(next) : go("list")), "main", { "data-key": "go" }))];
}

function showGuide(which: Topic): void {
  topic = which;
  go("guide");
}

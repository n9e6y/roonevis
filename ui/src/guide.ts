// The guide: one subject at a time, in short sentences. Every claim here must be true of the code.

type Topic = "steps" | "files" | "where" | "during" | "doubts" | "trouble";
const TOPICS: Topic[] = ["steps", "files", "where", "during", "doubts", "trouble"];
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
  doubts: Fact[];
  happened: string; todo: string; trouble: Fact[];
}

// Measured on this laptop, or the last answer from the service. Not known yet is also an answer.
const forAnHour = (engine: Engine) => { const speed = state?.[engine].speed; return speed ? upper(about(3600 / speed)) : say().noTimeYet; };
const hourPrice = () => dollars(state?.online.price ?? 0.2);

const guideFa = (): GuideText => ({
  names: { steps: "سه قدم", files: "متن‌ها کجا هستند", where: "کامپیوتر یا آنلاین", during: "وقتی می‌نویسد", doubts: "جاهای نامطمئن", trouble: "اگر مشکلی پیش آمد" },
  count: (n) => `موضوع ${whole(n)} از ${whole(TOPICS.length)}`, next: (name) => `بعدی: ${name}`, back: "برگشت به فایل‌ها",
  steps: [
    ["۱. فایل‌ها را بیندازید", "فایل‌های صوتی کلاس را به داخل پنجره بکشید."],
    ["۲. جایش را انتخاب کنید", "روی همین کامپیوتر یا آنلاین."],
    ["۳. بخوانید و درست کنید", "متن را بخوانید، جاهای نامطمئن را بشنوید و غلط‌ها را درست کنید."],
  ],
  recording: "فایل صوتی", textFile: "فایل متنی", lesson: "ریاضی، جلسهٔ ۱",
  files: [
    "نام متن همان نام فایل صوتی است. اگر آن نام گرفته شده باشد، یک شماره هم می‌گیرد.",
    "در «خواندن» روی متن کلیک کنید و همان‌جا ویرایشش کنید. تغییرها خودشان ذخیره می‌شوند. متن را به‌صورت Word یا PDF هم می‌توانید ذخیره کنید.",
    "فایلی که بیرون از برنامه عوض کرده‌اید هیچ‌وقت بازنویسی نمی‌شود، و برداشتن از فهرست فایلی را پاک نمی‌کند.",
  ],
  compared: "مقایسه",
  where: [
    ["صدا", "همین‌جا می‌ماند", "به ElevenLabs فرستاده می‌شود"],
    ["هزینه", "رایگان", `هر ساعت ${hourPrice()}`],
    ["اینترنت", "لازم نیست", "لازم است"],
    ["زمان هر ساعت صدا", forAnHour("local"), forAnHour("online")],
  ],
  during: [
    ["بستن برنامه", "دوباره بازش کنید و «ادامه» را بزنید تا از همان‌جا ادامه دهد."],
    ["رفتن برق", "آنچه نوشته شده می‌ماند و بقیه بعداً نوشته می‌شود."],
    ["بستن درِ لپ‌تاپ", "کار می‌ایستد و با باز کردن در ادامه پیدا می‌کند."],
    ["مکث", "هر وقت خواستید «ادامه» را بزنید."],
    ["افزودن فایل", "فایل‌های تازه به آخر فهرست می‌روند."],
  ],
  doubts: [
    ["رنگ روی متن", "برنامه اینجا مطمئن نبوده است. خودتان یک بار گوش کنید."],
    ["رویش کلیک کنید", "صدا از ۲ ثانیه قبل از همان‌جا پخش می‌شود. بعد می‌توانید درستش کنید، پاکش کنید یا بگویید درست است."],
    ["یادتان باشد", "اشتباه ممکن است جاهای دیگر هم باشد، نه فقط اینجا."],
  ],
  happened: "چه شده", todo: "چه کار کنید",
  trouble: [
    ["اینترنت قطع شده", "صبر کنید تا وصل شود، یا بقیه را روی همین کامپیوتر بنویسید."],
    ["به سقف هزینه رسیدید", "روی همین کامپیوتر رایگان ادامه دهید، یا سقف را در تنظیمات بالا ببرید."],
    ["فرستاده شد، اما جوابی نیامد", "شاید هزینه‌اش حساب شده باشد. فرستادن دوباره با انتخاب شماست."],
    ["فایل زبان دانلود نشده", "«دانلود فایل» را بزنید. فقط یک بار لازم است."],
    ["یک فایل نوشته نشد", "ببینید در برنامهٔ دیگری پخش می‌شود یا نه، بعد «امتحان دوباره» را بزنید."],
  ],
});

const guideEn = (): GuideText => ({
  names: { steps: "Three steps", files: "Where your texts are", where: "Computer or online", during: "While it writes", doubts: "Doubtful places", trouble: "If something goes wrong" },
  count: (n) => `Topic ${whole(n)} of ${whole(TOPICS.length)}`, next: (name) => `Next: ${name}`, back: "Back to recordings",
  steps: [
    ["1. Drop the files", "Drag your class recordings into the window."],
    ["2. Choose where", "On this computer, or online."],
    ["3. Read and correct", "Read the text, listen to the doubtful places and correct the mistakes."],
  ],
  recording: "Recording", textFile: "Text file", lesson: "ریاضی، جلسهٔ ۱",
  files: [
    "The text has the same name as the recording. If that name is taken, it also gets a number.",
    "In “Read”, click on the text and edit it right there. Changes save by themselves. You can also save the text as Word or PDF.",
    "A file you changed outside the app is never overwritten, and removing something from the list deletes no file.",
  ],
  compared: "Compared",
  where: [
    ["Sound", "Stays here", "Is sent to ElevenLabs"],
    ["Cost", "Free", `${upper(hourPrice())} for each hour`],
    ["Internet", "Not needed", "Needed"],
    ["Time for one hour", forAnHour("local"), forAnHour("online")],
  ],
  during: [
    ["Closing the app", "Open it again and press “Continue”. It goes on from the same place."],
    ["A power cut", "What is written stays. The rest is written afterwards."],
    ["Closing the lid", "The work stops, and goes on when you open it."],
    ["Pausing", "Press “Continue” whenever you like."],
    ["Adding recordings", "New ones go to the end of the list."],
  ],
  doubts: [
    ["The highlight", "The app was not sure here. Listen to it once yourself."],
    ["Click on it", "The sound plays from 2 seconds before that place. Then you can edit it, delete it or say that it is right."],
    ["Remember", "Mistakes can be in other places too, not only here."],
  ],
  happened: "What happened", todo: "What to do",
  trouble: [
    ["The internet is disconnected", "Wait until it is back, or write the rest on this computer."],
    ["Spending limit reached", "Go on for free on this computer, or raise the limit in Settings."],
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
    case "doubts": {
      const doubt = (text: string) => el("span", { class: "doubt" }, text, "\u2060", doubtSign());
      return [el("div", { class: "sample", lang: "fa", dir: "rtl" }, el("p", {}, "فرض کنید از خونه تا مدرسه ", doubt("ده کیلومتره"), " و شما بیست دقیقه‌ای می‌رسید."),
        el("p", {}, doubt("[اینجا صدایی هست که نوشته نشده]"))), facts(g.doubts)];
    }
    case "trouble": return [el("table", { class: "two" },
      el("thead", {}, el("tr", {}, el("th", { scope: "col" }, g.happened), el("th", { scope: "col" }, g.todo))),
      el("tbody", {}, g.trouble.map(([what, todo]) => el("tr", {}, el("th", { scope: "row" }, what), el("td", {}, todo)))))];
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

// Every sentence on screen, in Persian and English. English must have exactly the same entries, or it won't compile.
// Transcripts are never translated or changed: only the menus around them.

let lang: Lang = "fa";

const digits = (options: Intl.NumberFormatOptions) => ({
  fa: new Intl.NumberFormat("fa-IR", options), en: new Intl.NumberFormat("en-US", options),
});
const WHOLE = digits({ maximumFractionDigits: 0, useGrouping: false });
const MONEY = digits({ minimumFractionDigits: 2, maximumFractionDigits: 2 });
const UP_TO_TWO = digits({ maximumFractionDigits: 2, useGrouping: false });
const TWO = digits({ minimumIntegerDigits: 2, useGrouping: false });
const whole = (n: number) => WHOLE[lang].format(n);
const plural = (n: number, one: string, many: string) => `${whole(n)} ${n === 1 ? one : many}`;

// Times and amounts

function lasting(seconds: number): string {
  const minutes = Math.round(seconds / 60);
  if (minutes < 1) return say().underMinute;
  const hours = Math.floor(minutes / 60), rest = minutes % 60;
  if (lang === "fa") {
    if (!hours) return `${whole(rest)} دقیقه`;
    return `${whole(hours)} ساعت` + (rest ? ` و ${whole(rest)} دقیقه` : "");
  }
  if (!hours) return plural(rest, "minute", "minutes");
  return plural(hours, "hour", "hours") + (rest ? ` ${whole(rest)} min` : "");
}

// An estimate must not look more exact than it is.
function about(seconds: number): string {
  if (seconds < 60) return say().underMinute;
  const minutes = seconds / 60;
  const step = minutes < 20 ? 1 : minutes < 180 ? 5 : 30;
  return `${say().about} ${lasting(Math.max(1, Math.round(minutes / step)) * step * 60)}`;
}

// The same estimate, for a large number with its unit beside it. Null: under a minute, and then only words are shown.
function large(seconds: number): { n: string; unit: string } | null {
  if (seconds < 60) return null;
  const minutes = seconds / 60;
  if (minutes < 180) {
    const step = minutes < 20 ? 1 : 5, n = Math.max(1, Math.round(minutes / step)) * step;
    return { n: whole(n), unit: say().minute(n) };
  }
  const hours = Math.round(minutes / 30) / 2;
  return { n: UP_TO_TWO[lang].format(hours), unit: say().hour(hours) };
}

const minutes = (seconds: number) => { // in the list: 90 minutes stays 90 minutes, so rows are easy to compare
  const n = Math.round(seconds / 60);
  return n < 1 ? say().underMinute : `${whole(n)} ${say().minute(n)}`;
};
const upper = (text: string) => text[0].toUpperCase() + text.slice(1);

const amount = (n: number) => MONEY[lang].format(Math.floor(n * 100) / 100); // never more than there is

function dollars(amount: number): string {
  if (lang === "fa") return amount < 0.01 ? "کمتر از یک سنت" : `حدود ${MONEY.fa.format(amount)} دلار`;
  return amount < 0.01 ? "less than a cent" : `about $${MONEY.en.format(amount)}`;
}

function clock(seconds: number): string {
  const s = Math.max(0, Math.floor(seconds || 0));
  const hours = Math.floor(s / 3600);
  const tail = `${TWO[lang].format(Math.floor(s / 60) % 60)}:${TWO[lang].format(s % 60)}`;
  return hours ? `${whole(hours)}:${tail}` : tail;
}

const percent = (part: number) => (lang === "fa" ? `${whole(Math.floor(part * 100))}٪` : `${whole(Math.floor(part * 100))}%`);
const count = (n: number) => (lang === "fa" ? `${whole(n)} فایل` : plural(n, "recording", "recordings"));

const SERVICE: Record<Service, string> = { elevenlabs: "ElevenLabs", openrouter: "OpenRouter" };

// What each problem offers, the best way first. The sentences are below, in both languages.
type Way = "retry" | "local" | "settings";
const WAYS_OUT: Record<Trouble, Way[]> = {
  offline: ["retry", "local"],
  bad_key: ["local", "settings"],
  no_key: ["local", "settings"],
  no_credit: ["retry", "local"],
  busy: ["retry", "local"],
  disk: ["retry"],
  folder: ["retry", "settings"],
  no_model: [], // has its own screen, with the download
  crash: ["retry"],
};

interface Problem { title: string; what: (n: number) => string; kept: string; next: string; retry?: string; settings?: string }

const fa = {
  // Everywhere
  name: "رونویس",
  underMinute: "کمتر از یک دقیقه",
  about: "حدود",
  minute: (_: number) => "دقیقه",
  hour: (_: number) => "ساعت",
  sections: "بخش‌ها",
  recordings: "فایل‌ها",
  search: "جستجو",
  guide: "راهنما",
  settings: "تنظیمات",
  demo: "نمایشی، متن‌ها نمونه‌اند",
  failedAction: "این کار انجام نشد. دوباره امتحان کنید.",

  // Adding
  looking: "در حال نگاه کردن به فایل‌ها…",
  wasAdded: (n: number) => `${count(n)} اضافه شد.`,
  wasKnown: (n: number) => `${count(n)} از قبل در فهرست بود.`,
  moreSkipped: (n: number) => `${count(n)} دیگر هم خوانده نشد.`,
  nothingFound: "فایل صوتی پیدا نشد.",

  // Start
  startTitle: "فایل‌های صوتی کلاس را اینجا بیندازید",
  startDrop: "رها کنید تا فایل‌ها اضافه شوند",
  chooseFiles: "انتخاب فایل‌ها",
  startFormats: "ضبط گوشی، MP3، M4A، WAV و ویدیو.",
  startPrivacy: "تا «آنلاین» را انتخاب نکنید، هیچ صدایی از این کامپیوتر بیرون نمی‌رود.",

  // The list
  list: "فهرست فایل‌ها",
  read: "خواندن",
  remove: "برداشتن از فهرست",
  retry: "امتحان دوباره",
  preparing: "آماده شدن",
  awaiting: "منتظر جواب",
  soFarOf: (part: number, seconds: number) => `${whole(Math.floor((part * seconds) / 60))} از ${minutes(seconds)}`,
  queued: (seconds: number) => `در نوبت، ${minutes(seconds)}`,
  isDone: "نوشته شد",
  notWritten: "نوشته نشد",
  notSent: "فرستاده نشده",
  noReply: "بدون جواب",
  halted: "متوقف شده",
  doubts: (n: number) => `${whole(n)} جای نامطمئن`,
  addMore: "افزودن فایل",

  // Choosing where
  where: "کجا نوشته شود؟",
  here: "روی همین کامپیوتر",
  free: "رایگان",
  hereSound: "بدون اینترنت. صدا همین‌جا می‌ماند.",
  hereLater: "اول باید فایل زبان فارسی دانلود شود.",
  online: "آنلاین",
  onlineSound: (by: Service) => `صدا ${by === "openrouter" ? "از راه OpenRouter " : ""}به سرویس ElevenLabs فرستاده می‌شود.`,
  onlineNoKey: "برای این کار، یک بار باید کلید آنلاین را در تنظیمات وارد کرد.",
  noTimeYet: "زمان هنوز معلوم نیست",
  measuring: "در حال اندازه‌گیری سرعت…",
  begin: "شروع نوشتن",
  sendAndBegin: (n: number) => `فرستادن ${count(n)} و شروع`,

  // Working
  left: "مانده",
  nth: (n: number, all: number) => `در حال نوشتن فایل ${whole(n)} از ${whole(all)}`,
  starting: "در حال شروع",
  saving: "در حال ذخیره و توقف",
  paused: "مکث شده. از همین‌جا ادامه پیدا می‌کند.",
  hereFree: "روی همین کامپیوتر، رایگان",
  othersOnline: (n: number) => `${count(n)} بعدی آنلاین نوشته می‌شود.`,
  othersHere: (n: number) => `${count(n)} بعدی روی همین کامپیوتر نوشته می‌شود.`,
  latest: "تازه‌ترین جمله‌ها",
  listening: "در حال گوش دادن…",
  serviceListens: "فرستاده شد. سرویس آنلاین دارد گوش می‌دهد و جواب هر فایل معمولاً چند دقیقه طول می‌کشد.",
  safe: "اگر برنامه را ببندید یا برق برود، چیزی از دست نمی‌رود.",
  battery: "لپ‌تاپ روی باتری است. شارژر را وصل کنید تا کار نیمه‌تمام نماند.",
  pause: "مکث",
  goOn: "ادامه",
  sendAndGoOn: (n: number) => `فرستادن ${count(n)} و ادامه`,
  restOnline: "نوشتن بقیه به‌صورت آنلاین",
  restHere: "نوشتن بقیه روی همین کامپیوتر",
  askTitle: (n: number) => `${count(n)} در نوبت آنلاین نوشته شود؟`,
  askText: (n: number, by: Service) => `صدای این ${count(n)} ${by === "openrouter" ? "از راه OpenRouter " : ""}به سرویس ElevenLabs فرستاده می‌شود.`,
  askStays: "فایلی که الان نوشته می‌شود روی همین کامپیوتر می‌ماند.",
  askYes: (n: number) => `فرستادن ${count(n)}`,
  askNo: "نه، فرستاده نشود",

  // Problems
  writeRestHere: "نوشتن بقیه روی همین کامپیوتر، رایگان",
  keptParts: "متن‌های نوشته‌شده و بخش‌هایی که جوابشان آمده سر جایشان هستند. برای بخش‌هایی که فرستاده نشده پولی کم نشده است.",
  toSettings: "رفتن به تنظیمات",
  keepText: "همان متن قبلی بماند",
  keepNext: "متن قبلی و اصلاح‌هایتان سر جایشان هستند. می‌توانید به همان‌ها برگردید.",
  lateEdit: "آخرین تغییرتان ذخیره نشد، چون متن دیگری جای این متن آمده بود. به متن قبلی برگردید و دوباره واردش کنید.",
  versions: "این متن کجا نوشته شده",
  otherTitle: (place: Engine): string => (place === "online" ? "این فایل آنلاین هم نوشته شود؟" : "این فایل روی همین کامپیوتر هم نوشته شود؟"),
  otherText: (place: Engine, by: Service) => `${place === "online" ? `صدای این فایل ${by === "openrouter" ? "از راه OpenRouter " : ""}به سرویس ElevenLabs فرستاده می‌شود. ` : ""}متن الان و اصلاح‌هایتان می‌مانند. وقتی متن تازه آماده شد، می‌توانید هر وقت خواستید بین این دو جابه‌جا شوید.`,
  otherYes: (place: Engine): string => (place === "online" ? "فرستادن این فایل" : "نوشتن روی همین کامپیوتر"),
  otherNo: "نه، همین متن بماند",
  nowText: (place: Engine): string => (place === "online" ? "حالا متن آنلاین را می‌بینید. فایل متنی هم همین شد." : "حالا متن همین کامپیوتر را می‌بینید. فایل متنی هم همین شد."),
  noAnswer: {
    title: (n: number) => `فایل ${whole(n)} فرستاده شد، اما جوابی نیامد`,
    what: (price: string) => `شاید هزینه‌اش، ${price}، حساب شده باشد. اگر دوباره بفرستید، شاید این بخش دو بار حساب شود.`,
    kept: "فایل صوتی و متن‌های نوشته‌شده سر جایشان هستند.",
    next: "انتخاب با شماست: همین‌جا رایگان، یا فرستادن دوباره.",
    nextKeep: "انتخاب با شماست: ماندن همان متن قبلی، یا فرستادن دوباره.",
    here: "نوشتن روی همین کامپیوتر، رایگان",
    again: (price: string) => `فرستادن دوباره، ${price}`,
  },
  language: {
    title: "فایل زبان فارسی هنوز دانلود نشده است",
    loading: "فایل زبان فارسی در حال دانلود است",
    failed: "دانلود فایل زبان فارسی نیمه‌کاره ماند",
    what: "این کامپیوتر برای نوشتن فارسی به آن نیاز دارد. فقط یک بار دانلود می‌شود و بعد بدون اینترنت کار می‌کند.",
    kept: (n: number) => `${count(n)} شما در فهرست می‌ماند.`,
    next: "اینترنت فقط برای همین دانلود لازم است.",
    nextLoading: "تا پایان دانلود، اینترنت را وصل نگه دارید.",
    nextFailed: "اینترنت را بررسی کنید و دوباره امتحان کنید.",
    part: (part: number) => `${percent(part)} دانلود شده`,
    download: "دانلود فایل",
    stop: "توقف دانلود",
    online: "به‌جایش آنلاین نوشته شود",
  },

  // The end
  allWritten: "همه نوشته شد",
  someWritten: (n: number, bad: number) => (n ? `${count(n)} نوشته شد، ${count(bad)} نشد` : `${count(bad)} نوشته نشد`),
  savedIn: "متن‌ها اینجا هستند:",
  notWrittenWhy: "دلیلش کنار نام فایل است. خود فایل صوتی دست نخورده است.",
  doubtPlaces: (_: number) => "جای نامطمئن",
  doubtNote: "با «خواندن» متن را باز کنید و دوباره گوش کنید.",
  noDoubts: "برنامه جای نامطمئنی پیدا نکرد. باز هم ممکن است اشتباهی مانده باشد.",
  openFolder: "باز کردن پوشه",
  noFolderYet: "پوشه هنوز ساخته نشده. با اولین متن ساخته می‌شود.",
  clearList: "خالی کردن فهرست",
  clearNote: "متن‌ها می‌مانند.",

  // Reading
  text: "متن فایل",
  openText: "باز کردن فایل متنی",
  showInFolder: "نمایش در پوشه",
  textGone: "فایل متن سر جایش نیست. شاید جابه‌جا یا پاک شده باشد.",
  play: "پخش",
  stopPlaying: "مکث",
  playFrom: (time: string) => `پخش از ${time}`,
  position: "جای پخش",
  skip: (by: number) => `${whole(Math.abs(by))} ثانیه ${by < 0 ? "عقب" : "جلو"}`,
  playSpeed: (times: number) => (times === 1 ? "سرعت عادی" : `سرعت ${whole(times)} برابر`),
  nextDoubt: "جای نامطمئن بعدی",
  clickToHear: "برای شنیدن کلیک کنید",
  preparingSound: "در حال آماده کردن صدا…",
  cantPlay: "صدای این فایل پخش نمی‌شود.",
  soundMoved: "فایل صوتی جابه‌جا شده است، پس پخش نمی‌شود. متن سر جایش است.",

  // Correcting, and other kinds of file
  edit: "ویرایش متن",
  editDone: "پایان ویرایش",
  editPart: (time: string) => `متن از ${time}`,
  clickToEdit: "برای ویرایش کلیک کنید",
  thisDoubt: "با این جای نامطمئن چه کنیم؟",
  fix: "ویرایش",
  bin: "پاک کردن",
  right: "درست است",
  write: "نوشتن",
  noise: "فقط سروصداست",
  binned: "پاک شد.",
  settled: "علامت برداشته شد.",
  undo: "برگرداندن",
  undoAll: "برگرداندن متن اول",
  undoTitle: "متن اول برگردد؟",
  undoText: "همهٔ تغییرهایی که خودتان در این متن داده‌اید پاک می‌شود. فایل صوتی دست نمی‌خورد.",
  undoYes: "برگرداندن متن اول",
  undoNo: "نه، تغییرها بماند",
  editKept: "تغییرتان در برنامه ذخیره شد، اما در فایل متنی نه. اگر آن فایل در برنامهٔ دیگری باز است، آن را ببندید. با تغییر بعدی، یا وقتی دوباره این متن را باز کنید، در فایل هم نوشته می‌شود.",
  editNotKept: "تغییرتان هنوز ذخیره نشده است. برنامه دوباره امتحان می‌کند. فعلاً آن را نبندید.",
  otherFile: (name: string) => `فایل متنی را بیرون از برنامه عوض کرده بودید. آن فایل ماند و متن تازه در \u2068${name}\u2069 است.`,
  asWord: "ذخیره به‌صورت Word",
  asPdf: "ذخیره به‌صورت PDF",
  asSubtitles: "ذخیره به‌صورت زیرنویس",
  making: "در حال ساختن فایل…",
  made: (name: string) => `\u2068${name}\u2069 کنار فایل متنی ساخته شد.`,
  noBrowser: "برای ساختن PDF، مرورگر Edge یا Chrome لازم است. به‌جایش می‌توانید فایل Word بسازید.",
  notMade: "فایل ساخته نشد. اگر همین فایل در برنامهٔ دیگری باز است، آن را ببندید و دوباره امتحان کنید.",

  // Searching all texts
  searchFor: "دنبال چه کلمه‌ای هستید؟",
  searchNote: "در همهٔ متن‌های شما می‌گردد، حتی آن‌هایی که دیگر در فهرست نیستند. همه‌چیز روی همین کامپیوتر می‌ماند.",
  searching: "در حال گشتن…",
  searchShort: "دست‌کم دو حرف بنویسید.",
  searchNothing: (query: string) => `«\u2068${query}\u2069» در متن‌ها پیدا نشد. شاید برنامه آن را جور دیگری نوشته باشد. کلمهٔ دیگری از همان جمله را امتحان کنید.`,
  searchFound: (places: number, texts: number) => `${whole(places)} جا در ${whole(texts)} متن`,
  searchBusy: (n: number) => `${count(n)} در این جستجو نیست، چون متن دومش هنوز تمام نشده است.`,
  searchAside: (n: number) => `${count(n)} دو متن دارد. فقط در متنی که از آن استفاده می‌کنید گشته شد.`,
  searchGone: "این متن الان باز نمی‌شود، چون متن دومش هنوز تمام نشده است.",
  searchAll: (n: number) => `دیدن هر ${whole(n)} جا`,
  inName: "در نام فایل",
  places: (n: number) => `${whole(n)} جا`,

  // Settings
  folderTitle: "پوشهٔ متن‌ها",
  change: "عوض کردن",
  follow: "متن همراه صدا جلو برود",
  folderClosed: "در آن پوشه نمی‌شود چیزی ذخیره کرد. پوشهٔ دیگری انتخاب کنید.",
  speed: "نوشتن روی همین کامپیوتر",
  recommended: "پیشنهادی",
  megabytes: (n: number) => `${whole(n)} مگابایت`,
  modelTitle: "نوشتن این فایل‌ها از اول شروع شود؟",
  modelText: (n: number) => `${count(n)} نیمه‌کاره است. اگر این را عوض کنید، نوشتنش از اول شروع می‌شود. متن‌های تمام‌شده همان‌طور می‌مانند.`,
  modelYes: "عوض کردن",
  modelNo: "نه، همین بماند",
  notNow: "وسط کار نمی‌شود این را عوض کرد. اول «مکث» را بزنید.",
  perHour: "برای هر ساعت صدا",
  noSpeed: "سرعت اندازه‌گیری نشد.",
  measureAgain: "اندازه‌گیری دوباره",
  onlineTitle: "نوشتن آنلاین",
  placeNote: "دایرهٔ آبی فقط یعنی اول کدام انتخاب باشد. خودش هیچ صدایی را جایی نمی‌فرستد.",
  toList: "برگشت به فایل‌ها",
  credit: "اعتبار مانده",
  creditUnit: "دلار",
  creditHours: (hours: number) => (hours < 1 ? "برای کمتر از یک ساعت صدا کافی است." : `برای حدود ${whole(hours)} ساعت صدا کافی است.`),
  creditUsed: (amount: number) => (amount ? `با این کلید ${dollars(amount)} خرج شده است.` : "با این کلید هنوز چیزی خرج نشده است."),
  creditAsking: "در حال پرسیدن از سرویس…",
  creditNoKey: "وقتی کلید آنلاین را وارد کنید، اعتبار مانده اینجا دیده می‌شود.",
  creditNotTold: (by: Service) => `اعتبار ${SERVICE[by]} را در حساب خودش ببینید. برنامه آن را نمی‌داند.`,
  creditNoAnswer: "سرویس الان جواب نداد.",
  creditAgain: "پرسیدن دوباره",
  keySaved: (by: Service) => `کلید ${SERVICE[by]} شما روی همین کامپیوتر ذخیره شده`,
  keyLabel: "کلید ElevenLabs یا OpenRouter خود را وارد کنید",
  forgetKey: "پاک کردن کلید",
  saveKey: "ذخیرهٔ کلید",
  keyNotSaved: "کلید ذخیره نشد.",
  spent: (amount: number) => (amount ? `این ماه ${dollars(amount)} خرج شده است` : "این ماه چیزی خرج نشده است"),
  version: (v: string) => `نسخهٔ ${v.replace(/\d/g, (d) => whole(Number(d)))}`,

  // About, and new versions
  aboutTitle: "دربارهٔ برنامه",
  madeBy: "ساختهٔ",
  project: "صفحهٔ برنامه در GitHub",
  thanks: "با مدل‌های Shenava و TinyASR. نرم‌افزار آزاد با مجوز GPL 3.",
  newest: "تازه‌ترین نسخه را دارید.",
  news: "نسخهٔ تازه",
  newVersion: (v: string) => `${fa.version(v)} آمده است.`,
  update: "به‌روزرسانی",
  updating: (part: number) => `${percent(part)} دانلود شد. بعد برنامه بسته می‌شود و خودش دوباره باز می‌شود.`,
  updateFailed: "دانلود نسخهٔ تازه کامل نشد. اینترنت را بررسی کنید و دوباره امتحان کنید.",
  updateNotNow: "وسط کار نمی‌شود به‌روزرسانی کرد. صبر کنید تا نوشتن تمام شود، یا «مکث» را بزنید.",
  updateTitle: (v: string) => `${fa.version(v)} نصب شود؟`,
  updateText: "برنامه چند دقیقه بسته می‌شود و خودش دوباره باز می‌شود. فایل‌ها، متن‌ها و تنظیمات شما سر جایشان می‌مانند.",
  updateYes: "نصب نسخهٔ تازه",
  updateNo: "نه، بعداً",

  failed: {
    missing: "فایل صوتی سر جایش نیست.",
    no_sound: "این فایل صدا ندارد.",
    broken: "فایل خراب است و باز نمی‌شود.",
    rejected: "سرویس آنلاین این فایل را نپذیرفت.",
    internal: "برنامه از پس این فایل برنیامد.",
  } as Record<Failure, string>,

  doubt: {
    seam: "خوب شنیده نشد",
    unsure: "خوب شنیده نشد",
    repeat: "چند بار پشت سر هم نوشته شده",
    unwritten: "اینجا صدایی هست که نوشته نشده",
    damaged: "فایل صدا در اینجا آسیب دیده است",
  } as Record<Reason, string>,

  // What happened, what is safe, what she can do. "No money" only where nothing was sent.
  trouble: {
    offline: { title: "اینترنت قطع شده است", what: (n) => `${count(n)} مانده و نوشتن آنلاین منتظر اینترنت است.`, kept: "متن‌های نوشته‌شده و همهٔ فایل‌های صوتی روی همین کامپیوتر هستند. برای فایل‌های مانده پولی کم نشده است.", next: "اینترنت که وصل شود، کار خودش ادامه پیدا می‌کند. بدون اینترنت هم می‌شود ادامه داد.", retry: "امتحان دوباره" },
    bad_key: { title: "سرویس آنلاین اجازه نداد", what: () => "کلید آنلاین درست نیست یا دیگر کار نمی‌کند.", kept: "متن‌های نوشته‌شده سر جایشان هستند. برای فایل‌های مانده پولی کم نشده است.", next: "روی همین کامپیوتر رایگان ادامه دهید، یا کلید را در تنظیمات عوض کنید." },
    no_key: { title: "کلید آنلاین وارد نشده است", what: () => "نوشتن آنلاین به یک کلید نیاز دارد.", kept: "چیزی فرستاده نشده است. فایل‌ها و متن‌های شما سر جایشان هستند.", next: "روی همین کامپیوتر رایگان ادامه دهید، یا کلید را در تنظیمات وارد کنید." },
    no_credit: { title: "اعتبار سرویس آنلاین کافی نیست", what: (n) => `${count(n)} مانده و نوشته نشده است.`, kept: "متن‌های نوشته‌شده سر جایشان هستند. برای فایل‌های مانده پولی کم نشده است.", next: "حساب را شارژ کنید و دوباره امتحان کنید، یا رایگان روی همین کامپیوتر ادامه دهید.", retry: "شارژ شد، امتحان دوباره" },
    busy: { title: "سرویس آنلاین شلوغ است", what: (n) => `${count(n)} مانده و نوشته نشده است.`, kept: "متن‌های نوشته‌شده سر جایشان هستند. برای فایل‌های مانده پولی کم نشده است.", next: "چند دقیقه دیگر دوباره امتحان کنید، یا رایگان روی همین کامپیوتر ادامه دهید.", retry: "امتحان دوباره" },
    disk: { title: "جای خالی کامپیوتر کم است", what: (n) => `برای نوشتن ${count(n)} مانده، کمی جای خالی لازم است.`, kept: "متن‌های نوشته‌شده و فایل‌های صوتی سر جایشان هستند.", next: "چند فایل بزرگ و بی‌استفاده را پاک کنید و دوباره امتحان کنید.", retry: "جا باز شد، ادامه" },
    folder: { title: "پوشهٔ متن‌ها پیدا نشد", what: () => "شاید روی فلش یا هارد دیگری است که الان وصل نیست.", kept: "چیزی از نوشته‌ها از دست نرفته است.", next: "آن را وصل کنید و دوباره امتحان کنید، یا در تنظیمات پوشهٔ دیگری انتخاب کنید.", retry: "امتحان دوباره" },
    crash: { title: "برنامه چند بار متوقف شد", what: (n) => `${count(n)} هنوز نوشته نشده است.`, kept: "متن‌های نوشته‌شده و فایل‌های صوتی سر جایشان هستند.", next: "کامپیوتر را یک بار خاموش و روشن کنید و دوباره امتحان کنید.", retry: "امتحان دوباره" },
  } as Partial<Record<Trouble, Problem>> & { crash: Problem },
};

const en: typeof fa = {
  name: "Roonevis",
  underMinute: "under a minute",
  about: "about",
  minute: (n) => (n === 1 ? "minute" : "minutes"),
  hour: (n) => (n === 1 ? "hour" : "hours"),
  sections: "Sections",
  recordings: "Recordings",
  search: "Search",
  guide: "Guide",
  settings: "Settings",
  demo: "Demo, the texts are samples",
  failedAction: "That didn't work. Please try again.",

  looking: "Looking at the files…",
  wasAdded: (n) => `${count(n)} added.`,
  wasKnown: (n) => `${count(n)} already in the list.`,
  moreSkipped: (n) => `${count(n)} more could not be read.`,
  nothingFound: "No recordings found.",

  startTitle: "Drop your class recordings here",
  startDrop: "Let go to add the recordings",
  chooseFiles: "Choose files",
  startFormats: "Phone recordings, MP3, M4A, WAV and video.",
  startPrivacy: "No sound leaves this computer unless you choose “Online”.",

  list: "List of recordings",
  read: "Read",
  remove: "Remove from the list",
  retry: "Try again",
  preparing: "Getting ready",
  awaiting: "Waiting for the answer",
  soFarOf: (part, seconds) => `${whole(Math.floor((part * seconds) / 60))} of ${minutes(seconds)}`,
  queued: (seconds) => `Waiting, ${minutes(seconds)}`,
  isDone: "Written",
  notWritten: "Not written",
  notSent: "Not sent",
  noReply: "No answer",
  halted: "Stopped",
  doubts: (n) => plural(n, "doubtful place", "doubtful places"),
  addMore: "Add recordings",

  where: "Where should it be written?",
  here: "On this computer",
  free: "Free",
  hereSound: "No internet. The sound stays here.",
  hereLater: "The Persian language file must be downloaded first.",
  online: "Online",
  onlineSound: (by) => `The sound is sent to the ElevenLabs service${by === "openrouter" ? " through OpenRouter" : ""}.`,
  onlineNoKey: "This needs the online key, entered once in Settings.",
  noTimeYet: "Time not known yet",
  measuring: "Measuring the speed…",
  begin: "Start writing",
  sendAndBegin: (n) => `Send ${count(n)} and start`,

  left: "left",
  nth: (n, all) => `Writing recording ${whole(n)} of ${whole(all)}`,
  starting: "Starting",
  saving: "Saving and stopping",
  paused: "Paused. It will go on from this point.",
  hereFree: "On this computer, free",
  othersOnline: (n) => `The next ${count(n)} will be written online.`,
  othersHere: (n) => `The next ${count(n)} will be written on this computer.`,
  latest: "Latest sentences",
  listening: "Listening…",
  serviceListens: "Sent. The online service is listening. Each answer usually takes a few minutes.",
  safe: "If you close the app or the power goes out, nothing is lost.",
  battery: "The laptop is on battery. Plug in the charger so the work does not stop.",
  pause: "Pause",
  goOn: "Continue",
  sendAndGoOn: (n) => `Send ${count(n)} and continue`,
  restOnline: "Write the rest online",
  restHere: "Write the rest on this computer",
  askTitle: (n) => `Write the ${plural(n, "waiting recording", "waiting recordings")} online?`,
  askText: (n, by) => `The sound of ${n === 1 ? "this recording" : `these ${count(n)}`} is sent to the ElevenLabs service${by === "openrouter" ? " through OpenRouter" : ""}.`,
  askStays: "The one being written now stays on this computer.",
  askYes: (n) => `Send ${count(n)}`,
  askNo: "No, don't send",

  writeRestHere: "Write the rest here, free",
  keptParts: "The finished texts are safe, and so are the parts that were answered. You have not been charged for the parts that were not sent.",
  toSettings: "Go to Settings",
  keepText: "Keep the text I have",
  keepNext: "The text you have and your corrections are still there. You can go back to them.",
  lateEdit: "Your last change was not saved, because the other text had taken this one's place. Switch back and make it again.",
  versions: "Where this text was written",
  otherTitle: (place) => (place === "online" ? "Write this recording online too?" : "Write this recording on this computer too?"),
  otherText: (place, by) => `${place === "online" ? `Its sound is sent to the ElevenLabs service${by === "openrouter" ? " through OpenRouter" : ""}. ` : ""}The text you have and your corrections stay. When the new text is ready, you can switch between the two at any time.`,
  otherYes: (place) => (place === "online" ? "Send this recording" : "Write it on this computer"),
  otherNo: "No, keep this text",
  nowText: (place) => (place === "online" ? "This is the online text now, also in the text file." : "This is the text from this computer now, also in the text file."),
  noAnswer: {
    title: (n) => `Recording ${whole(n)} was sent, but no answer came`,
    what: (price) => `You may already have been charged for it, ${price}. If you send it again, you may pay for that part twice.`,
    kept: "The recording and the finished texts are safe.",
    next: "You decide: write it here for free, or send it once more.",
    nextKeep: "You decide: keep the text you have, or send it once more.",
    here: "Write it on this computer, free",
    again: (price) => `Send again, ${price}`,
  },
  language: {
    title: "The Persian language file is not here yet",
    loading: "Downloading the Persian language file",
    failed: "The download stopped halfway",
    what: "This computer needs the Persian language file to write. It is downloaded only once, and then works without internet.",
    kept: (n) => `Your ${n === 1 ? "recording stays" : `${count(n)} stay`} in the list.`,
    next: "You need the internet only for this download.",
    nextLoading: "Keep the internet on until this finishes.",
    nextFailed: "Check the internet and try again.",
    part: (part) => `${percent(part)} downloaded`,
    download: "Download the file",
    stop: "Stop the download",
    online: "Write online instead",
  },

  allWritten: "Everything is written",
  someWritten: (n, bad) => (n ? `${whole(n)} written, ${whole(bad)} not written` : `${whole(bad)} not written`),
  savedIn: "Your texts are here:",
  notWrittenWhy: "The reason is next to the name. The recording itself is untouched.",
  doubtPlaces: (n) => (n === 1 ? "doubtful place" : "doubtful places"),
  doubtNote: "Open a text with “Read” to listen to them again.",
  noDoubts: "The app found no doubtful places. There can still be mistakes.",
  openFolder: "Open the folder",
  noFolderYet: "The folder doesn't exist yet. It is made with the first text.",
  clearList: "Clear the list",
  clearNote: "The texts stay.",

  text: "Text of the recording",
  openText: "Open the text file",
  showInFolder: "Show in folder",
  textGone: "The text file is not there. It may have been moved or deleted.",
  play: "Play",
  stopPlaying: "Pause",
  playFrom: (time) => `Play from ${time}`,
  position: "Position",
  skip: (by) => `${whole(Math.abs(by))} seconds ${by < 0 ? "back" : "forward"}`,
  playSpeed: (times) => (times === 1 ? "Normal speed" : `${whole(times)} times as fast`),
  nextDoubt: "Next doubtful place",
  clickToHear: "click to listen",
  preparingSound: "Preparing the sound…",
  cantPlay: "This recording can't be played.",
  soundMoved: "The recording has been moved, so it can't be played. The text is still here.",

  edit: "Edit the text",
  editDone: "Finish editing",
  editPart: (time) => `Text from ${time}`,
  clickToEdit: "Click to edit",
  thisDoubt: "What to do with this doubtful place",
  fix: "Edit",
  bin: "Delete",
  right: "It is right",
  write: "Write it",
  noise: "Only noise",
  binned: "Deleted.",
  settled: "No longer marked.",
  undo: "Undo",
  undoAll: "Bring back the first text",
  undoTitle: "Bring back the first text?",
  undoText: "All the changes you made in this text are deleted. The recording is not touched.",
  undoYes: "Bring back the first text",
  undoNo: "No, keep my changes",
  editKept: "Your change is saved in the app, but not in the text file. If that file is open in another program, close it. The file gets it with your next change, or when you open this text again.",
  editNotKept: "Your change is not saved yet. The app keeps trying, so please leave it open.",
  otherFile: (name) => `You had changed the text file outside the app. That file stays, and the new text is in \u2068${name}\u2069.`,
  asWord: "Save as Word",
  asPdf: "Save as PDF",
  asSubtitles: "Save as subtitles",
  making: "Making the file…",
  made: (name) => `\u2068${name}\u2069 is now next to the text file.`,
  noBrowser: "Making a PDF needs Edge or Chrome on this computer. You can make a Word file instead.",
  notMade: "The file was not made. If it is open in another program, close it and try again.",

  searchFor: "Which word are you looking for?",
  searchNote: "Looks through all your texts, also those that are no longer in the list. Everything stays on this computer.",
  searching: "Searching…",
  searchShort: "Write at least two letters.",
  searchNothing: (query) => `“\u2068${query}\u2069” is not in your texts. The app may have written it differently. Try another word from the same sentence.`,
  searchFound: (places, texts) => `${plural(places, "place", "places")} in ${plural(texts, "text", "texts")}`,
  searchBusy: (n) => `${count(n)} not searched, because a second text is not finished yet.`,
  searchAside: (n) => `${count(n)} with two texts. Only the one you are using was searched.`,
  searchGone: "This text can't be opened now, because a second text is not finished yet.",
  searchAll: (n) => `Show all ${whole(n)} places`,
  inName: "In the name",
  places: (n) => plural(n, "place", "places"),

  folderTitle: "Folder for your texts",
  change: "Change",
  follow: "Text follows the sound",
  folderClosed: "Nothing can be saved in that folder. Please choose another one.",
  speed: "Writing on this computer",
  recommended: "Recommended",
  megabytes: (n) => `${whole(n)} MB`,
  modelTitle: "Start these recordings from the beginning?",
  modelText: (n) => `${count(n)} half written. If you change this, the writing starts from the beginning. Finished texts stay as they are.`,
  modelYes: "Change it",
  modelNo: "No, leave it",
  notNow: "This can't be changed in the middle of work. Press “Pause” first.",
  perHour: "per hour of sound",
  noSpeed: "The speed could not be measured.",
  measureAgain: "Measure again",
  onlineTitle: "Writing online",
  placeNote: "The blue circle is only what is selected first. It sends nothing by itself.",
  toList: "Back to the recordings",
  credit: "Credit left",
  creditUnit: "dollars",
  creditHours: (hours) => (hours < 1 ? "Enough for less than an hour of sound." : `Enough for about ${plural(hours, "hour", "hours")} of sound.`),
  creditUsed: (amount) => (amount ? `${upper(dollars(amount))} spent with this key.` : "Nothing spent with this key yet."),
  creditAsking: "Asking the service…",
  creditNoKey: "Enter the online key, and the credit left on it is shown here.",
  creditNotTold: (by) => `Look up your ${SERVICE[by]} credit in your account there. The app doesn't know it.`,
  creditNoAnswer: "The service did not answer just now.",
  creditAgain: "Ask again",
  keySaved: (by) => `Your ${SERVICE[by]} key is saved on this computer`,
  keyLabel: "Enter your ElevenLabs or OpenRouter key",
  forgetKey: "Delete the key",
  saveKey: "Save the key",
  keyNotSaved: "The key was not saved.",
  spent: (amount) => (amount ? `${upper(dollars(amount))} spent this month` : "Nothing spent this month"),
  version: (v) => `Version ${v}`,

  aboutTitle: "About",
  madeBy: "Made by",
  project: "This app on GitHub",
  thanks: "With the models Shenava and TinyASR. Free software under the GPL 3.",
  newest: "You have the newest version.",
  news: "New version",
  newVersion: (v) => `${en.version(v)} is out.`,
  update: "Update",
  updating: (part) => `${percent(part)} downloaded. Then the app closes and opens again by itself.`,
  updateFailed: "The new version did not arrive completely. Check the internet and try again.",
  updateNotNow: "The app can't be updated in the middle of work. Wait until the writing is done, or press “Pause”.",
  updateTitle: (v) => `Install ${en.version(v).toLowerCase()}?`,
  updateText: "The app closes for a few minutes and opens again by itself. Your recordings, texts and settings stay.",
  updateYes: "Install it",
  updateNo: "No, later",

  failed: {
    missing: "The recording is not there any more.",
    no_sound: "There is no sound in this file.",
    broken: "The file is damaged and does not open.",
    rejected: "The online service refused this file.",
    internal: "The app could not handle this file.",
  },
  doubt: {
    seam: "Not heard well",
    unsure: "Not heard well",
    repeat: "Written several times in a row",
    unwritten: "There is sound here that was not written",
    damaged: "The recording is damaged here",
  },
  trouble: {
    offline: { title: "The internet is disconnected", what: (n) => `${count(n)} left. Writing online is waiting for the internet.`, kept: "The finished texts and all your recordings are on this computer. You have not been charged for what is left.", next: "When the internet is back, the work goes on by itself. You can also go on without it.", retry: "Try again" },
    bad_key: { title: "The online service said no", what: () => "The online key is wrong or no longer works.", kept: "The finished texts are safe. You have not been charged for what is left.", next: "Go on here for free, or change the key in Settings." },
    no_key: { title: "There is no online key", what: () => "Writing online needs a key.", kept: "Nothing was sent. Your recordings and texts are safe.", next: "Go on here for free, or enter the key in Settings." },
    no_credit: { title: "Not enough online credit", what: (n) => `${count(n)} left, not written yet.`, kept: "The finished texts are safe. You have not been charged for what is left.", next: "Top up the account and try again, or go on here for free.", retry: "Topped up, try again" },
    busy: { title: "The online service is busy", what: (n) => `${count(n)} left, not written yet.`, kept: "The finished texts are safe. You have not been charged for what is left.", next: "Try again in a few minutes, or go on here for free.", retry: "Try again" },
    disk: { title: "Not enough free space", what: (n) => `Writing the ${count(n)} left needs some free space on this computer.`, kept: "The finished texts and your recordings are safe.", next: "Delete a few large files you don't need, then try again.", retry: "I made space, continue" },
    folder: { title: "The text folder is missing", what: () => "It may be on a USB stick or a drive that is not plugged in.", kept: "Nothing that was written is lost.", next: "Plug it in and try again, or choose another folder in Settings.", retry: "Try again" },
    crash: { title: "The app stopped several times", what: (n) => `${count(n)} not written yet.`, kept: "The finished texts and your recordings are safe.", next: "Restart the computer once and try again.", retry: "Try again" },
  },
};

const say = () => (lang === "fa" ? fa : en);

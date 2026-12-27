// Persian numbers, times and messages. All sentences she can read about problems live here.
"use strict";

const whole = new Intl.NumberFormat("fa-IR", { maximumFractionDigits: 0, useGrouping: false });
const money = new Intl.NumberFormat("fa-IR", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const two = new Intl.NumberFormat("fa-IR", { minimumIntegerDigits: 2, useGrouping: false });

function lasting(seconds) {
  const minutes = Math.round(seconds / 60);
  if (minutes < 1) return "کمتر از یک دقیقه";
  const hours = Math.floor(minutes / 60), rest = minutes % 60;
  if (!hours) return `${whole.format(rest)} دقیقه`;
  return `${whole.format(hours)} ساعت` + (rest ? ` و ${whole.format(rest)} دقیقه` : "");
}

// An estimate must not look more exact than it is.
function about(seconds) {
  if (seconds < 60) return "کمتر از یک دقیقه";
  const minutes = seconds / 60;
  const step = minutes < 20 ? 1 : minutes < 180 ? 5 : 30;
  return "حدود " + lasting(Math.max(1, Math.round(minutes / step)) * step * 60);
}

function dollars(amount) {
  return amount < 0.01 ? "کمتر از یک سنت" : `حدود ${money.format(amount)} دلار`;
}

function clock(seconds) {
  const s = Math.max(0, Math.floor(seconds || 0));
  const hours = Math.floor(s / 3600);
  const tail = `${two.format(Math.floor(s / 60) % 60)}:${two.format(s % 60)}`;
  return hours ? `${whole.format(hours)}:${tail}` : tail;
}

const count = (n) => `${whole.format(n)} فایل`;

// Why a recording could not be used.
const FAILED = {
  missing: "فایل پیدا نشد",
  no_sound: "این فایل صدا ندارد",
  broken: "فایل خراب است",
  rejected: "سرویس آنلاین نپذیرفت",
  internal: "نوشته نشد",
};

// Why a passage is yellow.
const YELLOW = {
  seam: "خوب شنیده نشد",
  unsure: "خوب شنیده نشد",
  repeat: "چند بار پشت سر هم نوشته شده",
  unwritten: "اینجا صدایی هست که نوشته نشده",
  damaged: "فایل صدا در اینجا آسیب دیده است",
};

// What happened, what is safe, what she can do. `retry` is the name of the first button.
const PROBLEM = {
  offline: {
    title: "اینترنت قطع شده است",
    text: (n) => `وقتی اینترنت وصل شود، ${count(n)} باقی‌مانده خودبه‌خود ادامه پیدا می‌کنند. برای این فایل‌ها هنوز پولی کم نشده است.`,
    retry: "امتحان دوباره", local: true,
  },
  bad_key: {
    title: "سرویس آنلاین اجازه نداد",
    text: () => "کلید سرویس درست نیست یا دیگر کار نمی‌کند. پولی کم نشده است. فایل‌ها را می‌شود روی همین کامپیوتر نوشت.",
    settings: true, local: true,
  },
  no_key: {
    title: "کلید سرویس آنلاین وارد نشده",
    text: () => "برای نوشتن آنلاین، یک بار باید کلید را در تنظیمات وارد کرد. فایل‌ها را می‌شود روی همین کامپیوتر نوشت.",
    settings: true, local: true,
  },
  no_credit: {
    title: "اعتبار سرویس آنلاین تمام شده",
    text: () => "برای فایل‌های باقی‌مانده پولی کم نشده است. می‌شود حساب را شارژ کرد یا بقیه را روی همین کامپیوتر نوشت.",
    retry: "شارژ شد، دوباره امتحان کن", local: true,
  },
  busy: {
    title: "سرویس آنلاین شلوغ است",
    text: () => "برای فایل‌های باقی‌مانده پولی کم نشده است. چند دقیقه دیگر دوباره امتحان کنید.",
    retry: "امتحان دوباره", local: true,
  },
  cap: {
    title: "به سقف هزینهٔ این ماه رسیدیم",
    text: () => "چیزی فرستاده نشد. بقیه را می‌شود روی همین کامپیوتر نوشت، یا سقف را در تنظیمات بالاتر برد.",
    settings: true, local: true,
  },
  disk: {
    title: "جا کم است",
    text: () => "برای نوشتن باید کمی جای خالی روی کامپیوتر باشد. متن‌های نوشته‌شده سر جایشان هستند.",
    retry: "جا باز کردم، ادامه بده",
  },
  folder: {
    title: "پوشهٔ متن‌ها پیدا نشد",
    text: () => "نوشته‌ها از دست نرفته‌اند. اگر پوشه روی فلش یا هارد دیگری است آن را وصل کنید، یا در تنظیمات پوشهٔ دیگری انتخاب کنید.",
    retry: "امتحان دوباره", settings: true,
  },
  no_model: {
    title: "این کامپیوتر هنوز آماده نیست",
    text: () => "برنامه برای نوشتن بدون اینترنت، یک بار باید فایل زبان فارسی را دانلود کند.",
    model: true,
  },
  crash: {
    title: "برنامه چند بار متوقف شد",
    text: () => "متن‌های نوشته‌شده سر جایشان هستند. کامپیوتر را یک بار خاموش و روشن کنید و دوباره امتحان کنید.",
    retry: "امتحان دوباره",
  },
};

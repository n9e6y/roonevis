// Small tools for putting things on screen. Text always goes in as text, never as HTML.

type Child = Node | string | null | undefined | false | Child[];
type Props = Record<string, unknown>;

function flat(child: Child): (Node | string)[] {
  if (Array.isArray(child)) return child.flatMap(flat);
  return child === null || child === undefined || child === false ? [] : [child];
}

const $ = <T extends HTMLElement = HTMLElement>(id: string) => document.getElementById(id) as T;

function el<K extends keyof HTMLElementTagNameMap>(tag: K, props: Props = {}, ...children: Child[]): HTMLElementTagNameMap[K] {
  const node = document.createElement(tag);
  for (const [name, value] of Object.entries(props)) {
    if (value === undefined || value === null || value === false) continue;
    if (name.startsWith("on")) node.addEventListener(name.slice(2), value as EventListener);
    else if (name === "class") node.className = String(value);
    else if (name in node && name !== "list") (node as unknown as Props)[name] = value;
    else node.setAttribute(name, String(value));
  }
  node.append(...flat(children));
  return node;
}

// `data-key` lets the focus return to the same control after a redraw.
const button = (text: string, onclick: () => void, kind = "", more: Props = {}) =>
  el("button", { type: "button", class: kind, onclick, "data-key": text, ...more }, text);
const link = (text: string, onclick: () => void, kind = "", more: Props = {}) =>
  el("button", { type: "button", class: `text ${kind}`, onclick, "data-key": text, ...more }, text);
// A long folder may break after a slash.
const path = (text: string) => el("bdi", { dir: "ltr", class: "path" }, text.split(/(?<=[\\/])/).map((part) => [part, el("wbr")]));

function svg(viewBox: string, shapes: [string, Record<string, string | number>][], more: Record<string, string> = {}): SVGSVGElement {
  const make = (tag: string, attributes: Record<string, string | number>) => {
    const node = document.createElementNS("http://www.w3.org/2000/svg", tag);
    for (const [k, v] of Object.entries(attributes)) node.setAttribute(k, String(v));
    return node;
  };
  const picture = make("svg", { viewBox, "aria-hidden": "true", ...more }) as SVGSVGElement;
  picture.append(...shapes.map(([tag, attributes]) => make(tag, attributes)));
  return picture;
}

const TICK = "M2 7.5l3.5 3.5L12 3.5", ONWARD = "M13 7H1.5M6 2.5L1.5 7L6 11.5", PLUS = "M7 0v14M0 7h14", CROSS = "M1 1l12 12M13 1L1 13", DOWN = "M2 4.5l5 5l5-5";
const PENCIL = "M1.5 12.5l.8-3.2L10 1.6l2.4 2.4l-7.7 7.7zM8.4 3.2l2.4 2.4", BIN = "M1.5 3.5h11M5 3.5v-2h4v2M3 3.5l.7 9h6.6l.7-9M5.8 6v4M8.2 6v4";
const STATUS = {
  done: TICK, now: "M1 7h2l2-5 3 10 2-5h3", wait: "M7 1a6 6 0 1 0 .01 0M7 3.5V7l2.5 1.5",
  stop: "M4.5 2v10M9.5 2v10", bad: "M7 1.5L13 12.5H1zM7 5.5v3.2M7 10.6v.1",
};
const icon = (d: string, size = 14, kind = "") => svg("0 0 14 14", [["path", { d }]], { class: `icon ${kind}`, width: String(size), height: String(size) });
const PLAY = "M4 2l16 10L4 22z", PAUSE = "M6 2v20M16 2v20";
const playIcon = (paused: boolean) => svg("0 0 22 24", [["path", { d: paused ? PLAY : PAUSE, class: paused ? "full" : "" }]], { class: "icon", width: "20", height: "22" });
const BACK = "M3.2 3.1A5.4 5.4 0 1 1 1.6 7M3.4 .6L3.2 3.3L5.9 3.6", FORTH = "M10.8 3.1A5.4 5.4 0 1 0 12.4 7M10.6 .6L10.8 3.3L8.1 3.6";
const ALERT = "M17 9v10M17 24.5v.1", ARRIVING = "M17 8v15M11 17.5l6 6l6-6";
const sign = (d: string) => svg("0 0 34 34", [["circle", { cx: 17, cy: 17, r: 16 }], ["path", { d }]], { class: "icon", width: "34", height: "34" });
const doubtSign = () => svg("0 0 20 20", [["circle", { cx: 10, cy: 10, r: 9 }], ["path", { d: "M7.6 7.8a2.5 2.5 0 1 1 3.6 2.3c-.8.4-1.2.8-1.2 1.6M10 14.3v.1" }]], { class: "icon", width: "17", height: "17" });
const batterySign = () => svg("0 0 30 18", [["rect", { x: 1, y: 2, width: 24, height: 14 }], ["path", { d: "M28 6.5v5" }], ["path", { d: "M4 5h5v8H4z", class: "full" }]], { class: "icon", width: "30", height: "18" });

// A name keeps its beginning and its end when it is too long: the end often holds the date or the number.
// Persian is only split at a space, because a cut inside a word would break its joined letters.
function fileName(name: string): HTMLElement {
  const first = name.match(/[A-Za-z\u0590-\u08FF]/)?.[0] ?? "", dir = !first ? document.documentElement.dir : first < "\u0590" ? "ltr" : "rtl";
  let cut = name.length;
  if (name.length > 34) cut = dir === "ltr" && !/[\u0590-\u08FF]/.test(name) ? name.length - 11 : name.lastIndexOf(" ");
  if (cut < name.length - 20 || cut < 1) cut = name.length;
  return el("span", { class: `file ${dir === document.documentElement.dir ? "" : "across"}`, dir, title: name },
    el("span", { class: "start-of" }, name.slice(0, cut)), cut < name.length && el("span", { class: "end-of" }, name.slice(cut)));
}

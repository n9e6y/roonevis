// The drawings: sound is waves, text is rows of words. They show what is going on, not the real loudness.
// Only the ribbon beside a text has the real one.
// Drawn from right to left for Persian. CSS mirrors them for English (.flow).
// Everything is worked out from the recording's number, so a drawing never changes by itself, and is kept once made.

type Point = [number, number];

const rnd = (a: number, b: number) => { const v = Math.sin(a * 127.1 + b * 311.7 + 4.3) * 43758.5453; return v - Math.floor(v); };
const noise = (seed: number, x: number) => {
  const i = Math.floor(x), f = x - i, u = f * f * (3 - 2 * f);
  return rnd(seed, i) * (1 - u) + rnd(seed, i + 1) * u;
};
const ease = (x: number) => { const c = Math.max(0, Math.min(1, x)); return c * c * c * (c * (c * 6 - 15) + 10); };
const spread = (j: number, n: number) => (n > 1 ? (j / (n - 1)) * 2 - 1 : 0); // -1 to 1 over n lines
const upTo = (n: number) => Array.from({ length: n }, (_, i) => i);

function curve(p: Point[]): string {
  const at = ([x, y]: Point) => `${x.toFixed(1)} ${y.toFixed(1)}`;
  let d = `M${at(p[0])}`;
  for (let i = 1; i < p.length - 1; i++) d += `Q${at(p[i])} ${at([(p[i][0] + p[i + 1][0]) / 2, (p[i][1] + p[i + 1][1]) / 2])}`;
  return `${d}L${at(p[p.length - 1])}`;
}

const made = new Map<string, string>();
function keep(name: string, make: () => string): string {
  let d = made.get(name);
  if (d === undefined) {
    if (made.size > 1500) made.clear();
    made.set(name, d = make());
  }
  return d;
}

// Below, u runs from the list (0) to the panel (1), and `middle` is the height of the recording's row.
const loudness = (seed: number, u: number) => 0.1 + 0.9 * Math.pow(noise(seed, u * 15), 1.3);

const waves = (seed: number, middle: number, height: number, lines: number, from: number, to: number) =>
  keep(`waves${[seed, middle, height, lines, from, to]}`, () => upTo(lines).map((j) => curve(upTo(27).map((i): Point => {
    const v = i / 26, u = from + (to - from) * v;
    return [1000 - u * 1000, middle + spread(j, lines) * height * loudness(seed, u) * Math.min(1, v * 7, (1 - v) * 7)];
  }))).join(""));

// Rows of words. `doubts` is the part of them that the app was unsure about.
function writing(seed: number, middle: number, rows: number, gap: number, from: number, to: number, doubts = 0): { plain: string; doubtful: string } {
  const plain: string[] = [], doubtful: string[] = [], all = Math.ceil(rows);
  let word = 0;
  for (let r = 0; r < all; r++) {
    const y = (middle + (r - (all - 1) / 2) * gap).toFixed(1);
    const end = from + (to - from) * Math.min(1, rows - r) - 0.03 * rnd(seed, r + 9);
    for (let u = from; u < end - 0.02; word++) {
      const width = Math.min(end - u, (0.03 + rnd(seed * 3.1, word) * 0.075) * Math.min(1, (to - from) * 1.6));
      (doubts && rnd(seed * 5.3, word + 2) < doubts ? doubtful : plain).push(`M${(1000 - u * 1000).toFixed(1)} ${y}H${(1000 - (u + width) * 1000).toFixed(1)}`);
      u += width + 0.017;
    }
  }
  return { plain: plain.join(""), doubtful: doubtful.join("") };
}

// A recording on its way: from its row to a place on the panel. `stop` below 1 breaks it off there.
const river = (seed: number, middle: number, height: number, lines: number, target: number, width: number, stop = 1) =>
  keep(`river${[seed, middle, height, lines, target, width, stop]}`, () => upTo(lines).map((j) => {
    const o = spread(j, lines), p: Point[] = [], last = stop + (stop < 1 ? (rnd(seed, j) - 0.5) * 0.07 : 0);
    for (let i = 0; i <= 40 && i / 40 <= last; i++) {
      const u = i / 40, g = ease((u - 0.36) / 0.6);
      p.push([1000 - u * 1000, (middle + o * height * loudness(seed, u) * Math.min(1, u * 9)) * (1 - g) + (target + o * width) * g]);
    }
    return p.length > 2 ? curve(p) : "";
  }).join(""));

const missing = (middle: number, target: number, from: number) => curve(upTo(24).map((i): Point => { // the rest of a broken one
  const u = from + (i / 23) * (1 - from), g = ease((u - 0.36) / 0.6);
  return [1000 - u * 1000, middle * (1 - g) + target * g];
}));

// Choosing: every recording is a bundle of lines, a longer one has more. All run to the place that is chosen.
function toPlace(files: Recording[], all: number, target: number): string {
  const waiting = files.map((f, i) => ({ f, i })).filter(({ f }) => f.state === "waiting");
  const sum = waiting.reduce((n, { f }) => n + f.seconds, 0) || 1, crowd = all > CROWD;
  const height = Math.min(crowd ? 40 : 470 / all, 230);
  return keep(`place${[target, all, ...waiting.map(({ f, i }) => `${f.id}:${i}:${Math.round(f.seconds)}`)]}`, () => {
    const lines = waiting.map(({ f }) => Math.max(2, Math.round(((crowd ? 170 : 116) * f.seconds) / sum))), total = lines.reduce((a, n) => a + n, 0);
    let at = 0;
    return waiting.map(({ f, i }, k) => upTo(lines[k]).map((j) => {
      const middle = ((i + 0.5) / all) * 1000, end = target + spread(at++, total) * 98;
      return curve(upTo(35).map((s): Point => {
        const u = s / 34, g = ease((u - 0.36) / 0.6);
        return [1000 - u * 1000, (middle + spread(j, lines[k]) * height * loudness(f.id + 2, u) * Math.min(1, u * 9)) * (1 - g) + end * g];
      }));
    }).join("")).join("");
  });
}

// The start picture: sound comes in, passes one point, and leaves as lines of words.
function story(): SVGSVGElement {
  const lines = 108, rows = 9;
  const row = (r: number) => 210 + (r - (rows - 1) / 2) * 27;
  const sound = keep("story", () => upTo(lines).map((j) => curve(upTo(57).map((k): Point => {
    const o = spread(j, lines), u = k / 56, g = ease((u - 0.74) / 0.26);
    const loud = (0.14 + 0.86 * Math.pow(noise(3, u * 7.5 + 0.6), 1.25)) * (1 - ease((u - 0.42) / 0.3)) + 0.028;
    const drift = Math.sin(u * 7 + o * 1.3) * 26 * (1 - ease((u - 0.3) / 0.35));
    const y = 210 + o * 205 * loud + drift + Math.sin(u * 21 + o * 2.4) * 9 * loud;
    return [1366 - u * 1366 * 0.735, y * (1 - g) + (row(Math.floor((j / lines) * rows)) + ((j % (lines / rows)) - 5.5) * 0.36) * g];
  }))).join(""));
  const words = keep("story words", () => upTo(rows).map((r) => {
    const end = r === rows - 1 ? 210 : 44 + rnd(r, 5) * 60;
    let d = "", x = 1366 * 0.265;
    while (x > end + 16) {
      const width = 16 + rnd(r * 7.7, x) * 46;
      d += `M${x.toFixed(1)} ${row(r)}H${Math.max(end, x - width).toFixed(1)}`;
      x -= width + 9;
    }
    return d;
  }).join(""));
  return drawing("0 0 1366 420", [["wave", sound], ["word thick", words]], "story");
}

// The whole recording from top to bottom, beside its text: wide where it is loud. A thin bundle until we know.
function ribbon(loud: number[] | null): string {
  const parts = loud?.length ? loud : [0, 0];
  const points = [[0, 0.03], ...parts.map((l, k) => [(k + 0.5) / parts.length, 0.1 + 0.9 * l]), [1, 0.03]]; // where, and how wide
  return upTo(34).map((j) => curve(points.map(([v, wide]): Point => {
    const o = spread(j, 34);
    return [196 + Math.sin(v * 9) * 16 + o * 118 * wide + Math.sin(v * 40 + o * 2) * 5 * wide, v * 1000];
  }))).join("");
}

// Line styles are in app.css: wave, wait, word, doubt, broken.
const drawing = (viewBox: string, paths: [string, string][], kind = "") =>
  svg(viewBox, paths.filter(([, d]) => d).map(([name, d]) => ["path", { class: name, d }]), { class: `flow ${kind}`, preserveAspectRatio: "none" });

// Draws roonevis.ico: the thin waves of the panel, on its blue. node installer/icon.mjs <a Chromium> (only when it changes)
import { execFileSync } from "node:child_process";
import { mkdtempSync, readFileSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
const folder = mkdtempSync(join(tmpdir(), "icon-")), sizes = [16, 24, 32, 48, 64, 128, 256];
const loud = [0.22, 0.42, 0.7, 0.42, 1, 0.6, 0.82, 0.4, 0.22];
const pictures = sizes.map((size) => {
  const lines = size < 32 ? 3 : size < 64 ? 5 : 7, thick = Math.max(1.1, size / 52);
  const paths = Array.from({ length: lines }, (_, j) => {
    const p = loud.map((l, i) => [size * (0.1 + 0.1 * i), size * (0.5 + ((j / (lines - 1)) * 2 - 1) * 0.36 * l)]);
    let d = `M${p[0]}`;
    for (let i = 1; i < p.length - 1; i++) d += `Q${p[i]} ${[(p[i][0] + p[i + 1][0]) / 2, (p[i][1] + p[i + 1][1]) / 2]}`;
    return `<path d="${d}L${p.at(-1)}"/>`;
  }).join("");
  const page = join(folder, `${size}.html`), picture = join(folder, `${size}.png`);
  writeFileSync(page, `<body style="margin:0;background:#1E349E"><svg width="${size}" height="${size}" fill="none" stroke="#fff" stroke-width="${thick}" style="display:block">${paths}</svg>`);
  execFileSync(process.argv[2], ["--headless", "--hide-scrollbars", `--window-size=${size},${size}`, `--screenshot=${picture}`, `file://${page}`], { stdio: "ignore" });
  return readFileSync(picture);
});
const head = Buffer.alloc(6 + 16 * sizes.length);
head.writeUInt16LE(1, 2); head.writeUInt16LE(sizes.length, 4);
let at = head.length;
sizes.forEach((size, i) => {
  const e = 6 + 16 * i;
  head[e] = head[e + 1] = size % 256; head.writeUInt16LE(1, e + 4); head.writeUInt16LE(32, e + 6);
  head.writeUInt32LE(pictures[i].length, e + 8); head.writeUInt32LE(at, e + 12);
  at += pictures[i].length;
});
writeFileSync(new URL("roonevis.ico", import.meta.url), Buffer.concat([head, ...pictures]));
console.log(folder);

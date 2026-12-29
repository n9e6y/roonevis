// Shows the panel in a browser with pretend data: npm run dev
// Every page load compiles the TypeScript first, so after a change you only refresh. Only this computer can reach it.
// After `uv run python bench/sample.py` it shows your own recording. For the invented lesson: INVENTED=1 npm run dev
import { execFile } from "node:child_process";
import { createReadStream } from "node:fs";
import { readFile, stat } from "node:fs/promises";
import { createServer } from "node:http";
import { homedir } from "node:os";
import { dirname, extname, join, normalize } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const web = join(here, "../src/roonevis/panel/web");
const port = Number(process.env.PORT || 5173);
const kinds = { ".html": "text/html", ".js": "text/javascript", ".css": "text/css", ".woff2": "font/woff2", ".svg": "image/svg+xml" };

const compile = (project) => new Promise((done) =>
  execFile(process.execPath, [join(here, "node_modules/typescript/bin/tsc"), "-p", project], { cwd: here }, (error, out) => done(error ? out || String(error) : "")));

// The words of real people. They go inside the page, because another website could load a script or a JSON file from here.
const sample = async () => {
  if (process.env.INVENTED) return [];
  try { return JSON.parse(await readFile(join(here, "../bench/hyps/sample.json"), "utf8")); } catch { return []; }
};
const inPage = (value) => JSON.stringify(value).replaceAll("<", "\\u003c");

async function sound(file, request, reply) { // in parts, because the player moves through it
  const { size } = await stat(file), [, from, to] = /^bytes=(\d+)-(\d*)$/.exec(request.headers.range ?? "") ?? [];
  const start = Number(from ?? 0), end = to ? Math.min(Number(to), size - 1) : size - 1;
  if (start > end) return reply.writeHead(416, { "content-range": `bytes */${size}` }).end();
  reply.writeHead(from ? 206 : 200, { "accept-ranges": "bytes", "content-length": end - start + 1, "cross-origin-resource-policy": "same-origin",
    "cache-control": "no-store", ...(from && { "content-range": `bytes ${start}-${end}/${size}` }) });
  createReadStream(file, { start, end }).on("error", () => reply.destroy()).pipe(reply);
}

createServer(async (request, reply) => {
  if (!["localhost", "127.0.0.1"].includes((request.headers.host ?? "").split(":")[0])) return reply.writeHead(403).end();
  const path = normalize(decodeURIComponent(new URL(request.url, "http://localhost").pathname));
  const send = (code, kind, body) => reply.writeHead(code, { "content-type": `${kind}; charset=utf-8`, "cache-control": "no-store" }).end(body);
  try {
    if (path === "/") {
      const wrong = (await Promise.all([compile("tsconfig.json"), compile("preview/tsconfig.json")])).join("");
      if (wrong) return send(500, "text/plain", wrong);
      const page = await readFile(join(web, "index.html"), "utf8");
      const real = (await sample()).map(({ path, ...rest }) => rest);
      return send(200, "text/html", page.replace('<script src="words.js">',
        () => `<script>window.real = ${inPage(real)}${process.env.INVENTED ? "" : `; window.folder = ${inPage(join(homedir(), "Documents", "roonevis"))}`}</script>\n<script src="/pretend.js"></script>\n<script src="words.js">`));
    }
    if (path.startsWith("/sound/")) return await sound((await sample())[Number(path.slice(7))].path, request, reply);
    const file = path === "/pretend.js" ? join(here, "build/preview/pretend.js") : join(web, path);
    send(200, kinds[extname(file)] ?? "application/octet-stream", await readFile(file));
  } catch {
    send(404, "text/plain", "not found");
  }
}).listen(port, "127.0.0.1", () => console.log(`http://localhost:${port}`));

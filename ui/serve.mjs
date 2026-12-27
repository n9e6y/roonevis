// Shows the panel in a browser with pretend data: npm run dev
// Every page load compiles the TypeScript first, so after a change you only refresh. Only this computer can reach it.
import { execFile } from "node:child_process";
import { readFile } from "node:fs/promises";
import { createServer } from "node:http";
import { dirname, extname, join, normalize } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const web = join(here, "../src/roonevis/panel/web");
const port = Number(process.env.PORT || 5173);
const kinds = { ".html": "text/html", ".js": "text/javascript", ".css": "text/css", ".woff2": "font/woff2" };

const compile = (project) => new Promise((done) =>
  execFile(process.execPath, [join(here, "node_modules/typescript/bin/tsc"), "-p", project], { cwd: here }, (error, out) => done(error ? out || String(error) : "")));

createServer(async (request, reply) => {
  const path = normalize(decodeURIComponent(new URL(request.url, "http://localhost").pathname));
  const send = (code, kind, body) => reply.writeHead(code, { "content-type": `${kind}; charset=utf-8`, "cache-control": "no-store" }).end(body);
  try {
    if (path === "/") {
      const wrong = (await Promise.all([compile("tsconfig.json"), compile("preview/tsconfig.json")])).join("");
      if (wrong) return send(500, "text/plain", wrong);
      const page = await readFile(join(web, "index.html"), "utf8");
      return send(200, "text/html", page.replace('<script src="words.js">', '<script src="/pretend.js"></script>\n<script src="words.js">'));
    }
    const file = path === "/pretend.js" ? join(here, "build/preview/pretend.js") : join(web, path);
    send(200, kinds[extname(file)] ?? "application/octet-stream", await readFile(file));
  } catch {
    send(404, "text/plain", "not found");
  }
}).listen(port, "127.0.0.1", () => console.log(`http://localhost:${port}`));

import { createServer, type IncomingMessage, type ServerResponse } from "node:http";
import { mkdirSync, readFileSync, statSync } from "node:fs";
import { basename, join } from "node:path";
import { parseArgs } from "node:util";
import { Store } from "./db/store";
import { Problem } from "./db/actions";
import { rpc } from "./mcp";

const device = "/savour-device/v1/";
const { values } = parseArgs({ options: {
  home: { type: "string" }, port: { type: "string", default: "18770" }, release: { type: "string", default: "1" },
} });
if (!values.home) throw new Error("Pass --home with a private Savour data directory.");
const home = values.home;
process.umask(0o077);
mkdirSync(home, { recursive: true, mode: 0o700 });
if (statSync(home).mode & 0o077) throw new Error("Savour home must be private to the owner.");
const operator = readFileSync(join(home, "operator.key"), "utf8").trim();
if (!/^[\w-]{43}$/.test(operator)) throw new Error("Invalid Savour operator key.");
const store = new Store(join(home, "savour.sqlite"), operator);
const assets = join(import.meta.dirname, "public");
const types: Record<string, string> = {
  html: "text/html; charset=utf-8", js: "text/javascript", css: "text/css",
  woff2: "font/woff2", webp: "image/webp", svg: "image/svg+xml",
};

function json(res: ServerResponse, value: unknown, status = 200) {
  res.writeHead(status, { "Content-Type": "application/json" }).end(JSON.stringify(value));
}

async function body(req: IncomingMessage, kind = "application/json", limit = 512_000) {
  if (req.headers["content-type"]?.split(";")[0].trim().toLowerCase() !== kind)
    throw new Problem("Expected " + kind, 415);
  if (Number(req.headers["content-length"]) > limit) throw new Problem("Request too large.", 413);
  let size = 0;
  const pieces: Buffer[] = [];
  for await (const chunk of req) {
    size += chunk.length;
    if (size > limit) throw new Problem("Request too large.", 413);
    pieces.push(chunk);
  }
  return Buffer.concat(pieces);
}

async function input(req: IncomingMessage) {
  const bytes = await body(req);
  try {
    return JSON.parse(bytes.toString());
  } catch {
    throw new Problem("Expected valid JSON.");
  }
}

function asset(res: ServerResponse, path: string) {
  if (path === "/") path = "/index.html";
  if (!/^\/(?:(?:recipes|fonts)\/)?[a-zA-Z0-9_.-]+\.(?:html|js|css|woff2|webp|svg)$/.test(path))
    throw new Problem("Not found.", 404);
  let file;
  try {
    file = readFileSync(join(assets, path));
  } catch {
    throw new Problem("Not found.", 404);
  }
  res.writeHead(200, { "Content-Type": types[path.split(".").pop()!] }).end(file);
}

function photo(res: ServerResponse, path: string) {
  if (path.startsWith("/recipes/")) return asset(res, path);
  const image = store.photo(path);
  if (!image) throw new Problem("Photo not found.", 404);
  res.writeHead(200, { "Content-Type": "image/jpeg" }).end(image);
}

async function serve(req: IncomingMessage, res: ServerResponse) {
  const { headers, method } = req;
  const path = (req.url ?? "").split("?")[0];
  const host = headers.host;
  const local = host === "127.0.0.1:" + req.socket.localPort;
  const bearer = headers.authorization?.match(/^Bearer ([\w-]{43})$/)?.[1] ?? "";
  if (path.startsWith(device)) {
    if (!host || (!local && host !== store.host) || headers.origin !== undefined)
      throw new Problem("Use the private iPhone address.", 403);
    if (!store.authorized("phone", bearer)) throw new Problem("An active Savour iPhone enrollment is required.", 401);
    if (method !== "GET") throw new Problem("Read-only device API.", 405);
    const route = path.slice(device.length);
    if (route === "library") return json(res, { format: 1, library: store.library, ...store.load() });
    if (route.startsWith("photos/")) {
      const recipe = store.load().recipes.find((r) => r.id === route.slice(7));
      if (recipe && headers["x-savour-photo"] !== recipe.photo)
        throw new Problem("Refresh the library before downloading this photo.", 409);
      if (recipe?.photo) return photo(res, recipe.photo);
    }
    throw new Problem("No such device resource.", 404);
  }

  if (!local || headers.forwarded || headers["x-forwarded-host"] || headers["x-forwarded-for"] ||
      (headers.origin !== undefined && headers.origin !== "http://" + host))
    throw new Problem("Local Savour access required.", 403);
  if (method === "GET" && path === "/health") {
    return json(res, { service: "savour", version: Number(values.release), status: "ready", commit: basename(import.meta.dirname) });
  }
  if (path === "/mcp") {
    if (headers.origin !== undefined || headers["sec-fetch-site"] === "cross-site")
      throw new Problem("Use an MCP client.", 403);
    const authorize = () => {
      if (!store.authorized("mcp", bearer)) throw new Problem("An active Savour MCP enrollment is required.", 401);
    };
    authorize();
    if (method !== "POST") {
      res.setHeader("Allow", "POST");
      throw new Problem("Use POST.", 405);
    }
    const payload = await body(req);
    authorize();
    const result = rpc(payload.toString(), store);
    if (result === null) return res.writeHead(202).end();
    return json(res, result);
  }

  if (!path.startsWith("/api/")) {
    if (method === "GET") return asset(res, path);
    throw new Problem("Not found.", 404);
  }
  if (headers["sec-fetch-site"] && headers["sec-fetch-site"] !== "same-origin")
    throw new Problem("Open Savour from KI Services.", 403);
  if (method === "POST" && path === "/api/session") {
    const session = store.open((await input(req))?.key);
    res.setHeader("Set-Cookie", "savour=" + session + "; Path=/api/; HttpOnly; SameSite=Strict; Max-Age=28800");
    return json(res, { ok: true });
  }
  const cookie = headers.cookie?.match(/(?:^|; *)savour=([\w-]{43})(?:;|$)/)?.[1] ?? "";
  if (!store.authorized("browser", cookie)) throw new Problem("Open Savour from KI Services.", 401);
  if (method === "GET") {
    if (path === "/api/library") {
      const library = store.load();
      if (headers["x-library-revision"] === library.revision) return res.writeHead(204).end();
      return json(res, library);
    }
    if (path === "/api/connections") return json(res, store.connections());
    if (path.startsWith("/api/photos/")) return photo(res, path);
  }
  if (method === "POST") {
    if (path === "/api/library") return json(res, store.save(await input(req)));
    if (path === "/api/connections") return json(res, store.manage(await input(req)));
    if (path === "/api/photos") return json(res, store.upload(await body(req, "image/jpeg", 4_000_000)));
  }
  throw new Problem("Not found.", 404);
}

const server = createServer((req, res) => {
  res.setHeader("Cache-Control", "private, no-store");
  res.setHeader("X-Content-Type-Options", "nosniff");
  res.setHeader("Referrer-Policy", "no-referrer");
  res.setHeader("Content-Security-Policy",
    "default-src 'self'; img-src 'self' blob: data:; style-src 'self' 'unsafe-inline'; base-uri 'none'; frame-ancestors 'none'; object-src 'none'");
  serve(req, res).catch((error) => {
    if (error instanceof Problem) json(res, { error: error.message }, error.status);
    else json(res, { error: "Savour could not complete this request." }, 500);
  });
});
server.listen(Number(values.port), "127.0.0.1", () => {
  const address = server.address();
  if (address && typeof address !== "string") console.log("Savour ready on 127.0.0.1:" + address.port);
});
process.on("SIGTERM", () => server.close(() => store.close()));

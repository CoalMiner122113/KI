import { createHash, createHmac, randomBytes, randomUUID, timingSafeEqual } from "node:crypto";
import { DatabaseSync } from "node:sqlite";
import { z } from "zod/v4";
import type { Library } from "../lib/recipes";
import { apply, Problem } from "./actions";
import { starter } from "./starter";

const now = () => Math.floor(Date.now() / 1000);
const token = () => randomBytes(32).toString("base64url");
const hash = (value: string) => createHash("sha256").update(value).digest("hex");
const hostname = /^(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.){2,}ts\.net$/;
const command = z.strictObject({
  revision: z.string(), name: z.string(), arguments: z.record(z.string(), z.unknown()),
});
const connection = z.discriminatedUnion("action", [
  z.strictObject({ action: z.literal("host"), host: z.string().trim().toLowerCase().max(253).regex(hostname) }),
  z.strictObject({
    action: z.literal("enroll"), label: z.string().trim().min(1).max(80), scope: z.enum(["phone", "mcp"]),
  }),
  z.strictObject({ action: z.literal("revoke"), id: z.uuid() }),
]);

export class Store {
  private db: DatabaseSync;
  private operator: string;
  readonly library: string;

  constructor(path: string, operator: string) {
    this.operator = operator;
    this.db = new DatabaseSync(path);
    this.db.exec("PRAGMA busy_timeout=3000; PRAGMA secure_delete=ON");
    this.db.exec([
      "CREATE TABLE IF NOT EXISTS library (id INTEGER PRIMARY KEY CHECK(id=1), uuid TEXT, host TEXT, body TEXT)",
      "CREATE TABLE IF NOT EXISTS photos (path TEXT PRIMARY KEY, created INTEGER, image BLOB)",
      "CREATE TABLE IF NOT EXISTS used_launches (nonce TEXT PRIMARY KEY, expires INTEGER)",
      "CREATE TABLE IF NOT EXISTS enrollments (id TEXT PRIMARY KEY, label TEXT, scope TEXT, digest TEXT UNIQUE, expires INTEGER, revoked INTEGER)",
    ].join(";"));
    this.db.prepare("INSERT OR IGNORE INTO library VALUES(1,?,'',?)").run(randomUUID(), JSON.stringify(starter()));
    this.library = this.db.prepare("SELECT uuid FROM library").get()!.uuid as string;
  }

  close() {
    this.db.close();
  }

  load(): Library {
    return JSON.parse(this.db.prepare("SELECT body FROM library").get()!.body as string);
  }

  save(input: unknown) {
    const checked = command.safeParse(input);
    if (!checked.success) throw new Problem("Invalid library operation.");
    this.db.exec("BEGIN IMMEDIATE");
    try {
      const lib = this.load();
      if (checked.data.revision !== lib.revision)
        throw new Problem("Your library changed elsewhere. Refresh before saving.", 409);
      const before = new Set(lib.recipes.map((r) => r.photo));
      if (!apply(lib, checked.data, true).write) throw new Problem("Choose an edit.");
      for (const { photo } of lib.recipes) {
        if (photo.startsWith("/api/photos/") && !before.has(photo) && !this.photo(photo))
          throw new Problem("Photo expired. Choose the image again.");
        before.delete(photo);
      }
      for (const path of before)
        if (path.startsWith("/api/photos/")) this.db.prepare("DELETE FROM photos WHERE path=?").run(path);
      lib.revision = randomUUID();
      this.db.prepare("UPDATE library SET body=?").run(JSON.stringify(lib));
      this.db.exec("COMMIT");
      return lib;
    } catch (error) {
      this.db.exec("ROLLBACK");
      throw error;
    }
  }

  upload(data: Buffer) {
    if (!data.subarray(0, 3).equals(Buffer.from([0xff, 0xd8, 0xff])))
      throw new Problem("Choose a JPEG photo.");
    // Discard abandoned uploads after a day. Never discard a referenced photo.
    this.db.prepare("DELETE FROM photos WHERE created<? AND path NOT IN " +
      "(SELECT json_extract(r.value,'$.photo') FROM library,json_each(body,'$.recipes') r)").run(now() - 86400);
    const photo = "/api/photos/" + randomUUID();
    this.db.prepare("INSERT INTO photos VALUES(?,?,?)").run(photo, now(), data);
    return { photo };
  }

  photo(path: string) {
    return this.db.prepare("SELECT image FROM photos WHERE path=?").get(path)?.image as Uint8Array | undefined;
  }

  // KI signs a 45-second, single-use launch ticket. The durable operator key stays on disk.
  open(key: unknown) {
    const invalid = new Problem("Reopen Savour from KI Services.", 401);
    if (typeof key !== "string" || !/^\d{10}\.[a-f0-9]{32}\.[a-f0-9]{64}$/.test(key)) throw invalid;
    const [expires, nonce, signature] = key.split(".");
    const expected = createHmac("sha256", this.operator).update("savour-launch:" + expires + "." + nonce).digest();
    if (Number(expires) <= now() || Number(expires) > now() + 45 ||
        !timingSafeEqual(expected, Buffer.from(signature, "hex"))) throw invalid;
    this.db.prepare("DELETE FROM used_launches WHERE expires<=?").run(now());
    if (!this.db.prepare("INSERT OR IGNORE INTO used_launches VALUES(?,?)").run(nonce, Number(expires)).changes)
      throw invalid;
    const session = token();
    this.db.prepare("DELETE FROM enrollments WHERE scope='browser' AND expires<=?").run(now());
    this.db.prepare("INSERT INTO enrollments VALUES(?,'','browser',?,?,NULL)")
      .run(randomUUID(), hash(session), now() + 8 * 3600);
    return session;
  }

  authorized(scope: "phone" | "browser" | "mcp", secret: string) {
    return /^[\w-]{43}$/.test(secret) && !!this.db.prepare(
      "SELECT 1 FROM enrollments WHERE scope=? AND digest=? AND expires>? AND revoked IS NULL"
    ).get(scope, hash(secret), now());
  }

  get host() {
    return this.db.prepare("SELECT host FROM library").get()!.host as string;
  }

  connections() {
    return {
      host: this.host,
      enrollments: this.db.prepare(
        "SELECT id,label,scope,expires,revoked FROM enrollments WHERE scope IN ('mcp','phone') ORDER BY rowid DESC"
      ).all(),
    };
  }

  manage(input: unknown) {
    const checked = connection.safeParse(input);
    if (!checked.success) throw new Problem("Check the device name, access type or private .ts.net hostname.");
    const data = checked.data;
    if (data.action === "host") {
      this.db.prepare("UPDATE library SET host=?").run(data.host);
    } else if (data.action === "enroll") {
      if (data.scope === "phone" && !this.host) throw new Problem("Save the private Mac hostname first.");
      const value = token();
      this.db.prepare("INSERT INTO enrollments VALUES(?,?,?,?,?,NULL)")
        .run(randomUUID(), data.label, data.scope, hash(value), now() + 90 * 86400);
      return { ...this.connections(), token: value };
    } else {
      this.db.prepare("UPDATE enrollments SET revoked=? WHERE id=? AND scope IN ('mcp','phone') AND revoked IS NULL")
        .run(now(), data.id);
    }
    return this.connections();
  }
}

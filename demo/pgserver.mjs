// Local demo PostgreSQL. PGlite is PostgreSQL compiled to WebAssembly; this file adds a TCP front
// so that ordinary clients (psycopg, psql) can connect with a normal connection string.
// The database name in the string picks a seed file: postgresql://demo@127.0.0.1:PORT/clinic -> SEED_DIR/clinic.sql
// "<name>__scratch" is a private copy of <name>, used for the "remove the price column" demo.
import net from "node:net";
import fs from "node:fs";
import path from "node:path";
import { PGlite } from "@electric-sql/pglite";

const [port, seedDir] = [Number(process.argv[2] || 13781), process.argv[3] || ".data/seed"];
const MAX_OPEN = 4; // each open database is one WebAssembly instance, so close the least recently used
const open = new Map(); // name -> {db: Promise<PGlite>, tail: Promise, users, used}

async function create(name) {
  const file = path.join(seedDir, name.replace(/__scratch$/, "") + ".sql");
  const db = await PGlite.create();
  await db.exec(fs.readFileSync(file, "utf8"));
  return db;
}

async function get(name) {
  if (!/^[a-z0-9_]+$/.test(name) || !fs.existsSync(path.join(seedDir, name.replace(/__scratch$/, "") + ".sql"))) return null;
  let e = open.get(name);
  if (!e) {
    e = { db: create(name), tail: Promise.resolve(), users: 0, used: 0 };
    open.set(name, e);
    e.db.catch(() => open.delete(name));
  }
  e.used = Date.now();
  e.users++;
  const idle = [...open].filter(([n, x]) => x.users === 0 && !n.endsWith("__scratch")).sort((a, b) => a[1].used - b[1].used);
  while (open.size > MAX_OPEN && idle.length) {
    const [n, x] = idle.shift();
    open.delete(n);
    (await x.db).close().catch(() => {});
  }
  return e;
}

const frame = (type, body) => {
  const head = Buffer.alloc(5);
  head.write(type);
  head.writeInt32BE(body.length + 4, 1);
  return Buffer.concat([head, body]);
};
const HELLO = Buffer.concat([
  frame("R", Buffer.alloc(4)),
  ...Object.entries({ server_version: "17.5", server_encoding: "UTF8", client_encoding: "UTF8", DateStyle: "ISO, MDY",
    TimeZone: "GMT", integer_datetimes: "on", standard_conforming_strings: "on" }).map(([k, v]) => frame("S", Buffer.from(`${k}\0${v}\0`))),
  frame("K", Buffer.alloc(8)),
  frame("Z", Buffer.from("I")),
]);

function fatal(sock, code, text) {
  sock.end(frame("E", Buffer.from(`SFATAL\0VFATAL\0C${code}\0M${text}\0\0`)));
}

const server = net.createServer((sock) => {
  let buf = Buffer.alloc(0), entry = null, db = null, release = null, busy = false, closed = false, started = false;

  const finish = async () => {
    if (closed) return;
    closed = true;
    while (busy) await new Promise((r) => setTimeout(r, 2));
    if (release) {
      try { await db.exec("ROLLBACK"); } catch {}
      try { await db.exec("DISCARD ALL; SET search_path TO public"); } catch {}
      release();
    }
    if (entry) entry.users--;
  };

  const pump = async () => {
    if (busy || closed) return;
    busy = true;
    try {
      while (!closed) {
        if (!started) {
          if (buf.length < 8) break;
          const len = buf.readInt32BE(0), code = buf.readInt32BE(4);
          if (buf.length < len) break;
          const msg = buf.subarray(0, len);
          buf = buf.subarray(len);
          if (code === 80877103 || code === 80877104) { sock.write("N"); continue; } // SSL / GSS: not offered
          if (code === 80877102) { sock.end(); break; } // cancel request
          const f = msg.subarray(8).toString().split("\0");
          const args = {};
          for (let i = 0; i + 1 < f.length && f[i]; i += 2) args[f[i]] = f[i + 1];
          const name = args.database || args.user;
          entry = await get(name);
          if (!entry) { fatal(sock, "3D000", `database "${name}" does not exist`); break; }
          db = await entry.db;
          // One client at a time per database: PGlite is a single PostgreSQL session.
          const before = entry.tail;
          entry.tail = new Promise((r) => (release = r));
          await before;
          started = true;
          sock.write(HELLO); // PGlite has already started its session, so answer the greeting here
          continue;
        }
        if (buf.length < 5) break;
        const len = buf.readInt32BE(1) + 1;
        if (buf.length < len) break;
        const msg = buf.subarray(0, len);
        buf = buf.subarray(len);
        if (msg[0] === 0x58) { sock.end(); break; } // Terminate
        const out = await db.execProtocolRaw(new Uint8Array(msg));
        if (out.length && !sock.destroyed) sock.write(out);
      }
    } catch (e) {
      console.error("pgserver:", e.message);
      sock.destroy();
    } finally {
      busy = false;
    }
  };
  sock.on("data", (d) => { buf = Buffer.concat([buf, d]); pump(); });
  sock.on("error", () => {});
  sock.on("close", finish);
});
server.listen(port, "127.0.0.1", () => console.log(`demo PostgreSQL on 127.0.0.1:${port}`));

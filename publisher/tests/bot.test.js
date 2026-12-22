import assert from "node:assert/strict";
import { generateKeyPairSync, verify } from "node:crypto";
import { DatabaseSync } from "node:sqlite";
import test from "node:test";
import { makeLicense, encode } from "../tgcloud/lib/protocol.js";
import { createService } from "../tgcloud/lib/service.js";
import { signBytes } from "../signer.js";

test("owner-only activation approval, grants, one-device renewal, owner-only HWID reset, audit and valid Ed25519", async () => {
  const sqlite = new DatabaseSync(":memory:");
  sqlite.exec(`
    CREATE TABLE accounts(id INTEGER PRIMARY KEY, enabled INTEGER NOT NULL DEFAULT 1, hwid TEXT, last_reset TEXT, modified INTEGER NOT NULL);
    CREATE TABLE resets(id TEXT PRIMARY KEY, account INTEGER NOT NULL, before TEXT NOT NULL, after TEXT NOT NULL, host TEXT, os TEXT,
      created INTEGER NOT NULL, status TEXT NOT NULL DEFAULT 'pending', notified INTEGER NOT NULL DEFAULT 0);
    CREATE TABLE activation_requests(id TEXT PRIMARY KEY, account INTEGER NOT NULL, hwid TEXT NOT NULL,
      host TEXT, os TEXT, created INTEGER NOT NULL, status TEXT NOT NULL DEFAULT 'pending', notified INTEGER NOT NULL DEFAULT 0);
    CREATE TABLE audit(id TEXT PRIMARY KEY, account INTEGER NOT NULL, event TEXT NOT NULL, created INTEGER NOT NULL, hwid TEXT);
  `);
  const db = {
    run: async (sql, params) => ({ rowsAffected: sqlite.prepare(sql).run(params).changes }),
    get: async (sql, params) => sqlite.prepare(sql).get(params),
    all: async sql => sqlite.prepare(sql).all(),
  };
  const notices = [], queue = new Map(), documents = new Map();
  const api = {
    sendMessage: async p => { notices.push(["message", p]); },
    sendDocument: async p => { notices.push(["file", p]); },
    answerCallbackQuery: async p => { notices.push(["callback", p]); },
    getFileContent: async id => documents.get(id),
  };
  const kv = { set: async (key, value) => queue.set(key, value), get: async key => queue.get(key) };
  const InputFile = class { constructor(content, name) { this.content = content; this.name = name; } };
  const { privateKey, publicKey } = generateKeyPairSync("ed25519");
  const seed = privateKey.export({ format: "der", type: "pkcs8" }).subarray(-32).toString("hex");
  const owner = 9234567890, user = 8123456789, t = 1800000000;
  const service = createService({ db, api, kv, InputFile, owner, now: () => t,
    license: (hwid, now) => makeLicense(hwid, now, seed, signBytes) });
  const m = (id, message_id, fields) => ({ message_id, from: { id }, chat: { id, type: "private" }, ...fields });
  const a = "a".repeat(64), b = "b".repeat(64);
  const req = (hwid, host) => encode(JSON.stringify({ v: 1, product: "JARVIS-Windows", purpose: "request", hwid, host, password: "drop me" }));
  documents.set("first", req(a, "Old-PC"));
  documents.set("new", req(b, "Новый ПК"));
  const doc = id => ({ document: { file_id: id, file_name: "JARVIS.jarvis-request", file_size: documents.get(id).length } });

  await service.onMessage(m(user, 1, doc("first")));
  assert.match(notices.at(-1)[1].text, /после одобрения/);
  const activationNotice = notices.at(-2)[1];
  assert.equal(activationNotice.chat_id, owner);
  const [approve, decline] = activationNotice.reply_markup.inline_keyboard[0];
  assert.equal(approve.text, "Одобрить");
  const actClick = (id, data) => ({ id: "activation", data, from: { id },
    message: { chat: { id, type: "private" } } });
  await service.onMessage(m(user, 2, doc("first")));
  assert.equal(notices.filter(e => e[0] === "file").length, 1);
  await service.onCallback(actClick(user, approve.callback_data));
  assert.equal(await db.get("SELECT * FROM accounts WHERE id=:id", { ":id": user }), undefined);
  await service.onMessage(m(owner, 3, { text: "/requests" }));
  assert.equal(notices.at(-1)[1].reply_markup.inline_keyboard[0][0].callback_data, approve.callback_data);
  await service.onCallback(actClick(owner, approve.callback_data));
  assert.match(notices.at(-1)[1].text, /Лицензия отправлена/);
  const issued = notices.at(-2)[1];
  assert.equal(issued.chat_id, user);
  assert.match(issued.document.name, /jarvis-license$/);
  const first = JSON.parse(Buffer.from(issued.document.content).toString());
  await service.onCallback(actClick(owner, decline.callback_data));
  assert.match(notices.at(-1)[1].text, /уже есть решение/);
  assert.equal(JSON.parse(first.payload).hwid, a);
  assert.equal(JSON.parse(first.payload).exp - t, 30 * 86400);
  assert(verify(null, Buffer.from(first.payload), publicKey, Buffer.from(first.signature, "base64")));
  await service.onMessage(m(user, 4, doc("new")));
  assert.match(notices.at(-1)[1].text, /другой ПК/);
  await service.onMessage(m(user, 5, { text: "сбросить хвид" }));
  await service.onMessage(m(user, 6, doc("new")));
  const ownerFile = notices.find(e => e[0] === "file" && e[1].chat_id === owner && e[1].document.name.startsWith("JARVIS-HWID-"))[1];
  const report = JSON.parse(Buffer.from(ownerFile.document.content).toString());
  assert.equal(report.имя_компьютера, "Новый ПК");
  assert.equal(report.новый_hwid, b);
  assert(!JSON.stringify(report).includes("drop me"));
  const callback = ownerFile.reply_markup.inline_keyboard[0][0].callback_data;
  const click = id => ({ id: "callback1", data: callback, from: { id }, message: { chat: { id, type: "private" } } });
  await service.onCallback(click(user));
  assert.equal((await db.get("SELECT hwid FROM accounts WHERE id=:id", { ":id": user })).hwid, a);
  await service.onCallback(click(owner));
  assert.equal((await db.get("SELECT hwid FROM accounts WHERE id=:id", { ":id": user })).hwid, b);
  assert.equal((await db.all("SELECT * FROM audit")).length, 4);
  await service.onMessage(m(owner, 7, { text: "/log" }));
  assert.equal(notices.at(-1)[1].document.name, "JARVIS-audit.json");
  await service.onMessage(m(user, 8, doc("new")));
  assert.equal(JSON.parse(JSON.parse(Buffer.from(notices.at(-1)[1].document.content)).payload).hwid, b);

  const another = user + 10;
  await service.onMessage(m(another, 9, doc("first")));
  const reject = notices.at(-2)[1].reply_markup.inline_keyboard[0][1].callback_data;
  await service.onCallback(actClick(owner, reject));
  assert.match(notices.at(-1)[1].text, /отклонена/);
  assert.equal(await db.get("SELECT * FROM accounts WHERE id=:id", { ":id": another }), undefined);
  assert.equal((await db.get("SELECT status FROM activation_requests WHERE account=:id", { ":id": another })).status, "denied");
  await service.onMessage(m(owner, 10, { text: "/revoke " + user }));
  await service.onMessage(m(user, 11, doc("new")));
  assert.match(notices.at(-1)[1].text, /Доступ отключён/);

});

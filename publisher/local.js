/** Local Bot API transport for accounts awaiting Telegram Serverless. */
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { DatabaseSync } from "node:sqlite";
import { makeLicense } from "./tgcloud/lib/protocol.js";
import { createService } from "./tgcloud/lib/service.js";
import { signBytes } from "./signer.js";

const configFile = process.argv[2];
const config = JSON.parse(readFileSync(configFile, "utf8"));
const seed = readFileSync(config.key, "utf8").trim();
if (!/^[0-9]+:[A-Za-z0-9_-]+$/.test(config.token) || !/^[0-9a-f]{64}$/.test(seed)) {
  console.error("Некорректная конфигурация.");
  process.exit(1);
}
const sql = new DatabaseSync(join(dirname(configFile), "activations.sqlite"));
sql.exec(`
  PRAGMA busy_timeout=4000;
  PRAGMA journal_mode=WAL;
  CREATE TABLE IF NOT EXISTS accounts(id INTEGER PRIMARY KEY, enabled INTEGER NOT NULL DEFAULT 1, hwid TEXT, last_reset TEXT, modified INTEGER NOT NULL);
  CREATE TABLE IF NOT EXISTS resets(id TEXT PRIMARY KEY, account INTEGER NOT NULL, before TEXT NOT NULL, after TEXT NOT NULL, host TEXT, os TEXT,
    created INTEGER NOT NULL, status TEXT NOT NULL DEFAULT 'pending', notified INTEGER NOT NULL DEFAULT 0);
  CREATE TABLE IF NOT EXISTS activation_requests(id TEXT PRIMARY KEY, account INTEGER NOT NULL, hwid TEXT NOT NULL,
    host TEXT, os TEXT, created INTEGER NOT NULL, status TEXT NOT NULL DEFAULT 'pending', notified INTEGER NOT NULL DEFAULT 0);
  CREATE TABLE IF NOT EXISTS audit(id TEXT PRIMARY KEY, account INTEGER NOT NULL, event TEXT NOT NULL, created INTEGER NOT NULL, hwid TEXT);
  CREATE TABLE IF NOT EXISTS metadata(key TEXT PRIMARY KEY, value TEXT NOT NULL, expires INTEGER);
`);
const run = (statement, params = {}) => sql.prepare(statement).run(params);
const get = (statement, params = {}) => sql.prepare(statement).get(params);
const now = () => Math.floor(Date.now() / 1000);
const db = { run: async (s, p) => ({ rowsAffected: run(s, p).changes }),
  get: async (s, p) => get(s, p), all: async (s, p = {}) => sql.prepare(s).all(p) };

const kv = {
  async get(key) {
    const row = get("SELECT value FROM metadata WHERE key=:key AND (expires IS NULL OR expires>:now)", { ":key": key, ":now": now() });
    return row ? JSON.parse(row.value) : null;
  },
  async set(key, value, { ttl } = {}) {
    run("INSERT INTO metadata(key,value,expires) VALUES(:key,:value,:exp) ON CONFLICT(key) DO UPDATE SET value=excluded.value,expires=excluded.expires",
      { ":key": key, ":value": JSON.stringify(value), ":exp": ttl ? now() + ttl : null });
  },
};

class InputFile {
  constructor(bytes, name, { type } = {}) { this.bytes = bytes; this.name = name; this.type = type; }
}

async function call(method, data = {}) {
  const request = { method: "POST", signal: AbortSignal.timeout(method === "getUpdates" ? 36_000 : 18_000) };
  if (data.document instanceof InputFile) {
    const form = new FormData();
    for (const [key, value] of Object.entries(data)) {
      if (value instanceof InputFile) form.append(key, new Blob([value.bytes], { type: value.type }), value.name);
      else form.append(key, typeof value === "object" ? JSON.stringify(value) : String(value));
    }
    request.body = form;
  } else {
    request.headers = { "Content-Type": "application/json" };
    request.body = JSON.stringify(data);
  }
  const response = await fetch("https://api.telegram.org/bot" + config.token + "/" + method, request);
  const payload = await response.json();
  if (!payload.ok) throw new Error("Bot API " + (payload.error_code || response.status));
  return payload.result;
}

const api = Object.fromEntries(["sendMessage", "sendDocument", "answerCallbackQuery"].map(method => [method, data => call(method, data)]));
api.getFileContent = async file_id => {
  const file = await call("getFile", { file_id });
  if (!(file.file_size > 0 && file.file_size <= 8192) || typeof file.file_path !== "string"
      || !/^[\w./-]+$/.test(file.file_path) || file.file_path.split("/").includes("..")) throw new Error("file limits");
  const response = await fetch("https://api.telegram.org/file/bot" + config.token + "/" + file.file_path,
    { signal: AbortSignal.timeout(15000) });
  if (!response.ok) throw new Error("file unavailable");
  return new Uint8Array(await response.arrayBuffer());
};

async function onUpdate(update) {
  let owner = await kv.get("owner");
  const m = update.message;
  const id = m?.from?.id;
  const privateChat = m?.chat?.type === "private" && id === m.chat.id && Number.isSafeInteger(id) && id > 0 && !m.from.is_bot;
  if (!owner && privateChat && config.claim && m.text?.trim() === "/claim " + config.claim) {
    run("INSERT OR IGNORE INTO metadata(key,value) VALUES('owner',:id)", { ":id": JSON.stringify(id) });
    owner = await kv.get("owner");
    if (owner === id) {
      const created = run("INSERT OR IGNORE INTO accounts(id,enabled,modified) VALUES(:id,1,:now)",
        { ":id": id, ":now": now() });
      if (created.changes) {
        run("INSERT OR IGNORE INTO audit(id,account,event,created) VALUES('owner-bootstrap',:id,'owner_grant',:now)",
          { ":id": id, ":now": now() });
      }
      try { await call("deleteMessage", { chat_id: id, message_id: m.message_id }); } catch {}
      await api.sendMessage({ chat_id: id, text: "Владелец привязан. Заявки: /requests. Управление: /grant ID, /revoke ID, /log." });
      console.log("Владелец подтверждён.");
    }
    return;
  }
  if (!owner) return;
  const service = createService({ db, api, InputFile, kv, owner,
    license: (hwid, time) => makeLicense(hwid, time, seed, signBytes) });
  if (m) await service.onMessage(m);
  if (update.callback_query) await service.onCallback(update.callback_query);
}

async function runBot() {
  const account = await call("getMe");
  if (account.username?.toLowerCase() !== "activator_jarvis_bot") {
    console.error("Токен принадлежит другому боту.");
    process.exit(2);
  }
  const webhook = await call("getWebhookInfo");
  if (webhook.url) {
    console.error("У бота уже настроен webhook. Локальный режим не запускался.");
    process.exit(2);
  }
  console.log("Bot API подключён: @activator_jarvis_bot");
  let offset = await kv.get("offset") || 0;
  while (true) {
    try {
      const updates = await call("getUpdates", { offset, timeout: 25, allowed_updates: ["message", "callback_query"] });
      for (const update of updates) {
        try {
          await onUpdate(update);
        } catch {
          console.warn("Не удалось обработать одно обновление. Пользователь может повторить запрос.");
        }
        offset = Math.max(offset, update.update_id + 1);
        await kv.set("offset", offset);
      }
    } catch {
      console.warn("Ошибка опроса Telegram. Повтор через пять секунд.");
      await new Promise(resolve => setTimeout(resolve, 5000));
    }
  }
}

runBot().catch(() => {
  console.error("Bot API не ответил. Проверьте токен и соединение.");
  process.exit(1);
});

import { encode, parseRequest } from "./protocol.js";

const idOf = value => Number.isSafeInteger(value) && value > 0 ? value : null;

export function createService({ db, api, InputFile, kv, owner, license, now = () => Math.floor(Date.now() / 1000) }) {
  const send = (id, text) => api.sendMessage({ chat_id: id, text });
  const account = id => db.get("SELECT * FROM accounts WHERE id=:id", { ":id": id });
  const reset = id => db.get("SELECT * FROM resets WHERE id=:id", { ":id": id });

  async function audit(key, id, event, hwid = null) {
    await db.run("INSERT OR IGNORE INTO audit(id, account, event, created, hwid) VALUES(:key,:id,:event,:now,:hwid)",
      { ":key": key, ":id": id, ":event": event, ":now": now(), ":hwid": hwid });
  }

  async function sendLicense(id, hwid) {
    const file = new InputFile(license(hwid, now()), "JARVIS.jarvis-license", { type: "application/json" });
    await api.sendDocument({ chat_id: id, document: file, caption: "Лицензия на 30 дней. Импортируйте её в JARVIS." });
  }

  async function notifyOwner(row) {
    const report = {
      заявка: row.id, telegram_id: row.account, предыдущий_hwid: row.before,
      новый_hwid: row.after, имя_компьютера: row.host || "", windows: row.os || "",
      создана_utc: new Date(row.created * 1000).toISOString(),
    };
    await api.sendDocument({
      chat_id: owner,
      document: new InputFile(encode(JSON.stringify(report, null, 2)), "JARVIS-HWID-" + row.id + ".json",
        { type: "application/json" }),
      caption: `Запрос на сброс HWID от Telegram ID ${row.account}`,
      reply_markup: { inline_keyboard: [[
        { text: "Разрешить", callback_data: "approve:" + row.id },
        { text: "Отклонить", callback_data: "deny:" + row.id },
      ]] },
    });
    await db.run("UPDATE resets SET notified=1 WHERE id=:id", { ":id": row.id });
  }

  async function grant(admin, text, messageId) {
    const [, action, raw] = /^\/(grant|revoke) ([1-9][0-9]{0,15})$/.exec(text) || [];
    const id = idOf(Number(raw));
    if (!id) return false;
    await db.run(`INSERT INTO accounts(id, enabled, modified) VALUES(:id,:enabled,:now)
      ON CONFLICT(id) DO UPDATE SET enabled=excluded.enabled, modified=excluded.modified`,
      { ":id": id, ":enabled": action === "grant" ? 1 : 0, ":now": now() });
    await audit(`admin:${admin}:${messageId}`, id, action);
    await send(admin, action === "grant" ? `Доступ выдан ID ${id}.` : `Продление для ID ${id} отключено.`);
    return true;
  }

  async function onMessage(message) {
    const id = idOf(message.from?.id);
    if (!id || message.from.is_bot || message.chat?.type !== "private" || message.chat.id !== id) return;
    const text = (message.text || "").trim();
    if (id === owner && await grant(id, text, message.message_id)) return;
    if (id === owner && text === "/log") {
      const events = await db.all("SELECT account,event,created,hwid FROM audit ORDER BY created DESC,id DESC LIMIT 100");
      await api.sendDocument({
        chat_id: owner,
        document: new InputFile(encode(JSON.stringify(events, null, 2)), "JARVIS-audit.json", { type: "application/json" }),
        caption: "Последние 100 событий активации и сброса.",
      });
      return;
    }
    if (/^\/report(?:\s|$)/.test(text)) {
      const body = text.slice("/report".length).trim();
      const description = body.split("\n")[0].trim();
      if (!description || description === "Опишите проблему здесь" || body.length > 3500) {
        await send(id, "Замените «Опишите проблему здесь» своим описанием и отправьте отчёт ещё раз.");
        return;
      }
      const key = "report/" + id;
      const previous = await kv.get(key);
      if (previous && now() - previous < 60) {
        await send(id, "Подождите минуту перед отправкой следующего отчёта.");
        return;
      }
      await api.sendDocument({
        chat_id: owner,
        document: new InputFile(encode(body), "JARVIS-report-" + id + "-" + message.message_id + ".txt",
          { type: "text/plain" }),
        caption: `Отчёт об ошибке JARVIS от Telegram ID ${id}`,
      });
      await kv.set(key, now(), { ttl: 60 });
      await send(id, "Отчёт отправлен владельцу JARVIS.");
      return;
    }
    if (text === "/start" || text === "/id") {
      await send(id, `Ваш ID: ${id}. После выдачи доступа отправьте файл .jarvis-request из JARVIS. Для переноса на другой ПК используйте /reset. Имя ПК и версия Windows передаются, только если включены при экспорте.`
        + (id === owner ? "\nКоманды владельца: /grant ID, /revoke ID, /log." : ""));
      return;
    }
    if (text === "/reset" || /^сбросить (?:хвид|hwid|вид)$/i.test(text)) {
      if (!(await account(id))?.enabled) {
        await send(id, "Сначала получите доступ у издателя.");
        return;
      }
      await kv.set("reset/" + id, true, { ttl: 1800 });
      await send(id, "Отправьте файл .jarvis-request, созданный на новом ПК. Владелец получит заявку с новым HWID и указанными вами сведениями.");
      return;
    }
    if (!message.document) {
      await send(id, "Отправьте файл .jarvis-request или напишите /reset.");
      return;
    }

    const current = await account(id);
    if (!current?.enabled) {
      await send(id, `Доступ пока не выдан. Сообщите издателю свой Telegram ID: ${id}.`);
      return;
    }
    const doc = message.document;
    if (!doc.file_name?.toLowerCase().endsWith(".jarvis-request") || !(doc.file_size > 0 && doc.file_size <= 8192)) {
      await send(id, "Нужен файл .jarvis-request размером до 8 КБ, созданный в JARVIS.");
      return;
    }
    let request;
    try {
      request = parseRequest(await api.getFileContent(doc.file_id));
    } catch {
      await send(id, "Не удалось прочитать запрос. Создайте его в JARVIS и отправьте снова.");
      return;
    }

    // A single conditional update serializes first activation and subsequent renewal.
    const bound = await db.run(`UPDATE accounts SET hwid=:hwid, modified=:now
      WHERE id=:id AND enabled=1 AND (hwid IS NULL OR hwid=:hwid)`,
      { ":id": id, ":hwid": request.hwid, ":now": now() });
    if (bound.rowsAffected === 1) {
      await audit(`issue:${id}:${message.message_id}`, id, "issue", request.hwid);
      await sendLicense(id, request.hwid);
      return;
    }

    if (!(await kv.get("reset/" + id)) && message.caption?.trim() !== "/reset") {
      await send(id, "У вас уже привязан другой ПК. Напишите /reset и отправьте новый запрос.");
      return;
    }
    const fresh = await account(id);
    if (!fresh?.enabled || !fresh.hwid) {
      await send(id, "Привязка изменилась. Отправьте запрос ещё раз.");
      return;
    }
    const existing = await db.get(`SELECT * FROM resets WHERE account=:id AND before=:before AND
      after=:after AND status IN ('pending','processing') ORDER BY created DESC LIMIT 1`,
      { ":id": id, ":before": fresh.hwid, ":after": request.hwid });
    const key = existing?.id || `${id}-${message.message_id}`;
    if (!existing) {
      await db.run(`INSERT OR IGNORE INTO resets(id,account,before,after,host,os,created)
        VALUES(:key,:id,:before,:after,:host,:os,:now)`,
        { ":key": key, ":id": id, ":before": fresh.hwid, ":after": request.hwid,
          ":host": request.host, ":os": request.os, ":now": now() });
      await audit("reset:" + key, id, "reset_requested", request.hwid);
    }
    const row = await reset(key);
    if (!row.notified && row.status === "pending") await notifyOwner(row);
    await send(id, `Заявка ${key} сохранена. Дождитесь решения владельца.`);
  }

  async function onCallback(query) {
    if (query.from?.id !== owner || query.from?.is_bot || query.message?.chat?.type !== "private"
        || query.message.chat.id !== owner) {
      await api.answerCallbackQuery({ callback_query_id: query.id, text: "Доступно владельцу." });
      return;
    }
    const [, choice, key] = /^(approve|deny):(\d{1,16}-\d{1,16})$/.exec(query.data || "") || [];
    const row = key && await reset(key);
    if (!row) {
      await api.answerCallbackQuery({ callback_query_id: query.id, text: "Заявка отсутствует." });
      return;
    }
    await api.answerCallbackQuery({ callback_query_id: query.id });
    if (choice === "deny") {
      const denied = await db.run("UPDATE resets SET status='denied' WHERE id=:id AND status='pending'", { ":id": key });
      if (denied.rowsAffected) {
        await audit("decision:" + key, row.account, "reset_denied", row.after);
        await send(row.account, `Сброс HWID по заявке ${key} отклонён.`);
      }
      return;
    }
    const started = await db.run("UPDATE resets SET status='processing' WHERE id=:id AND status='pending'", { ":id": key });
    const decision = started.rowsAffected ? "processing" : (await reset(key)).status;
    if (!["processing", "approved"].includes(decision)) return;
    const swapped = await db.run(`UPDATE accounts SET hwid=:after, last_reset=:key, modified=:now
      WHERE id=:id AND enabled=1 AND hwid=:before
      AND EXISTS(SELECT 1 FROM resets WHERE id=:key AND status='processing')`,
      { ":id": row.account, ":before": row.before, ":after": row.after, ":key": key, ":now": now() });
    const current = await account(row.account);
    if (!swapped.rowsAffected && (!current?.enabled || current.hwid !== row.after || current.last_reset !== key)) {
      await db.run("UPDATE resets SET status='stale' WHERE id=:id AND status='processing'", { ":id": key });
      await send(owner, "Заявка устарела: привязка или доступ уже изменились.");
      return;
    }
    await db.run("UPDATE resets SET status='approved' WHERE id=:id AND status='processing'", { ":id": key });
    await audit("decision:" + key, row.account, "reset_approved", row.after);
    await sendLicense(row.account, row.after);
    await send(owner, `Сброс HWID подтверждён. Заявка ${key}.`);
  }

  return { onMessage, onCallback };
}

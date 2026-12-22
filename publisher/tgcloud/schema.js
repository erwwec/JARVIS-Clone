import { integer, table, text } from "sdk/db";

export const accounts = table("accounts", {
  id: integer("id").primaryKey(),
  enabled: integer("enabled").notNull().default(1),
  hwid: text("hwid"),
  lastReset: text("last_reset"),
  modified: integer("modified").notNull(),
});

export const resets = table("resets", {
  id: text("id").primaryKey(),
  account: integer("account").notNull(),
  before: text("before").notNull(),
  after: text("after").notNull(),
  host: text("host"),
  os: text("os"),
  created: integer("created").notNull(),
  status: text("status").notNull().default("pending"),
  notified: integer("notified").notNull().default(0),
});

export const audit = table("audit", {
  id: text("id").primaryKey(),
  account: integer("account").notNull(),
  event: text("event").notNull(),
  created: integer("created").notNull(),
  hwid: text("hwid"),
});

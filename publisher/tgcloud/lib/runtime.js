import { db, api, InputFile, kv } from "sdk";
import { owner, seed } from "./installation.js";
import { makeLicense } from "./protocol.js";
import { signBytes } from "./ed25519.bundle.js";
import { createService } from "./service.js";

export const service = createService({
  db, api, InputFile, kv, owner,
  license: (hwid, now) => makeLicense(hwid, now, seed, signBytes),
});

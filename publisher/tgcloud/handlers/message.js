import { service } from "../lib/runtime.js";

export default async function (message) {
  await service.onMessage(message);
}

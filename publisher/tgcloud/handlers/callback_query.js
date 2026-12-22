import { service } from "../lib/runtime.js";

export default async function (query) {
  await service.onCallback(query);
}

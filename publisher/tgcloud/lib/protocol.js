const alphabet = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
export const PRODUCT = "JARVIS-Windows";
const hwidPattern = /^[0-9a-f]{64}$/;

export function encode(text) {
  const encoded = encodeURIComponent(text);
  const bytes = [];
  for (let i = 0; i < encoded.length; i++) {
    if (encoded[i] === "%") {
      bytes.push(Number.parseInt(encoded.slice(i + 1, i + 3), 16));
      i += 2;
    } else {
      bytes.push(encoded.charCodeAt(i));
    }
  }
  return Uint8Array.from(bytes);
}

function base64(bytes) {
  let text = "";
  for (let i = 0; i < bytes.length; i += 3) {
    const a = bytes[i], b = bytes[i + 1] ?? 0, c = bytes[i + 2] ?? 0;
    text += alphabet[a >> 2] + alphabet[((a & 3) << 4) | (b >> 4)];
    text += i + 1 < bytes.length ? alphabet[((b & 15) << 2) | (c >> 6)] : "=";
    text += i + 2 < bytes.length ? alphabet[c & 63] : "=";
  }
  return text;
}

export function parseRequest(bytes) {
  if (!bytes.length || bytes.length > 8192) throw new Error("request size");
  const json = decodeURIComponent(Array.from(bytes, b => "%" + b.toString(16).padStart(2, "0")).join(""));
  const request = JSON.parse(json);
  if (request.v !== 1 || request.product !== PRODUCT || request.purpose !== "request"
      || typeof request.hwid !== "string" || !hwidPattern.test(request.hwid)) {
    throw new Error("request format");
  }
  const label = value => typeof value === "string"
    ? Array.from(value).slice(0, 80).join("").replace(/[\u0000-\u001f\u007f\u202a-\u202e]/g, "")
    : "";
  return { hwid: request.hwid, host: label(request.host), os: label(request.os) };
}

export function makeLicense(hwid, now, seed, signBytes, days = 30) {
  if (!hwidPattern.test(hwid)) throw new Error("invalid HWID");
  const payload = JSON.stringify({
    product: PRODUCT, v: 1, purpose: "license", hwid, iat: now, exp: now + days * 86400,
  });
  return encode(JSON.stringify({ payload, signature: base64(signBytes(encode(payload), seed)) }));
}

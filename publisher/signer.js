import { etc, sign } from "@noble/ed25519";
import { sha512 } from "@noble/hashes/sha512";

etc.sha512Sync = (...parts) => sha512(etc.concatBytes(...parts));
export const signBytes = (bytes, seedHex) => sign(bytes, etc.hexToBytes(seedHex));

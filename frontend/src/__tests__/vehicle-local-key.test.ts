import { TextEncoder } from "util";
Object.assign(globalThis, { TextEncoder });
import {
  serializeVehicleLookupFile as encode,
  readVehicleLookupFile as decode,
} from "@/lib/vehicle-local-key";
const actor = "11111111-1111-4111-8111-111111111111",
  key = "abcdefab-cdef-4abc-8abc-abcdefabcdef";
it("keeps only the canonical minimal identity, compatible with v1 key files", () => {
  const raw = encode(actor.toUpperCase(), key.toUpperCase()).contents;
  expect(decode(raw, actor)).toBe(key);
  expect(JSON.parse(raw)).toEqual({
    schema: "delivery360.vehicle-creation-key",
    version: 1,
    actor_id: actor,
    request_key: key,
  });
});
it.each([
  "null",
  "[]",
  "{broken",
  "x".repeat(4097),
  "",
  '{"schema":"a","schema":"b"}',
  JSON.stringify({
    schema: "delivery360.vehicle-creation-key",
    version: 1,
    actor_id: actor,
    request_key: key,
    notes: "private",
  }),
])("rejects malformed, oversized, duplicate or expanded input", (raw) =>
  expect(() => decode(raw, actor)).toThrow(),
);
it("rejects a key belonging to another account", () =>
  expect(() => decode(encode(actor, key).contents, key)).toThrow());
it("does not manufacture an identity from invalid UUIDs", () => {
  expect(() => encode(actor, "bad")).toThrow();
  expect(() => encode("bad", key)).toThrow();
});

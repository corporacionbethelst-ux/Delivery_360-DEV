import { CREATION_LOOKUP_FILE_LIMIT, serializeCreationLookupFile, readCreationLookupFile, downloadCreationLookupFile } from "@/lib/order-creation-lookup-file";
const actor = "11111111-1111-4111-8111-111111111111", key = "abcdefab-cdef-4abc-8abc-abcdefabcdef", other = "123e4567-e89b-42d3-a456-426614174000";
const value = () => ({ format: "delivery360.order-creation-lookup", version: 1, actor_id: actor, request_key: key });
it("roundtrips only the account and key, with no receipt or payload", () => {
  const f = serializeCreationLookupFile(actor, key); expect(JSON.parse(f.contents)).toEqual(value());
  expect(f.filename).toBe(`delivery360-clave-creacion-${key}.json`); expect(f.contents.endsWith("\n")).toBe(true);
  expect(readCreationLookupFile(f.contents, actor)).toBe(key); expect(CREATION_LOOKUP_FILE_LIMIT).toBe(4096);
});
it("canonicalizes the lookup UUID without changing its identity", () => {
  expect(readCreationLookupFile(JSON.stringify({ ...value(), request_key: key.toUpperCase() }), actor)).toBe(key);
  expect(serializeCreationLookupFile(actor, key.toUpperCase())).toEqual(serializeCreationLookupFile(actor, key));
});
it.each([
  ["format", "delivery360.order-creation-receipt"], ["format", "delivery360.zone-deletion-recovery"], ["version", 2],
  ["actor_id", other], ["request_key", "../private"], ["request_key", null], ["request_key", 12],
  ["nonce", key], ["access_token", "private"], ["order_id", other], ["payload", {}], ["__proto__", {}],
])("rejects changed or extra %s without treating it as a receipt or creation request", (field, data) => {
  expect(() => readCreationLookupFile(JSON.stringify({ ...value(), [field]: data }), actor)).toThrow("no verificable");
});
it.each(["actor_id", "request_key", "format", "version"])("rejects missing %s", field => {
  const v = value() as Record<string, unknown>; delete v[field]; expect(() => readCreationLookupFile(JSON.stringify(v), actor)).toThrow();
});
it.each(["", "{private", "null", "[]", '"key"', " ".repeat(4097)])("rejects invalid or unbounded text %p", text => {
  expect(() => readCreationLookupFile(text, actor)).toThrow("no verificable");
});
it("does not invent a server request key from a legacy local nonce", () => {
  expect(() => readCreationLookupFile(JSON.stringify({ version: 1, owner: actor, nonce: key }), actor)).toThrow();
});
it.each([["bad", key], [actor, "bad"], [actor, key + "x"]])("rejects invalid export identity %s %s", (owner, requestKey) => {
  expect(() => serializeCreationLookupFile(owner, requestKey)).toThrow();
});
it("requires the original account at import", () => {
  expect(() => readCreationLookupFile(serializeCreationLookupFile(actor, key).contents, other)).toThrow();
});
describe("browser download", () => {
  let click: jest.SpyInstance;
  beforeEach(() => { jest.useFakeTimers(); URL.createObjectURL = jest.fn(() => "blob:210"); URL.revokeObjectURL = jest.fn(); click = jest.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {}); sessionStorage.setItem("pending", "unchanged"); });
  afterEach(() => { jest.runOnlyPendingTimers(); jest.useRealTimers(); click.mockRestore(); sessionStorage.clear(); });
  it("downloads one JSON file, removes the anchor, revokes the URL and leaves storage alone", () => {
    downloadCreationLookupFile(actor, key); expect(click).toHaveBeenCalledTimes(1); expect(URL.createObjectURL).toHaveBeenCalledTimes(1);
    expect((URL.createObjectURL as jest.Mock).mock.calls[0][0].type).toBe("application/json"); const a = click.mock.instances[0] as HTMLAnchorElement;
    expect(a.download).toBe(`delivery360-clave-creacion-${key}.json`); expect(document.body.contains(a)).toBe(false);
    jest.runOnlyPendingTimers(); expect(URL.revokeObjectURL).toHaveBeenCalledWith("blob:210"); expect(sessionStorage.getItem("pending")).toBe("unchanged");
  });
  it("frees allocated resources when click fails", () => {
    click.mockImplementation(() => { throw Error("private"); }); expect(() => downloadCreationLookupFile(actor, key)).toThrow();
    expect(document.querySelector('a[download]')).toBeNull(); jest.runOnlyPendingTimers(); expect(URL.revokeObjectURL).toHaveBeenCalledWith("blob:210");
  });
  it("rejects invalid data before allocating a blob", () => {
    expect(() => downloadCreationLookupFile(actor, "bad")).toThrow(); expect(URL.createObjectURL).not.toHaveBeenCalled(); expect(click).not.toHaveBeenCalled();
  });
});

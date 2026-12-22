import { serializeZoneReceiptExport, downloadZoneReceiptExport } from "@/lib/zone-receipt-export";
import { importZoneDeletionRecovery } from "@/lib/zone-deletion-journal";
const actor = "11111111-1111-4111-8111-111111111111";
const zone = "123e4567-e89b-42d3-a456-426614174000";
const key = "11111111-1111-4111-8111-111111111120";
const expected = { actorId: actor, requestKey: key, zoneId: zone, metadataRevision: "a".repeat(64) };
const receipt = () => ({ version: 1, actor_id: actor, request_key: key, zone_id: zone,
  metadata_revision: "a".repeat(64), created_at: "2026-12-21T00:00:00.123456Z",
  result: { id: zone, message: "Zona eliminada exitosamente", metadata_revision: "a".repeat(64) } });
it("exports only the complete receipt with an explicit distinct format and stable filename", () => {
  const value = receipt(); const before = JSON.stringify(value);
  const file = serializeZoneReceiptExport(value, expected);
  expect(JSON.parse(file.contents)).toEqual({ format: "delivery360.zone-deletion-receipt", version: 1, receipt: value });
  expect(file.filename).toBe(`delivery360-comprobante-zona-${key}.json`);
  expect(file.contents.endsWith("\n")).toBe(true);
  expect(JSON.stringify(value)).toBe(before);
});
it("cannot be imported as a pending recovery request or reserve another deletion", () => {
  sessionStorage.clear();
  const file = serializeZoneReceiptExport(receipt(), expected);
  expect(() => importZoneDeletionRecovery(file.contents, actor)).toThrow();
  expect(sessionStorage.length).toBe(0);
});
it.each([
  ["actor_id", zone], ["request_key", zone], ["zone_id", actor],
  ["metadata_revision", "b".repeat(64)], ["version", 2],
  ["created_at", "2026-02-30T00:00:00Z"], ["created_at", "2026-01-01"],
  ["created_at", "2026-12-21T00:00:00+00:00"], ["result", null],
  ["access_token", "private"], ["request_key", "../../file"],
])("rejects altered or extra %s before export", (field, value) => {
  expect(() => serializeZoneReceiptExport({ ...receipt(), [field as string]: value }, expected)).toThrow("no confirmado");
});
it.each(["id", "message", "metadata_revision", "password"])("rejects a changed result %s", field => {
  const r = receipt(); expect(() => serializeZoneReceiptExport({ ...r, result: { ...r.result, [field]: "private" } }, expected)).toThrow();
});
it.each([null, [], {}, "receipt"])("rejects a non-receipt %p", value => {
  expect(() => serializeZoneReceiptExport(value, expected)).toThrow();
});
it.each(["actorId", "requestKey", "zoneId", "metadataRevision"])("binds the expected %s", field => {
  expect(() => serializeZoneReceiptExport(receipt(), { ...expected, [field]: field === "metadataRevision" ? "b".repeat(64) : zone === expected[field as keyof typeof expected] ? actor : zone })).toThrow();
});
describe("explicit browser download", () => {
  let click: jest.SpyInstance;
  beforeEach(() => { jest.useFakeTimers(); URL.createObjectURL = jest.fn(() => "blob:207"); URL.revokeObjectURL = jest.fn(); click = jest.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {}); });
  afterEach(() => { jest.runOnlyPendingTimers(); jest.useRealTimers(); click.mockRestore(); });
  it("creates one JSON blob, clicks one safe download and removes/revokes its resources", () => {
    downloadZoneReceiptExport(receipt(), expected);
    expect(URL.createObjectURL).toHaveBeenCalledTimes(1);
    const blob = (URL.createObjectURL as jest.Mock).mock.calls[0][0]; expect(blob.type).toBe("application/json");
    expect(click).toHaveBeenCalledTimes(1); const anchor = click.mock.instances[0] as HTMLAnchorElement;
    expect(anchor.download).toBe(`delivery360-comprobante-zona-${key}.json`);
    expect(document.body.contains(anchor)).toBe(false);
    jest.runOnlyPendingTimers(); expect(URL.revokeObjectURL).toHaveBeenCalledWith("blob:207");
  });
  it("cleans up even when browser click fails", () => {
    click.mockImplementation(() => { throw new Error("private"); });
    expect(() => downloadZoneReceiptExport(receipt(), expected)).toThrow();
    expect(document.querySelector('a[download]')).toBeNull(); jest.runOnlyPendingTimers();
    expect(URL.revokeObjectURL).toHaveBeenCalledWith("blob:207");
  });
  it("rejects unverified data before allocating a blob or clicking", () => {
    expect(() => downloadZoneReceiptExport({}, expected)).toThrow();
    expect(URL.createObjectURL).not.toHaveBeenCalled(); expect(click).not.toHaveBeenCalled();
  });
});

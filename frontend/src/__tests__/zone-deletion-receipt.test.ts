import { api } from "@/lib/api";
import { readZoneDeletionReceipt } from "@/lib/zone-deletion-receipt";
import { zoneService } from "@/services/zone.service";
jest.mock("@/lib/api", () => ({
  api: { get: jest.fn(), post: jest.fn(), delete: jest.fn() },
}));
const actorId = "11111111-1111-4111-8111-111111111111";
const zoneId = "11111111-1111-4111-8111-111111111109";
const requestKey = "11111111-1111-4111-8111-111111111120";
const metadataRevision = "a".repeat(64);
const expected = { actorId, zoneId, requestKey, metadataRevision };
const receipt = () => ({
  version: 1,
  request_key: requestKey,
  actor_id: actorId,
  zone_id: zoneId,
  metadata_revision: metadataRevision,
  created_at: "2026-12-21T00:00:00.123456Z",
  result: {
    id: zoneId,
    message: "Zona eliminada exitosamente",
    metadata_revision: metadataRevision,
  },
});
beforeEach(() => jest.resetAllMocks());
it("accepts the complete receipt and binds all request identities", () => {
  expect(readZoneDeletionReceipt(receipt(), expected)).toEqual(receipt());
});
it.each([
  { version: 2 },
  { request_key: zoneId },
  { actor_id: zoneId },
  { zone_id: actorId },
  { metadata_revision: "b".repeat(64) },
  { metadata_revision: "A".repeat(64) },
  { created_at: "2026-02-30T00:00:00Z" },
  { created_at: "0000-01-01T00:00:00Z" },
  { created_at: "2026-12-21T00:00:00+00:00" },
  { extra: true },
  { result: [] },
  { result: { ...receipt().result, id: actorId } },
  { result: { ...receipt().result, metadata_revision: "b".repeat(64) } },
  { result: { ...receipt().result, message: "OK" } },
  { result: { ...receipt().result, extra: true } },
])("rejects forged or malformed confirmation %j", (change) => {
  expect(() =>
    readZoneDeletionReceipt({ ...receipt(), ...change }, expected),
  ).toThrow("Comprobante");
});
it.each([null, [], "receipt", { version: 1 }])(
  "rejects incomplete values %j",
  (value) => {
    expect(() => readZoneDeletionReceipt(value, expected)).toThrow();
  },
);
it("sends one explicit POST with the original key and quoted revision", async () => {
  jest.mocked(api.post).mockResolvedValue(receipt());
  expect(
    await zoneService.deleteWithReceipt(
      zoneId,
      metadataRevision,
      requestKey,
      actorId,
    ),
  ).toEqual(receipt());
  expect(api.post).toHaveBeenCalledTimes(1);
  expect(api.post).toHaveBeenCalledWith(
    `/zones/${zoneId}/deletion-requests/${requestKey}`,
    undefined,
    { headers: { "If-Match": `"${metadataRevision}"` } },
  );
  expect(api.delete).not.toHaveBeenCalled();
});
it.each([401, 404, 409, 500])(
  "does not fall back or retry on HTTP %s",
  async (status) => {
    jest.mocked(api.post).mockRejectedValue({ response: { status } });
    await expect(
      zoneService.deleteWithReceipt(
        zoneId,
        metadataRevision,
        requestKey,
        actorId,
      ),
    ).rejects.toThrow();
    expect(api.post).toHaveBeenCalledTimes(1);
    expect(api.get).not.toHaveBeenCalled();
    expect(api.delete).not.toHaveBeenCalled();
  },
);
it("lookup sends only a GET without caller-supplied actor identity", async () => {
  jest.mocked(api.get).mockResolvedValue(receipt());
  expect(await zoneService.getDeletionReceipt(requestKey, actorId)).toEqual(
    receipt(),
  );
  expect(api.get).toHaveBeenCalledWith(
    `/zones/deletion-requests/${requestKey}`,
  );
  expect(api.post).not.toHaveBeenCalled();
  expect(api.delete).not.toHaveBeenCalled();
});
it("a receipt belonging to another actor never confirms the request", async () => {
  jest.mocked(api.get).mockResolvedValue({ ...receipt(), actor_id: zoneId });
  await expect(
    zoneService.getDeletionReceipt(requestKey, actorId),
  ).rejects.toThrow();
});
it("rejects invalid request identity or revision before any network mutation", async () => {
  for (const args of [
    ["invalid", metadataRevision, requestKey, actorId],
    [zoneId, "stale", requestKey, actorId],
    [zoneId, metadataRevision, "invalid", actorId],
    [zoneId, metadataRevision, requestKey, "invalid"],
  ]) {
    await expect(
      zoneService.deleteWithReceipt(
        ...(args as [string, string, string, string]),
      ),
    ).rejects.toThrow();
  }
  await expect(
    zoneService.getDeletionReceipt("invalid", actorId),
  ).rejects.toThrow();
  expect(api.post).not.toHaveBeenCalled();
  expect(api.get).not.toHaveBeenCalled();
  expect(api.delete).not.toHaveBeenCalled();
});

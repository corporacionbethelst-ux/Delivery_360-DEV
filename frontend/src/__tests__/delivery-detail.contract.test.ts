import { checkedDeliveryDetail, deliveryDate } from "@/lib/delivery-detail";
import { readDeliveryDetail } from "@/services/delivery-detail.service";
import { deliveryService } from "@/services/delivery.service";
import { deliveryRow } from "../../test-fixtures/delivery-catalog";
import { clearStoredTokens, storeTokens } from "@/lib/auth-session";
jest.mock("@/services/delivery.service", () => ({
  deliveryService: { getById: jest.fn() },
}));
const get = jest.mocked(deliveryService.getById);
beforeEach(() => {
  jest.resetAllMocks();
  storeTokens({ access_token: "a", refresh_token: "ra" });
});
afterEach(() => clearStoredTokens());
it("keeps zero/false/absent distinct, normalizes UTC and never consumes compatibility money or nested order", () => {
  const r = checkedDeliveryDetail(
    {
      ...deliveryRow(),
      current_latitude: 0,
      current_longitude: 0,
      last_location_update: "2026-11-07T10:00:00",
      total_amount: 999,
      order: { total: 888, customer_name: "Wrong" },
      deliveryAddress: "Alias",
    },
    "delivery-1",
  );
  expect(r).toMatchObject({
    position: { lat: 0, lng: 0 },
    minutes: 0,
    sla: false,
    destination: null,
    customer: "José Cliente",
    started: "2026-11-07T10:00:00Z",
  });
  expect(JSON.stringify(r)).not.toMatch(/999|888|Wrong|Alias/);
  expect(deliveryDate(r.started)).toContain("06:00");
});
it.each([
  { current_latitude: 91, current_longitude: 0 },
  { current_latitude: 0, current_longitude: 181 },
  { current_latitude: 0 },
  { current_latitude: "0", current_longitude: 0 },
  { current_latitude: NaN, current_longitude: 0 },
])("withholds incomplete or invalid coordinates %j", (p) => {
  expect(
    checkedDeliveryDetail({ ...deliveryRow(), ...p }, "delivery-1").position,
  ).toBeNull();
});
it.each([
  { id: "other" },
  { order_id: null },
  { rider: { id: "wrong" } },
  { customer_name: {} },
  { sla_compliant: "false" },
  { total_time: -1 },
  { pickup_address: {} },
])("rejects contradictory or malformed canonical data %j", (p) => {
  expect(() =>
    checkedDeliveryDetail({ ...deliveryRow(), ...p }, "delivery-1"),
  ).toThrow();
});
it("keeps unknown and absent status explicit", () => {
  expect(
    checkedDeliveryDetail(deliveryRow(1, { status: "FUTURE" }), "delivery-1")
      .status,
  ).toBe("FUTURE");
  expect(
    checkedDeliveryDetail(deliveryRow(1, { status: null }), "delivery-1")
      .status,
  ).toBeNull();
});
it("reads once with identity validation", async () => {
  get.mockResolvedValue(deliveryRow() as never);
  await expect(readDeliveryDetail("delivery-1")).resolves.toMatchObject({
    id: "delivery-1",
  });
  expect(get).toHaveBeenCalledTimes(1);
});
it.each(["", " ", null])(
  "rejects invalid input before HTTP %j",
  async (value) => {
    await expect(readDeliveryDetail(value as string)).rejects.toThrow();
    expect(get).not.toHaveBeenCalled();
  },
);
it.each(["resolve", "reject"])(
  "discards late private %s after credentials change",
  async (mode) => {
    let resolve!: (x: any) => void, reject!: (e: Error) => void;
    get.mockReturnValue(
      new Promise((a, b) => {
        resolve = a;
        reject = b;
      }),
    );
    const p = readDeliveryDetail("delivery-1");
    clearStoredTokens();
    if (mode === "resolve") resolve(deliveryRow());
    else reject(new Error("private server detail"));
    await expect(p).rejects.toThrow(/sesión|session/i);
  },
);
it.each([
  "2026-02-30T10:00:00",
  "2026-11-07T24:00:00",
  "bad",
  "2026-13-07T10:00:00",
])("does not invent an instant for invalid calendar %s", (value) => {
  const r = checkedDeliveryDetail(
    deliveryRow(1, {
      started_at: value,
      completed_at: value,
      last_location_update: value,
    }),
    "delivery-1",
  );
  expect(r.started).toBeNull();
  expect(r.completed).toBeNull();
  expect(r.positionAt).toBeNull();
  expect(deliveryDate(r.started)).toBe("Fecha no informada");
});

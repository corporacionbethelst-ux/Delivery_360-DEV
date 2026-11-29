import {
  coordinates,
  mayAssign,
  mayAutoAssign,
  readAssignmentIntent,
  saveAssignmentIntent,
  clearAssignmentIntent,
  assignmentRaw,
  type AssignmentIntent,
} from "@/lib/manager-order-assignment";
import { checkedOperatorOrder } from "@/lib/operator-order-detail";
const row = (change: Record<string, unknown> = {}) =>
  checkedOperatorOrder(
    {
      id: "o",
      status: "PENDIENTE",
      assigned_rider_id: null,
      pickup_lat: 0,
      pickup_lng: 0,
      ...change,
    },
    "o",
  );
const intent = (change: Partial<AssignmentIntent> = {}): AssignmentIntent => ({
  version: 1,
  owner: "owner",
  order: "o",
  key: "key",
  mode: "manual",
  rider: "r",
  ...change,
});
beforeEach(() => sessionStorage.clear());
afterEach(() => jest.restoreAllMocks());
it("allows first assignment and valid zero GPS, without accepting incomplete coordinates", () => {
  expect(mayAssign(row())).toBe(true);
  expect(mayAutoAssign(row())).toBe(true);
  expect(mayAutoAssign(row({ pickup_lng: null }))).toBe(false);
  expect(coordinates(0, 0)).toEqual({ lat: 0, lng: 0 });
});
it.each([
  "ENTREGADO",
  "FALLIDO",
  "CANCELADO",
  "EN_RUTA",
  "RECOLECTADO",
  "EN_RECOLECCION",
  "UNKNOWN",
])("blocks assignment in %s", (status) => {
  expect(mayAssign(row({ status }))).toBe(false);
});
it("reassignment requires the original initiated delivery and matching rider", () => {
  const value = row({
    status: "ASIGNADO",
    assigned_rider_id: "r",
    assigned_rider: { id: "r" },
    delivery: { id: "d", order_id: "o", rider_id: "r", status: "INICIADA" },
  });
  expect(mayAssign(value)).toBe(true);
  expect(mayAutoAssign(value)).toBe(false);
  expect(
    mayAssign({
      ...value,
      priceOrder: {
        ...value.priceOrder,
        delivery: { ...value.priceOrder.delivery!, status: "EN_ROUTE" },
      },
    }),
  ).toBe(false);
});
it.each([
  [91, 0],
  [0, -181],
  [null, 0],
  ["0", 0],
  [NaN, 0],
  [0, undefined],
])("rejects invalid coordinate pair %j %j", (lat, lng) => {
  expect(coordinates(lat, lng)).toBeNull();
});
it("retains the same marker, binds actor/order and will not overwrite or expire it", () => {
  const raw = saveAssignmentIntent(intent());
  expect(readAssignmentIntent("owner", "o")).toEqual({ raw, intent: intent() });
  expect(() => saveAssignmentIntent(intent({ key: "other" }))).toThrow();
  expect(readAssignmentIntent("other", "o").intent).toBeNull();
  expect(readAssignmentIntent("owner", "other").intent).toBeNull();
  clearAssignmentIntent("owner", "o", raw);
  expect(assignmentRaw("owner", "o")).toBeNull();
});
it("does not delete a substituted marker", () => {
  const raw = saveAssignmentIntent(intent());
  sessionStorage.setItem(
    "delivery360-manager-assignment-v1:owner:o",
    JSON.stringify(intent({ key: "new" })),
  );
  expect(() => clearAssignmentIntent("owner", "o", raw)).toThrow();
  expect(readAssignmentIntent("owner", "o").intent?.key).toBe("new");
});
it.each([
  "garbage",
  "null",
  "{}",
  JSON.stringify(intent({ owner: "foreign" })),
  JSON.stringify(intent({ mode: "auto", rider: "r" })),
])("rejects unverifiable reminders %s", (raw) => {
  sessionStorage.setItem("delivery360-manager-assignment-v1:owner:o", raw);
  expect(() => readAssignmentIntent("owner", "o")).toThrow();
});
it("fails before a marker can be treated as durable when storage is unavailable", () => {
  jest.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
    throw Error("quota");
  });
  expect(() => saveAssignmentIntent(intent())).toThrow();
  expect(assignmentRaw("owner", "o")).toBeNull();
});
it("uses the verified delivery rider when the order omitted both rider aliases", () => {
  expect(
    checkedOperatorOrder(
      { id: "o", delivery: { id: "d", order_id: "o", rider_id: "r" } },
      "o",
    ).riderId,
  ).toBe("r");
});

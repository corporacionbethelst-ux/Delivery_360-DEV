import {
  checkedOperatorOrder,
  orderInstant,
  orderPhase,
} from "@/lib/operator-order-detail";
import { readOperatorOrder } from "@/services/operator-order-detail.service";
import { orderService } from "@/services/order.service";
import { clearStoredTokens, storeTokens } from "@/lib/auth-session";
jest.mock("@/services/order.service", () => ({
  orderService: { getById: jest.fn() },
}));
const row = () => ({
  id: "a",
  status: "ASIGNADO",
  assigned_rider_id: "r",
  assigned_rider: { id: "r", full_name: "Rider" },
  delivery: { id: "d", order_id: "a", rider_id: "r" },
  created_at: "2026-11-29T02:00:00",
});
beforeEach(() => {
  jest.resetAllMocks();
  storeTokens({ access_token: "a", refresh_token: "ra" });
});
afterEach(() => clearStoredTokens());
it("normalizes UTC and verifies canonical assignment and delivery identity", () => {
  expect(checkedOperatorOrder(row(), "a")).toMatchObject({
    riderId: "r",
    riderName: "Rider",
    deliveryId: "d",
    created: "2026-11-29T02:00:00Z",
  });
});
it.each([
  { id: "b" },
  { assigned_rider_id: "other" },
  { rider: { id: "other" } },
  { delivery: { id: "d", order_id: "wrong" } },
  { customer_name: {} },
  { assigned_rider: { full_name: "No ID" } },
])("rejects conflicting evidence %j", (change) => {
  expect(() => checkedOperatorOrder({ ...row(), ...change }, "a")).toThrow();
});
it.each(["2026-02-30T12:00:00", "2026-11-29T24:00:00", "invalid", null])(
  "does not invent dates %j",
  (value) => {
    expect(orderInstant(value)).toBeNull();
  },
);
it.each(["ASIGNADO", "EN_RECOLECCION", "RECOLECTADO", "EN_RUTA"])(
  "classifies the current operating state %s",
  (status) => {
    expect(orderPhase(status)).toContain("proceso operativo");
  },
);
it.each(["ENTREGADO", "FALLIDO", "CANCELADO"])(
  "classifies actual terminal %s",
  (status) => {
    expect(orderPhase(status)).toContain("terminal");
  },
);
it("does not label unknown state final and preserves missing rider name", () => {
  expect(orderPhase("FUTURE")).toBe("Estado por revisar.");
  expect(
    checkedOperatorOrder({ ...row(), assigned_rider: null }, "a"),
  ).toMatchObject({ riderId: "r", riderName: null });
});
it("validates service identity and discards late private results after logout", async () => {
  let done!: (v: any) => void;
  jest
    .mocked(orderService.getById)
    .mockReturnValue(new Promise((r) => (done = r)));
  const request = readOperatorOrder("a");
  clearStoredTokens();
  done(row());
  await expect(request).rejects.toThrow();
});
it.each(["", " ", null])("never sends invalid identity %j", async (id) => {
  await expect(readOperatorOrder(id as string)).rejects.toThrow();
  expect(orderService.getById).not.toHaveBeenCalled();
});

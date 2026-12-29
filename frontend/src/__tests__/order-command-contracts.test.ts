import { api } from "@/lib/api";
import { orderService } from "@/services/order.service";
import { priceOrder } from "@/lib/order-pricing";
import {
  clearStoredTokens,
  storeTokens,
  SessionChangedError,
} from "@/lib/auth-session";

jest.mock("@/lib/api", () => ({
  api: { patch: jest.fn(), post: jest.fn(), delete: jest.fn(), get: jest.fn() },
}));
const ORDER = "00000000-0000-4000-8000-000000000316";
const OTHER = "00000000-0000-4000-8000-000000000317";
const RIDER = "00000000-0000-4000-8000-000000000318";
const reason = "Cliente solicita cancelar";
const accepted = {
  status: "accepted",
  channel: "EMAIL",
  message: "El servidor de correo aceptó el mensaje.",
};
const receipt = () => ({
  id: ORDER,
  external_id: "COMMAND-316",
  status: "CANCELADO",
  cancellation_reason: reason,
  cancelled_by: OTHER,
  currency: "USD",
  assigned_rider_id: null,
  rider_id: null,
  assigned_rider: null,
  delivery: null,
  delivery_address: "Destino de prueba",
  pricing: {
    ...priceOrder(
      [{ product_name: "Producto", quantity: "2", unit_price: "0.10" }],
      "0.10",
    ),
    revision: 4,
  },
  subtotal: 0.20,
  delivery_fee: 0.10,
  total: 0.30,
});
const names = ["cancel", "otp", "delete"] as const;
type Command = (typeof names)[number];
const invoke = (name: Command, id = ORDER) =>
  name === "cancel"
    ? orderService.cancel(id, reason)
    : name === "otp"
      ? orderService.sendDeliveryOtpEmail(id)
      : orderService.delete(id);
const request = (name: Command) =>
  (name === "cancel"
    ? api.patch
    : name === "otp"
      ? api.post
      : api.delete) as jest.Mock;
const response = (name: Command) =>
  name === "cancel" ? receipt() : name === "otp" ? accepted : undefined;
function deferred() {
  let resolve!: (value: unknown) => void;
  const promise = new Promise<unknown>((yes) => { resolve = yes; });
  return { promise, resolve };
}
beforeEach(() => {
  jest.resetAllMocks();
  clearStoredTokens();
  storeTokens({ access_token: "commands-316", refresh_token: "refresh-316" });
});
afterEach(() => {
  clearStoredTokens();
  jest.restoreAllMocks();
});

it("requires the same order, cancelled status and exact reason before accepting a cancellation", async () => {
  jest.mocked(api.patch).mockResolvedValue(receipt());
  const result = await orderService.cancel(ORDER, "  " + reason + "  ");
  expect(result.id).toBe(ORDER);
  expect(result.status).toBe("CANCELADO");
  expect(result.cancellation_reason).toBe(reason);
  expect(result.pricing?.total).toBe("0.30");
  expect(api.patch).toHaveBeenCalledWith("/orders/" + ORDER + "/cancel", { reason });
  expect(api.patch).toHaveBeenCalledTimes(1);
  expect(api.get).not.toHaveBeenCalled();
});

it("preserves the supported wrapped response without bypassing receipt validation", async () => {
  jest.mocked(api.patch).mockResolvedValue({ data: receipt() });
  expect((await orderService.cancel(ORDER, reason)).id).toBe(ORDER);
});

it("accepts a coherent cancelled delivery while retaining the historical rider references", async () => {
  jest.mocked(api.patch).mockResolvedValue({
    ...receipt(),
    assigned_rider_id: RIDER,
    rider_id: RIDER,
    assigned_rider: { id: RIDER },
    delivery: { id: OTHER, order_id: ORDER, rider_id: RIDER, status: "CANCELADA" },
  });
  const result = await orderService.cancel(ORDER, reason);
  expect(result.delivery?.status).toBe("CANCELADA");
  expect(result.assigned_rider_id).toBe(RIDER);
});

it.each([
  { id: OTHER },
  { status: "PENDIENTE" },
  { status: "ENTREGADO" },
  { cancellation_reason: "Otro motivo confirmado" },
  { cancellation_reason: undefined },
  { cancellation_reason: null },
  { total: 99 },
  { assigned_rider_id: RIDER, rider_id: OTHER },
  { delivery: { id: RIDER, order_id: OTHER, status: "CANCELADA" } },
])("rejects contradictory cancellation receipt %# after one PATCH without retry or fallback", async (change) => {
  jest.mocked(api.patch).mockResolvedValue({ ...receipt(), ...change });
  await expect(orderService.cancel(ORDER, reason)).rejects.toThrow();
  expect(api.patch).toHaveBeenCalledTimes(1);
  expect(api.post).not.toHaveBeenCalled();
  expect(api.get).not.toHaveBeenCalled();
});

it.each([
  { value: null },
  { value: [] },
  { value: {} },
  { value: "cancelada" },
  { value: { message: "Cancelación aceptada" } },
])(
  "does not interpret malformed cancellation response %# as an acknowledgement",
  async ({ value }) => {
    jest.mocked(api.patch).mockResolvedValue(value);
    await expect(orderService.cancel(ORDER, reason)).rejects.toThrow();
    expect(api.patch).toHaveBeenCalledTimes(1);
  },
);

it("confirms email transport acceptance without claiming delivery or exposing an OTP", async () => {
  jest.mocked(api.post).mockResolvedValue({ ...accepted, message: "  " + accepted.message + "  " });
  await expect(orderService.sendDeliveryOtpEmail(ORDER)).resolves.toBe(accepted.message);
  expect(api.post).toHaveBeenCalledWith("/orders/" + ORDER + "/delivery-otp/email");
  expect(api.post).toHaveBeenCalledTimes(1);
  expect(api.patch).not.toHaveBeenCalled();
});

it.each([
  null,
  {},
  { ...accepted, status: "queued" },
  { ...accepted, channel: "SMS" },
  { ...accepted, message: 5 },
  { ...accepted, message: "" },
  { ...accepted, message: "   " },
  { ...accepted, message: "Texto\ninformativo" },
  { ...accepted, message: "Texto\u0000informativo" },
  { ...accepted, message: "x".repeat(501) },
])("rejects malformed or unbounded OTP acceptance %# without a second POST", async (value) => {
  jest.mocked(api.post).mockResolvedValue(value);
  await expect(orderService.sendDeliveryOtpEmail(ORDER)).rejects.toThrow();
  expect(api.post).toHaveBeenCalledTimes(1);
});

it("accepts a bounded 500-character transport message", async () => {
  jest.mocked(api.post).mockResolvedValue({ ...accepted, message: "x".repeat(500) });
  await expect(orderService.sendDeliveryOtpEmail(ORDER)).resolves.toHaveLength(500);
});

it.each([ORDER, "123E4567-E89B-42D3-A456-426614174000"])(
  "uses only the UUID order route and preserves the void deletion contract for %s",
  async (id) => {
    jest.mocked(api.delete).mockResolvedValue(undefined);
    await expect(orderService.delete(id)).resolves.toBeUndefined();
    expect(api.delete).toHaveBeenCalledWith("/orders/" + encodeURIComponent(id));
    expect(api.delete).toHaveBeenCalledTimes(1);
  },
);

it.each([
  { value: "order/with?query#fragment" },
  { value: "." },
  { value: ".." },
  { value: "../users" },
  { value: " " },
  { value: 7 },
  { value: {} },
])("rejects unsafe deletion identifier %# before any HTTP mutation", async ({ value }) => {
  await expect(orderService.delete(value as never)).rejects.toThrow();
  expect(api.delete).not.toHaveBeenCalled();
});

it.each(names)("%s refuses empty identifiers before HTTP", async (name) => {
  await expect(invoke(name, "")).rejects.toThrow();
  expect(request(name)).not.toHaveBeenCalled();
});

it.each(names)("%s requires an authenticated session before starting HTTP", async (name) => {
  clearStoredTokens();
  await expect(invoke(name)).rejects.toBeInstanceOf(SessionChangedError);
  expect(request(name)).not.toHaveBeenCalled();
});

it.each(names)("%s cannot accept a late successful response after logout", async (name) => {
  const gate = deferred();
  request(name).mockReturnValue(gate.promise);
  const result = invoke(name).catch((error: unknown) => error);
  clearStoredTokens();
  gate.resolve(response(name));
  expect(await result).toBeInstanceOf(SessionChangedError);
  expect(request(name)).toHaveBeenCalledTimes(1);
});

it.each(names)("%s cannot accept a late successful response for replacement credentials", async (name) => {
  const gate = deferred();
  request(name).mockReturnValue(gate.promise);
  const result = invoke(name).catch((error: unknown) => error);
  storeTokens({ access_token: "next-account", refresh_token: "next-refresh" });
  gate.resolve(response(name));
  expect(await result).toBeInstanceOf(SessionChangedError);
  expect(request(name)).toHaveBeenCalledTimes(1);
});

it.each(names)("%s detects silent raw credential replacement before acknowledging the result", async (name) => {
  const gate = deferred();
  request(name).mockReturnValue(gate.promise);
  const result = invoke(name).catch((error: unknown) => error);
  localStorage.setItem("access_token", "raw-next-account");
  gate.resolve(response(name));
  expect(await result).toBeInstanceOf(SessionChangedError);
  expect(request(name)).toHaveBeenCalledTimes(1);
});

it.each(names)("%s propagates a current HTTP failure once without logging its private payload", async (name) => {
  const error = { response: { status: 503, data: { detail: "PRIVATE_INTERNAL_VALUE" } }, config: { data: { private: "PRIVATE_REQUEST_VALUE" } } };
  const logger = jest.spyOn(console, "error").mockImplementation(() => {});
  request(name).mockRejectedValue(error);
  await expect(invoke(name)).rejects.toBe(error);
  expect(request(name)).toHaveBeenCalledTimes(1);
  expect(logger).not.toHaveBeenCalled();
});

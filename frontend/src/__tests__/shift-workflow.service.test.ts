import { api } from "@/lib/api";
import { shiftWorkflow } from "@/services/shift-workflow.service";
import { checkedShift } from "@/lib/shift-workflow";
import { storeTokens, clearStoredTokens } from "@/lib/auth-session";
import { credentials, deferred } from "../../test-utils/realtime";
jest.mock("@/lib/api", () => ({
  api: { get: jest.fn(), post: jest.fn(), patch: jest.fn() },
}));
const row = {
  id: "s",
  rider_id: "r",
  status: "PLANIFICADO",
  start_time: "2026-11-28T12:00:00",
  end_time: "2026-11-28T20:00:00",
};
const requestKey = "e1a4d41020ce4a42b08f7f165aec2e78";
const receiptReply = {
  request_key: "e1a4d410-20ce-4a42-b08f-7f165aec2e78",
  actor_id: "owner-a",
  shift_id: "s",
  shift: row,
};
const get = jest.mocked(api.get),
  post = jest.mocked(api.post),
  patch = jest.mocked(api.patch);
beforeEach(() => {
  jest.resetAllMocks();
  storeTokens(credentials);
});
afterEach(() => clearStoredTokens());
it("reads an actor/key-bound receipt and returns the current shift without validating an old plan", async () => {
  get.mockResolvedValue({
    ...receiptReply,
    shift: {
      ...row,
      status: "CANCELADO",
      notes: "Revisado",
      start_time: "2026-12-05T13:00:00Z",
    },
  });
  const result = await shiftWorkflow.receipt(requestKey, "owner-a");
  expect(result.status).toBe("CANCELADO");
  expect(result.start_time).toBe("2026-12-05T13:00:00.000Z");
  expect(get).toHaveBeenCalledWith(`/shifts/creation-requests/${requestKey}`);
  expect(post).not.toHaveBeenCalled();
});
it.each([
  { ...receiptReply, actor_id: "other" },
  { ...receiptReply, request_key: "f1a4d41020ce4a42b08f7f165aec2e78" },
  { ...receiptReply, shift_id: "other" },
  { ...receiptReply, shift: { ...row, id: "other" } },
  [],
  null,
])("rejects foreign or malformed receipt bindings %#", async (value) => {
  get.mockResolvedValue(value);
  await expect(shiftWorkflow.receipt(requestKey, "owner-a")).rejects.toThrow();
  expect(post).not.toHaveBeenCalled();
});
it.each(["", "bad", null, { toString: () => requestKey }])(
  "rejects invalid request keys before reading %#",
  async (value) => {
    await expect(
      shiftWorkflow.receipt(value as string, "owner-a"),
    ).rejects.toThrow();
    expect(get).not.toHaveBeenCalled();
  },
);
it("does not treat a missing receipt as permission to create or search automatically", async () => {
  get.mockRejectedValue(Object.assign(Error("missing"), { status: 404 }));
  await expect(shiftWorkflow.receipt(requestKey, "owner-a")).rejects.toThrow();
  expect(get).toHaveBeenCalledTimes(1);
  expect(post).not.toHaveBeenCalled();
});
it("discards a receipt response after raw credentials change", async () => {
  const gate = deferred<unknown>();
  get.mockReturnValue(gate.promise);
  const result = shiftWorkflow.receipt(requestKey, "owner-a");
  storeTokens({ access_token: "other-access", refresh_token: "other-refresh" });
  gate.resolve(receiptReply);
  await expect(result).rejects.toThrow();
});
it("requests real backend pagination and supported filters and checks every result", async () => {
  get.mockResolvedValue([row]);
  await shiftWorkflow.page({
    offset: 50,
    status: "PLANIFICADO",
    rider_id: "r",
  });
  expect(get).toHaveBeenCalledWith(
    "/shifts?limit=50&offset=50&status=PLANIFICADO&rider_id=r",
  );
});
it.each(
  [
    [row, row],
    Array.from({ length: 51 }, (_, i) => ({ ...row, id: String(i) })),
    [{ ...row, status: "bogus" }],
    {},
  ].map((data) => ({ data })),
)(
  "does not return duplicates, oversized pages or malformed DTOs %#",
  async ({ data }) => {
    get.mockResolvedValue(data);
    await expect(shiftWorkflow.page()).rejects.toThrow();
  },
);
it("rejects a returned row outside either requested filter", async () => {
  get.mockResolvedValue([row]);
  await expect(shiftWorkflow.page({ rider_id: "other" })).rejects.toThrow();
  await expect(shiftWorkflow.page({ status: "ACTIVO" })).rejects.toThrow();
});
it("binds detail replies to their requested identity and encodes resource paths", async () => {
  get.mockResolvedValue({ ...row, id: "s/a" });
  await shiftWorkflow.one("s/a");
  expect(get).toHaveBeenCalledWith("/shifts/s%2Fa");
  get.mockResolvedValue({ ...row, id: "other" });
  await expect(shiftWorkflow.one("s/a")).rejects.toThrow();
});
it("does not invent an idempotency header or silently retry a creation whose reply is lost", async () => {
  post.mockRejectedValue(Error("lost reply"));
  const p = {
    rider_id: "r",
    start_time: "2026-11-28T12:00:00Z",
    end_time: "2026-11-28T20:00:00Z",
  };
  await expect(shiftWorkflow.schedule(p)).rejects.toThrow("lost reply");
  expect(post).toHaveBeenCalledTimes(1);
  expect(post).toHaveBeenCalledWith("/shifts", p);
});
it("sends the persisted request key exactly once even when the response is lost", async () => {
  const key = "e1a4d41020ce4a42b08f7f165aec2e78";
  const plan = {
    rider_id: "r",
    start_time: "2026-11-28T12:00:00Z",
    end_time: "2026-11-28T20:00:00Z",
  };
  post.mockRejectedValue(Error("lost reply"));
  await expect(shiftWorkflow.schedule(plan, key)).rejects.toThrow("lost reply");
  expect(post).toHaveBeenCalledTimes(1);
  expect(post).toHaveBeenCalledWith("/shifts", plan, {
    headers: { "Idempotency-Key": key },
  });
});
it.each(["", "other", " e1a4d41020ce4a42b08f7f165aec2e78", "x".repeat(32)])(
  "rejects invalid explicit request keys before sending %#",
  async (key) => {
    await expect(
      shiftWorkflow.schedule(
        {
          rider_id: "r",
          start_time: "2026-11-28T12:00:00Z",
          end_time: "2026-11-28T20:00:00Z",
        },
        key,
      ),
    ).rejects.toThrow("Clave");
    expect(post).not.toHaveBeenCalled();
  },
);
it("rejects a successful HTTP creation reply for another rider or schedule", async () => {
  post.mockResolvedValue({ ...row, rider_id: "other" });
  await expect(
    shiftWorkflow.schedule({
      rider_id: "r",
      start_time: "2026-11-28T12:00:00Z",
      end_time: "2026-11-28T20:00:00Z",
    }),
  ).rejects.toThrow();
});
it("cannot publish a detail reply received after credentials changed", async () => {
  const gate = deferred<unknown>();
  get.mockReturnValue(gate.promise as never);
  const request = shiftWorkflow.one("s");
  storeTokens({ access_token: "next", refresh_token: "next-refresh" });
  gate.resolve(row);
  await expect(request).rejects.toThrow();
});
it("does not send unsupported active cancellation or invalid scheduling input", async () => {
  await expect(
    shiftWorkflow.change(checkedShift({ ...row, status: "ACTIVO" }), "cancel"),
  ).rejects.toThrow();
  await expect(
    shiftWorkflow.schedule({
      rider_id: "r",
      start_time: "bad",
      end_time: "bad",
    }),
  ).rejects.toThrow();
  expect(patch).not.toHaveBeenCalled();
  expect(post).not.toHaveBeenCalled();
});

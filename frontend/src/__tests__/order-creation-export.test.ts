import { serializeOrderCreationExport, downloadOrderCreationExport } from "@/lib/order-creation-export";
const actor = "11111111-1111-4111-8111-111111111111";
const key = "abcdefab-cdef-4abc-8abc-abcdefabcdef";
const order = "123e4567-e89b-42d3-a456-426614174000";
const expected = { actorId: actor, requestKey: key, orderId: order };
const receipt = () => ({ version: 1, actor_id: actor, request_key: key, order_id: order,
  created_at: "2026-12-21T00:00:00.123456Z", pricing: { version: 1, revision: 1, currency: "USD", subtotal: "0.30", delivery_fee: "0.20", total: "0.50" } });
it("exports exactly the complete original receipt in a distinct format, without mutating it", () => {
  const r = receipt(); const before = JSON.stringify(r); const f = serializeOrderCreationExport(r, expected);
  expect(JSON.parse(f.contents)).toEqual({ format: "delivery360.order-creation-receipt", version: 1, receipt: r });
  expect(f.filename).toBe(`delivery360-comprobante-creacion-${key}.json`);
  expect(f.contents.endsWith("\n")).toBe(true); expect(JSON.stringify(r)).toBe(before);
});
it.each([
  ["actor_id", order], ["request_key", order], ["order_id", actor], ["order_id", "../../private"],
  ["version", 2], ["created_at", "2026-02-30T00:00:00Z"], ["created_at", "2026-12-21"],
  ["created_at", "2026-12-21T00:00:00+00:00"], ["access_token", "private"],
])("rejects altered or extra %s before creating a file", (field, value) => {
  expect(() => serializeOrderCreationExport({ ...receipt(), [field]: value }, expected)).toThrow();
});
it.each([
  ["version", 2], ["revision", 2], ["currency", "VES"], ["subtotal", 0.30], ["subtotal", "0.3"],
  ["subtotal", "-0.30"], ["delivery_fee", "0.200"], ["total", "0.60"], ["private", "secret"],
])("rejects changed price field %s without rounding or inventing a price", (field, value) => {
  const r = receipt(); expect(() => serializeOrderCreationExport({ ...r, pricing: { ...r.pricing, [field]: value } }, expected)).toThrow();
});
it.each([null, [], {}, "receipt"])("rejects non-receipt %p", value => {
  expect(() => serializeOrderCreationExport(value, expected)).toThrow();
});
it.each(["actorId", "requestKey", "orderId"])("binds expected %s independently", field => {
  expect(() => serializeOrderCreationExport(receipt(), { ...expected, [field]: "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa" })).toThrow();
});
it("preserves exact zero amounts and microseconds", () => {
  const r = receipt(); Object.assign(r.pricing, { subtotal: "0.00", delivery_fee: "0.00", total: "0.00" });
  expect(JSON.parse(serializeOrderCreationExport(r, expected).contents).receipt).toEqual(r);
});
describe("explicit browser download", () => {
  let click: jest.SpyInstance;
  beforeEach(() => { jest.useFakeTimers(); URL.createObjectURL = jest.fn(() => "blob:209"); URL.revokeObjectURL = jest.fn(); click = jest.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {}); sessionStorage.clear(); sessionStorage.setItem("pending", "unchanged"); });
  afterEach(() => { jest.runOnlyPendingTimers(); jest.useRealTimers(); click.mockRestore(); sessionStorage.clear(); });
  it("downloads one JSON blob with a safe name and frees DOM/URL resources", () => {
    downloadOrderCreationExport(receipt(), expected);
    expect(URL.createObjectURL).toHaveBeenCalledTimes(1); expect((URL.createObjectURL as jest.Mock).mock.calls[0][0].type).toBe("application/json");
    expect(click).toHaveBeenCalledTimes(1); const a = click.mock.instances[0] as HTMLAnchorElement;
    expect(a.download).toBe(`delivery360-comprobante-creacion-${key}.json`); expect(document.body.contains(a)).toBe(false);
    jest.runOnlyPendingTimers(); expect(URL.revokeObjectURL).toHaveBeenCalledWith("blob:209"); expect(sessionStorage.getItem("pending")).toBe("unchanged");
  });
  it("cleans up after the browser refuses the click", () => {
    click.mockImplementation(() => { throw Error("private"); }); expect(() => downloadOrderCreationExport(receipt(), expected)).toThrow();
    expect(document.querySelector('a[download]')).toBeNull(); jest.runOnlyPendingTimers(); expect(URL.revokeObjectURL).toHaveBeenCalledWith("blob:209");
    expect(sessionStorage.getItem("pending")).toBe("unchanged");
  });
  it("does not allocate resources for an invalid receipt", () => {
    expect(() => downloadOrderCreationExport({}, expected)).toThrow(); expect(URL.createObjectURL).not.toHaveBeenCalled(); expect(click).not.toHaveBeenCalled();
  });
  it("does not click or add DOM when blob allocation fails", () => {
    (URL.createObjectURL as jest.Mock).mockImplementationOnce(() => { throw Error("private"); });
    expect(() => downloadOrderCreationExport(receipt(), expected)).toThrow(); expect(click).not.toHaveBeenCalled(); expect(document.querySelector('a[download]')).toBeNull();
  });
});

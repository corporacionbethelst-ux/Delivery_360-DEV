import { readCompletedDeliveryPage, validateCompletedDeliveryPage } from "@/services/rider-delivery-history.service";
import { api } from "@/lib/api";
import { clearStoredTokens, storeTokens } from "@/lib/auth-session";
import { completedPage, HISTORY_RIDER } from "../../test-fixtures/rider-completed-history";
jest.mock("@/lib/api", () => ({ api: { get: jest.fn() } }));
beforeEach(() => { jest.resetAllMocks(); clearStoredTokens(); storeTokens({ access_token: "history-a", refresh_token: "refresh-a" }); });
afterEach(clearStoredTokens);
test("one bounded private read derives owner at the server and preserves totals", async () => {
    jest.mocked(api.get).mockResolvedValue(completedPage(23));
    const result = await readCompletedDeliveryPage(HISTORY_RIDER);
    expect(api.get).toHaveBeenCalledWith("/deliveries/my/completed?limit=10&offset=0", { signal: undefined });
    expect(result.total).toBe(23);
    expect(result.items).toHaveLength(10);
});
test("keeps out of range, confirmed zero and unknown dates distinct", () => {
    expect(validateCompletedDeliveryPage(completedPage(23, 100), HISTORY_RIDER, 100).total).toBe(23);
    expect(validateCompletedDeliveryPage(completedPage(0), HISTORY_RIDER, 0).total).toBe(0);
    const page = completedPage();
    page.items[0].completed_at = null;
    page.undated_count = 1;
    expect(validateCompletedDeliveryPage(page, HISTORY_RIDER, 0).items[0].completed_at).toBeNull();
});
test.each([-1, 1.5, Number.MAX_SAFE_INTEGER + 1, "2"])("rejects unsafe totals %s", total => {
    expect(() => validateCompletedDeliveryPage({ ...completedPage(), total }, HISTORY_RIDER, 0)).toThrow();
});
test.each([{ version: 2 }, { scope: "all_deliveries" }, { owner_rider_id: "other" }, { limit: 50 }, { offset: 10 }, { undated_count: 2 }, { timezone: "Invalid/Zone" }, { generated_at: "2026-02-30T00:00:00Z" }, { items: [] }])("rejects incoherent metadata %j", extra => {
    expect(() => validateCompletedDeliveryPage({ ...completedPage(), ...extra }, HISTORY_RIDER, 0)).toThrow();
});
test("rejects synthetic identities, other owners, status drift and duplicate rows", () => {
    for (const extra of [{ id: "order-synthetic" }, { rider_id: "00000000-0000-4000-a000-000000000999" }, { status: "FALLIDA" }, { completed_at: "2026-10-29T24:00:00Z" }]) {
        const page = completedPage();
        Object.assign(page.items[0], extra);
        expect(() => validateCompletedDeliveryPage(page, HISTORY_RIDER, 0)).toThrow();
    }
    const page = completedPage(2);
    page.items[1] = page.items[0];
    expect(() => validateCompletedDeliveryPage(page, HISTORY_RIDER, 0)).toThrow();
});
test("rejects ascending completion and dated records after unknown dates", () => {
    const p = completedPage(2);
    p.items.reverse();
    expect(() => validateCompletedDeliveryPage(p, HISTORY_RIDER, 0)).toThrow();
    const q = completedPage(2);
    q.items[0].completed_at = null;
    q.undated_count = 1;
    expect(() => validateCompletedDeliveryPage(q, HISTORY_RIDER, 0)).toThrow();
});
test("sends cancellation and retires a response from previous credentials", async () => {
    let finish!: (v: unknown) => void;
    const controller = new AbortController();
    jest.mocked(api.get).mockReturnValue(new Promise(r => { finish = r; }));
    const read = readCompletedDeliveryPage(HISTORY_RIDER, 0, controller.signal);
    storeTokens({ access_token: "history-b", refresh_token: "refresh-b" });
    finish(completedPage());
    await expect(read).rejects.toThrow();
    expect(api.get).toHaveBeenCalledWith("/deliveries/my/completed?limit=10&offset=0", { signal: controller.signal });
});
test.each([-1, 1, 2147483650])("rejects invalid pagination before reading %s", async (offset) => {
    await expect(readCompletedDeliveryPage(HISTORY_RIDER, offset)).rejects.toThrow();
    expect(api.get).not.toHaveBeenCalled();
});

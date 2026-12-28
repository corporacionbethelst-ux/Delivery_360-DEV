import { act, fireEvent, render, screen, within, waitFor, cleanup } from "@testing-library/react";
import { RiderCompletedHistory } from "@/components/productivity/RiderCompletedHistory";
import { readCompletedDeliveryPage } from "@/services/rider-delivery-history.service";
import { deliveryBonusService } from "@/services/delivery-bonus-exact.service";
import { clearStoredTokens, storeTokens } from "@/lib/auth-session";
import { completedPage, HISTORY_RIDER, HISTORY_USER } from "../../test-fixtures/rider-completed-history";
jest.mock("@/services/rider-delivery-history.service", () => ({ readCompletedDeliveryPage: jest.fn() }));
jest.mock("@/services/delivery-bonus-exact.service", () => ({ deliveryBonusService: { read: jest.fn() } }));
const props = { riderId: HISTORY_RIDER, userId: HISTORY_USER };
beforeEach(() => {
    jest.resetAllMocks();
    clearStoredTokens();
    storeTokens({ access_token: "history-a", refresh_token: "refresh-a" });
    jest.mocked(readCompletedDeliveryPage).mockResolvedValue(completedPage(0));
    jest.mocked(deliveryBonusService.read).mockImplementation(async (ids) => ({ generated_at: "2026-10-30T03:30:00Z", content_sha256: "f".repeat(64), records: ids.map(id => {
            const n = Number(id.slice(-12));
            return { order_id: id, delivery_id: `00000000-0000-4000-a000-${String(n).padStart(12, "0")}`, rider_id: HISTORY_RIDER, source: "delivery_snapshot", status: "COMPLETADA", amount: "0.00", base: "0.00", zone_multiplier: "1.00", tier_multiplier: null, tier_level: null, bonus_type: "SUCCESS", snapshot_date: "2026-10-29T12:00:00Z", config_warning: null, currency: "USD", currency_recorded: "USD", currency_review: false, state_review: false, money_review: [] };
        }) }) as any);
});
afterEach(() => { cleanup(); clearStoredTokens(); });
test("confirmed empty history never reads bonuses", async () => {
    render(<RiderCompletedHistory {...props}/>);
    expect(await screen.findByText("No hay entregas completadas registradas en este corte.")).toBeInTheDocument();
    expect(deliveryBonusService.read).not.toHaveBeenCalled();
});
test("pages through complete totals while keeping exact recorded zeros", async () => {
    jest.mocked(readCompletedDeliveryPage).mockImplementation(async (_, offset) => completedPage(23, offset));
    render(<RiderCompletedHistory {...props}/>);
    expect(await screen.findByText("Página 1 de 3")).toBeInTheDocument();
    expect(screen.getAllByRole("article")).toHaveLength(10);
    expect(screen.getAllByText("0,00 USD").length).toBeGreaterThan(0);
    fireEvent.click(screen.getByRole("button", { name: "Siguientes" }));
    expect(await screen.findByText("Página 2 de 3")).toBeInTheDocument();
    expect(readCompletedDeliveryPage).toHaveBeenLastCalledWith(HISTORY_RIDER, 10, expect.any(AbortSignal));
});
test("missing dates stay explicit and late responses cannot repopulate after unmount", async () => {
    const p = completedPage();
    p.items[0].completed_at = null;
    p.undated_count = 1;
    jest.mocked(readCompletedDeliveryPage).mockResolvedValue(p);
    const view = render(<RiderCompletedHistory {...props}/>);
    expect(await screen.findByText("Fecha de finalización sin confirmar")).toBeInTheDocument();
    expect(screen.queryByText(/Invalid Date/)).not.toBeInTheDocument();
    let finish!: (v: any) => void;
    jest.mocked(readCompletedDeliveryPage).mockReturnValue(new Promise(r => { finish = r; }));
    fireEvent.click(screen.getByRole("button", { name: "Actualizar historial" }));
    view.unmount();
    await act(async () => finish(completedPage(0)));
});
test("history failure is unknown and retries explicitly", async () => {
    jest.mocked(readCompletedDeliveryPage).mockRejectedValueOnce(new Error("offline"));
    render(<RiderCompletedHistory {...props}/>);
    const dialog = await screen.findByRole("dialog", { name: "Historial por confirmar" });
    expect(screen.queryByText(/No hay entregas completadas registradas/)).not.toBeInTheDocument();
    expect(readCompletedDeliveryPage).toHaveBeenCalledTimes(1);
    fireEvent.click(within(dialog).getByRole("button", { name: "Reintentar" }));
    expect(await screen.findByText("No hay entregas completadas registradas en este corte.")).toBeInTheDocument();
    expect(readCompletedDeliveryPage).toHaveBeenCalledTimes(2);
});
test("bonus failure preserves real history without manufacturing money", async () => {
    jest.mocked(readCompletedDeliveryPage).mockResolvedValue(completedPage());
    jest.mocked(deliveryBonusService.read).mockRejectedValue(new Error("offline"));
    render(<RiderCompletedHistory {...props}/>);
    expect(await screen.findByRole("dialog", { name: "Bonos por confirmar" })).toBeInTheDocument();
    expect(screen.getByText("Cliente 1")).toBeInTheDocument();
    expect(screen.getByText("Bono por confirmar")).toBeInTheDocument();
    expect(screen.queryByText("0,00 USD")).not.toBeInTheDocument();
});
test("wrong bonus identity remains unconfirmed", async () => {
    jest.mocked(readCompletedDeliveryPage).mockResolvedValue(completedPage());
    jest.mocked(deliveryBonusService.read).mockResolvedValue({ records: [{ order_id: completedPage().items[0].order_id, delivery_id: "wrong" }] } as any);
    render(<RiderCompletedHistory {...props}/>);
    expect(await screen.findByRole("dialog", { name: "Bonos por confirmar" })).toBeInTheDocument();
    expect(screen.getByText("Bono por confirmar")).toBeInTheDocument();
});
test("a page removed from a later snapshot is not an empty global history", async () => {
    jest.mocked(readCompletedDeliveryPage).mockResolvedValueOnce(completedPage(23)).mockResolvedValueOnce(completedPage(1, 10));
    render(<RiderCompletedHistory {...props}/>);
    expect(await screen.findByText("Página 1 de 3")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Siguientes" }));
    expect(await screen.findByText("Página fuera del corte actual")).toBeInTheDocument();
    expect(screen.queryByText(/No hay entregas completadas registradas/)).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Volver al inicio" })).toBeEnabled();
});
test("retires a pending previous account response when the owner changes", async () => {
    let finish!: (v: any) => void;
    jest.mocked(readCompletedDeliveryPage).mockReturnValueOnce(new Promise(r => { finish = r; }));
    const view = render(<RiderCompletedHistory {...props}/>);
    const nextRider = "00000000-0000-4000-a000-000000000999", nextUser = "00000000-0000-4000-a000-000000000998";
    jest.mocked(readCompletedDeliveryPage).mockResolvedValue({ ...completedPage(0), owner_rider_id: nextRider });
    await act(async () => { storeTokens({ access_token: "history-b", refresh_token: "refresh-b" }); view.rerender(<RiderCompletedHistory riderId={nextRider} userId={nextUser}/>); });
    expect(await screen.findByText("No hay entregas completadas registradas en este corte.")).toBeInTheDocument();
    await act(async () => finish(completedPage()));
    expect(screen.queryByText("Cliente 1")).not.toBeInTheDocument();
});

test.each(["rider_id", "status", "source"])("conflicting bonus %s stays unconfirmed", async field => {
    jest.mocked(readCompletedDeliveryPage).mockResolvedValue(completedPage());
    const original = jest.mocked(deliveryBonusService.read).getMockImplementation()!;
    jest.mocked(deliveryBonusService.read).mockImplementation(async (...args) => {
        const result = await original(...args);
        return { ...result, records: result.records.map(record => ({ ...record, [field]: "conflicting" })) };
    });
    render(<RiderCompletedHistory {...props}/>);
    expect(await screen.findByRole("dialog", { name: "Bonos por confirmar" })).toBeInTheDocument();
    expect(screen.getByText("Bono por confirmar")).toBeInTheDocument();
    expect(screen.queryByText("0,00 USD")).not.toBeInTheDocument();
});

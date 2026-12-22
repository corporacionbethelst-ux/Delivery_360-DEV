import { fireEvent, render, screen } from "@testing-library/react";
import { ZoneReceiptExport } from "@/components/zones/ZoneReceiptExport";
import { downloadZoneReceiptExport } from "@/lib/zone-receipt-export";
import { storeTokens, clearStoredTokens } from "@/lib/auth-session";
const actor = "11111111-1111-4111-8111-111111111111";
const zone = "123e4567-e89b-42d3-a456-426614174000";
const key = "11111111-1111-4111-8111-111111111120";
let mockState = { isAuthenticated: true, user: { id: actor, role: "GERENTE" } };
jest.mock("@/stores/authStore", () => ({ useAuthStore: Object.assign(() => mockState, { getState: () => mockState }) }));
jest.mock("@/lib/zone-receipt-export", () => ({ downloadZoneReceiptExport: jest.fn() }));
jest.mock("@/lib/feedback", () => ({ toast: { success: jest.fn() } }));
const download = jest.mocked(downloadZoneReceiptExport);
const value = { version: 1 as const, actor_id: actor, request_key: key, zone_id: zone,
  metadata_revision: "a".repeat(64), created_at: "2026-12-21T00:00:00Z",
  result: { id: zone, message: "Zona eliminada exitosamente" as const, metadata_revision: "a".repeat(64) } };
const expected = { actorId: actor, requestKey: key, zoneId: zone, metadataRevision: "a".repeat(64) };
const show = () => render(<ZoneReceiptExport receipt={value} expected={expected} />);
const click = () => fireEvent.click(screen.getByRole("button", { name: "Descargar comprobante operativo" }));
beforeEach(() => { jest.resetAllMocks(); clearStoredTokens(); storeTokens({ access_token: "207", refresh_token: "207r" }); mockState = { isAuthenticated: true, user: { id: actor, role: "GERENTE" } }; });
afterEach(() => clearStoredTokens());
it.each(["GERENTE", "SUPERADMIN"])("downloads only on explicit action by the original %s", role => {
  mockState.user.role = role; show(); expect(download).not.toHaveBeenCalled();
  expect(screen.getByText(/sin firma digital/)).toBeInTheDocument(); click();
  expect(download).toHaveBeenCalledWith(value, expected); expect(download).toHaveBeenCalledTimes(1);
});
it.each(["OPERADOR", "REPARTIDOR", "CLIENTE"])("does not expose export to %s", role => {
  mockState.user.role = role; show(); expect(screen.queryByRole("button")).not.toBeInTheDocument();
});
it("hides a different actor's receipt", () => { mockState.user.id = zone; show(); expect(screen.queryByRole("button")).not.toBeInTheDocument(); });
it("hides export after logout", () => { mockState.isAuthenticated = false; show(); expect(screen.queryByRole("button")).not.toBeInTheDocument(); });
it.each(["actor", "role", "logout", "credentials"])("rechecks %s at click time without trusting a stale render", change => {
  show(); if (change === "actor") mockState = { ...mockState, user: { ...mockState.user, id: zone } };
  if (change === "role") mockState = { ...mockState, user: { ...mockState.user, role: "OPERADOR" } };
  if (change === "logout") mockState = { ...mockState, isAuthenticated: false };
  if (change === "credentials") storeTokens({ access_token: "other207", refresh_token: "other207r" });
  click(); expect(download).not.toHaveBeenCalled();
  if (change === "credentials") expect(screen.getByRole("alert")).toHaveTextContent("No se pudo preparar");
  else expect(screen.queryByRole("button")).not.toBeInTheDocument();
});
it("keeps errors private and lets the user explicitly retry a local download", () => {
  download.mockImplementationOnce(() => { throw new Error("private token"); }); show(); click();
  expect(screen.getByRole("alert")).not.toHaveTextContent("private token"); click();
  expect(download).toHaveBeenCalledTimes(2); expect(screen.queryByRole("alert")).not.toBeInTheDocument();
});

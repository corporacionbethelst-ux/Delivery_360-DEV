import { fireEvent, render, screen } from "@testing-library/react";
import { ShiftCreationNotice, shiftCreationSnapshot } from "@/components/shifts/ShiftCreationNotice";
import { saveShiftIntent } from "@/lib/shift-workflow";
jest.mock("next/link", () => ({ __esModule: true, default: (props: any) => <a {...props}/> }));
beforeEach(() => sessionStorage.clear());
afterEach(() => jest.restoreAllMocks());
const intent = () => ({ version: 1 as const, owner: "owner", key: "k", rider_id: "r", start_time: "2026-12-01T12:00:00Z", end_time: "2026-12-01T20:00:00Z" });
it("reads an existing scheduling warning without exposing its rider or times and never edits it", () => {
  const raw = saveShiftIntent(intent()), refresh = jest.fn();
  const snapshot = shiftCreationSnapshot("owner");
  expect(snapshot).toEqual({ ready: true, exists: true, valid: true, error: false });
  render(<ShiftCreationNotice snapshot={snapshot} refresh={refresh} allowed={() => true}/>);
  expect(screen.getByRole("link", { name: "Revisar solicitud de turno" })).toHaveAttribute("href", "/operator/shifts/new");
  expect(document.body).not.toHaveTextContent(intent().start_time);
  expect(document.body).not.toHaveTextContent('rider_id');
  fireEvent.click(screen.getByRole("button", { name: "Verificar aviso de turno" }));
  expect(refresh).toHaveBeenCalledTimes(1);
  expect(sessionStorage.getItem("delivery360-shift-create-v1:owner")).toBe(raw);
});
it("keeps an invalid body opaque and prevents a retired scope from navigating or refreshing", () => {
  sessionStorage.setItem("delivery360-shift-create-v1:owner", "PRIVATE-NOTES");
  const refresh = jest.fn(), snapshot = shiftCreationSnapshot("owner");
  render(<ShiftCreationNotice snapshot={snapshot} refresh={refresh} allowed={() => false}/>);
  expect(document.body).not.toHaveTextContent("PRIVATE-NOTES");
  expect(fireEvent.click(screen.getByRole("link", { name: "Revisar solicitud de turno" }))).toBe(false);
  fireEvent.click(screen.getByRole("button", { name: "Verificar aviso de turno" }));
  expect(refresh).not.toHaveBeenCalled();
  expect(sessionStorage.getItem("delivery360-shift-create-v1:owner")).toBe("PRIVATE-NOTES");
});
it("isolates the account and exposes storage uncertainty instead of an empty successful state", () => {
  saveShiftIntent(intent());
  expect(shiftCreationSnapshot("another")).toEqual({ ready: true, exists: false, valid: false, error: false });
  jest.spyOn(Storage.prototype, "getItem").mockImplementation(() => { throw Error("PRIVATE"); });
  const snapshot = shiftCreationSnapshot("owner");
  expect(snapshot).toEqual({ ready: false, exists: false, valid: false, error: true });
  render(<ShiftCreationNotice snapshot={snapshot} refresh={jest.fn()} allowed={() => true}/>);
  expect(screen.getByRole("region", { name: "Solicitud de turno pendiente" })).toHaveTextContent("No se pudo comprobar");
  expect(screen.queryByRole("link")).not.toBeInTheDocument();
});

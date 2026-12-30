import { fireEvent, render, screen } from "@testing-library/react";
import { PhaseOneAcceptanceGuide } from "@/components/acceptance/PhaseOneAcceptanceGuide";
import { PHASE_ONE_STEPS, isPhaseOneCase, phaseOneAcceptance } from "@/lib/phase-one-acceptance";
import { baseline, catalog, initialResults, makeReport } from "@/lib/local-acceptance";
const props = () => ({ focused: false, onSelect: jest.fn(), onFocus: jest.fn(), onShowAll: jest.fn() });
it("selects exactly the five operational and five interface cases from the existing fifteen", () => {
  const plan = phaseOneAcceptance(initialResults());
  expect(plan.total).toBe(10); expect(plan.fullRoundTotal).toBe(15); expect(plan.valid).toBe(true);
  expect(plan.steps.map(x => x.id)).toEqual(catalog.cases.filter(c => ["operations.acceptance", "frontend.devices"].includes(c.criterion)).map(c => c.id));
  expect(plan.steps.filter(x => x.track === "Operación")).toHaveLength(5);
  expect(plan.steps.filter(x => x.track === "Interfaz")).toHaveLength(5);
  expect(plan.next).toBe("op.create"); expect(baseline).toEqual({ verified: 23, total: 35 });
});
it("does not collect or display notes while deriving declarations from immutable rows", () => {
  const rows = initialResults().map(row => Object.freeze({ ...row, note: "PRIVATE-PHASE1" })); Object.freeze(rows);
  const events = props(); render(<PhaseOneAcceptanceGuide results={rows} {...events}/>);
  fireEvent.click(screen.getByRole("button", { name: "Revisar siguiente de fase 1" }));
  expect(events.onSelect).toHaveBeenCalledWith("op.create");
  expect(screen.getByTestId("phase-one-declared-count")).toHaveTextContent("0/10");
  expect(document.body).not.toHaveTextContent("PRIVATE-PHASE1");
  expect(rows.every(row => row.status === "not_run")).toBe(true);
});
it("leaves finances and global readiness pending after all ten phase declarations pass", () => {
  const rows = initialResults().map(row => ({ ...row, status: isPhaseOneCase(row.id) ? "passed" as const : row.status }));
  const plan = phaseOneAcceptance(rows); expect(plan.readyForResponsibleReview).toBe(true); expect(plan.next).toBeNull();
  render(<PhaseOneAcceptanceGuide results={rows} {...props()}/>);
  expect(screen.getByText(/aceptación de operación e interfaz sigue pendiente/)).toBeVisible();
  const report = makeReport({ revision: "a".repeat(40), device: "Local", browser: "Chromium", operator_id: "11111111-1111-4111-8111-111111111111", operator_role: "SUPERADMIN", started_at: "2026-12-30T00:00:00.000Z" }, rows, "2026-12-30T00:01:00.000Z");
  expect(report.results).toHaveLength(15); expect(report.counts).toEqual({ passed: 10, not_run: 5, failed: 0, blocked: 0 });
  expect(report.acceptance_verified).toBe(false); expect(report.changes_readiness).toBe(false); expect(report.ready_for_review).toBe(false);
});
it.each(["failed", "blocked"] as const)("keeps a %s operational case next without disclosing its observation", status => {
  const rows = initialResults().map(row => ({ ...row, status: row.id === "op.create" ? status : isPhaseOneCase(row.id) ? "passed" as const : row.status, note: "Private" }));
  const plan = phaseOneAcceptance(rows);
  expect(plan.next).toBe("op.create"); expect(plan.counts[status]).toBe(1); expect(plan.readyForResponsibleReview).toBe(false);
  expect(JSON.stringify(plan)).not.toContain("Private");
});
it.each(["missing", "duplicate", "invalid"])("does not count an unverifiable %s result as passed", kind => {
  let rows = initialResults().map(row => ({ ...row, status: "passed" as const }));
  if (kind === "missing") rows = rows.filter(row => row.id !== "op.create");
  if (kind === "duplicate") rows.push({ ...rows[0] });
  if (kind === "invalid") (rows[0] as unknown as { status: string }).status = "unknown";
  const plan = phaseOneAcceptance(rows); expect(plan.valid).toBe(false); expect(plan.counts.passed).toBe(9);
  expect(plan.readyForResponsibleReview).toBe(false);
});
it("navigates only to an existing phase case and switches the view without mutating the round", () => {
  const events = props(), rows = initialResults(), before = JSON.stringify(rows);
  render(<PhaseOneAcceptanceGuide results={rows} {...events}/>);
  fireEvent.click(screen.getByRole("button", { name: "Trabajar fase 1 · 10 casos" }));
  fireEvent.click(screen.getByRole("button", { name: "Ver ronda completa · 15 casos" }));
  expect(events.onFocus).toHaveBeenCalledTimes(1); expect(events.onShowAll).toHaveBeenCalledTimes(1);
  fireEvent.click(screen.getByText("Ver los diez recorridos de fase 1"));
  fireEvent.click(screen.getByRole("button", { name: "Fase 1 · revisar: Turnos y asistencia" }));
  expect(events.onSelect).toHaveBeenCalledWith("op.shift");
  expect(PHASE_ONE_STEPS).toHaveLength(10); expect(JSON.stringify(rows)).toBe(before);
});

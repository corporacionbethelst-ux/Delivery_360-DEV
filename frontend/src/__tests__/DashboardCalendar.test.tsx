import React from "react";
import { cleanup, render, screen, within } from "@testing-library/react";
import DashboardCalendar from "@/components/dashboard/DashboardCalendar";

afterEach(cleanup);

test("shows Caracas boundaries from the confirmed period without using the browser clock", () => {
  const { container } = render(<DashboardCalendar period={{
    period_start: "2026-10-29T04:00:00Z",
    period_end: "2026-10-30T03:59:59Z",
    timezone: "America/Caracas",
  }} />);
  const calendar = screen.getByRole("region", { name: "Calendario del período" });
  expect(within(calendar).getByText("America/Caracas")).toBeInTheDocument();
  expect(within(calendar).getByText("Desde, incluido")).toBeInTheDocument();
  expect(within(calendar).getByText("Hasta, excluido")).toBeInTheDocument();
  const [start, end] = container.querySelectorAll("time");
  expect(start).toHaveAttribute("datetime", "2026-10-29T04:00:00Z");
  expect(start.textContent).toMatch(/29\/10\/2026.*00:00:00/);
  expect(end.textContent).toMatch(/29\/10\/2026.*23:59:59/);
});

test("honors an explicitly configured timezone instead of a fixed Caracas offset", () => {
  const { container } = render(<DashboardCalendar period={{
    period_start: "2026-10-29T04:00:00Z",
    period_end: "2026-10-30T03:59:59Z",
    timezone: "UTC",
  }} />);
  const [start, end] = container.querySelectorAll("time");
  expect(start.textContent).toMatch(/29\/10\/2026.*04:00:00/);
  expect(end.textContent).toMatch(/30\/10\/2026.*03:59:59/);
});

test("renders the server interval across a daylight-saving transition without inventing 24 hours", () => {
  const { container } = render(<DashboardCalendar period={{
    period_start: "2026-03-08T05:00:00Z",
    period_end: "2026-03-09T04:00:00Z",
    timezone: "America/New_York",
  }} />);
  const [start, end] = container.querySelectorAll("time");
  expect(start.textContent).toMatch(/08\/03\/2026.*00:00:00/);
  expect(end.textContent).toMatch(/09\/03\/2026.*00:00:00/);
});

test("preserves an empty midnight interval as the server reported it", () => {
  const { container } = render(<DashboardCalendar period={{
    period_start: "2026-10-30T04:00:00Z",
    period_end: "2026-10-30T04:00:00Z",
    timezone: "America/Caracas",
  }} />);
  const [start, end] = container.querySelectorAll("time");
  expect(start.textContent).toEqual(end.textContent);
  expect(start.textContent).toMatch(/30\/10\/2026.*00:00:00/);
});

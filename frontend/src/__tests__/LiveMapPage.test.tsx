import React from "react";
import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import Page from "@/app/(dashboard)/manager/operations/live-map/MapPageContent";
import { useAuthStore } from "@/stores/authStore";
import { clearStoredTokens, storeTokens } from "@/lib/auth-session";
import { riderService } from "@/services/rider.service";
import { orderService } from "@/services/order.service";
import { trackingService } from "@/services/tracking.service";
import { credentials, profile } from "../../test-utils/realtime";
jest.mock("@/services/rider.service", () => ({
  riderService: { getAll: jest.fn() },
}));
jest.mock("@/services/order.service", () => ({
  orderService: { getAll: jest.fn() },
}));
jest.mock("@/services/tracking.service", () => ({
  trackingService: { getActiveRiders: jest.fn() },
}));
jest.mock("@/hooks/useTrackingWebSocket", () => ({
  useTrackingWebSocket: () => ({
    positions: [
      { riderId: "r", lat: 2, lng: 2, timestamp: "2026-10-27T10:00:00Z" },
    ],
    isConnected: true,
    latencyMs: 1,
    error: null,
    reconnect: jest.fn(),
  }),
}));
jest.mock("next/dynamic", () => () => () => null);
jest.mock("@/components/maps/DeliveryMap", () => ({
  DeliveryMap: ({ riders }: { riders: Array<{ lat: number }> }) => (
    <div data-testid="map-latitude">{riders.map((r) => r.lat).join(",")}</div>
  ),
}));
const row = (lat: number, timestamp: string) => ({
  id: "r",
  first_name: "Test",
  last_name: "Rider",
  last_lat: lat,
  last_lng: lat,
  last_location_at: timestamp,
  is_online: true,
});
beforeEach(() => {
  localStorage.clear();
  storeTokens(credentials);
  useAuthStore.setState({
    user: profile,
    isAuthenticated: true,
    sessionRevision: 1,
  });
  jest
    .mocked(riderService.getAll)
    .mockReset()
    .mockResolvedValue([row(1, "2026-10-27T09:00:00Z")] as never);
  jest.mocked(orderService.getAll).mockReset().mockResolvedValue([]);
  jest
    .mocked(trackingService.getActiveRiders)
    .mockReset()
    .mockResolvedValue({
      riders: [],
      alerts: [],
      stats: {
        activeCount: 1,
        onlineTotal: 1,
        staleOver15Min: 0,
        avgWaitMinutes: null,
      },
    });
});
afterEach(() => {
  cleanup();
  clearStoredTokens();
});
it("renders the most recent source after manual REST refreshes instead of rewinding its live point", async () => {
  render(<Page />);
  expect(await screen.findByTestId("map-latitude")).toHaveTextContent("2");
  jest
    .mocked(riderService.getAll)
    .mockResolvedValueOnce([row(1.5, "2026-10-27T09:30:00Z")] as never);
  fireEvent.click(screen.getByRole("button", { name: /actualizar/i }));
  await waitFor(() =>
    expect(screen.getByRole("button", { name: /actualizar/i })).toBeEnabled(),
  );
  expect(screen.getByTestId("map-latitude")).toHaveTextContent("2");
  jest
    .mocked(riderService.getAll)
    .mockResolvedValueOnce([row(3, "2026-10-27T11:00:00Z")] as never);
  fireEvent.click(screen.getByRole("button", { name: /actualizar/i }));
  await waitFor(() =>
    expect(screen.getByTestId("map-latitude")).toHaveTextContent("3"),
  );
});
it("shows a generic refresh error and retains the last completed map", async () => {
  render(<Page />);
  await screen.findByTestId("map-latitude");
  jest
    .mocked(riderService.getAll)
    .mockRejectedValueOnce(new Error("private bearer and URL"));
  fireEvent.click(screen.getByRole("button", { name: /actualizar/i }));
  expect(await screen.findByRole("dialog")).toHaveTextContent(
    "No se pudo actualizar el mapa",
  );
  expect(screen.getByRole("dialog")).not.toHaveTextContent("bearer");
  expect(screen.getByTestId("map-latitude")).toHaveTextContent("2");
});

it("hides retained WS positions after REST denies access until a complete authorized read succeeds", async () => {
  render(<Page />);
  expect(await screen.findByTestId("map-latitude")).toHaveTextContent("2");
  jest
    .mocked(riderService.getAll)
    .mockRejectedValueOnce(
      Object.assign(new Error("private forbidden response"), { status: 403 }),
    );
  fireEvent.click(screen.getByRole("button", { name: /actualizar/i }));
  expect(await screen.findByRole("dialog")).toHaveTextContent(
    "Verifica tu sesión y permisos",
  );
  expect(screen.getByTestId("map-latitude")).toBeEmptyDOMElement();
  fireEvent.click(
    within(screen.getByRole("dialog")).getByRole("button", { name: "Cerrar" }),
  );
  jest
    .mocked(riderService.getAll)
    .mockRejectedValueOnce(new Error("network unavailable"));
  fireEvent.click(screen.getByRole("button", { name: /actualizar/i }));
  await screen.findByRole("dialog");
  expect(screen.getByTestId("map-latitude")).toBeEmptyDOMElement();
  fireEvent.click(
    within(screen.getByRole("dialog")).getByRole("button", { name: "Cerrar" }),
  );
  jest
    .mocked(riderService.getAll)
    .mockResolvedValueOnce([row(3, "2026-10-27T11:00:00Z")] as never);
  fireEvent.click(screen.getByRole("button", { name: /actualizar/i }));
  await waitFor(() =>
    expect(screen.getByTestId("map-latitude")).toHaveTextContent("3"),
  );
});
it.each(["SUPERADMIN", "GERENTE", "OPERADOR"] as const)(
  "uses real sources and has no simulation controls for %s",
  async (role) => {
    useAuthStore.setState({ user: { ...profile, role } });
    render(<Page />);
    expect(await screen.findByTestId("map-latitude")).toHaveTextContent("2");
    expect(
      screen.queryByRole("button", { name: /simul/i }),
    ).not.toBeInTheDocument();
    expect(screen.getByText("Coordenadas recibidas: 2, 2")).toBeInTheDocument();
    expect(screen.getByText(/27\/10\/2026/)).toHaveTextContent("06:00:00");
    expect(
      screen.getByText(/catálogo consultado en páginas de 50/),
    ).toBeInTheDocument();
  },
);
it.each(["CLIENTE", "AUDITOR", "REPARTIDOR"] as const)(
  "does not mount map data for %s",
  (role) => {
    useAuthStore.setState({ user: { ...profile, role } });
    render(<Page />);
    expect(riderService.getAll).not.toHaveBeenCalled();
    expect(orderService.getAll).not.toHaveBeenCalled();
    expect(screen.queryByTestId("map-latitude")).not.toBeInTheDocument();
  },
);
it("does not mount map data without a verified account", () => {
  useAuthStore.setState({ user: null, isAuthenticated: false });
  render(<Page />);
  expect(riderService.getAll).not.toHaveBeenCalled();
  expect(screen.getByText(/Inicia sesión/)).toBeInTheDocument();
});
it("filters both the received list and map without additional requests", async () => {
  render(<Page />);
  await screen.findByTestId("map-latitude");
  fireEvent.change(screen.getByRole("textbox", { name: "Buscar repartidor" }), {
    target: { value: "no-match" },
  });
  expect(screen.getByTestId("map-latitude")).toBeEmptyDOMElement();
  expect(screen.queryByRole("article")).not.toBeInTheDocument();
  expect(riderService.getAll).toHaveBeenCalledTimes(1);
  fireEvent.change(screen.getByRole("textbox", { name: "Buscar repartidor" }), {
    target: { value: "" },
  });
  expect(screen.getByTestId("map-latitude")).toHaveTextContent("2");
  fireEvent.change(screen.getByRole("combobox", { name: "Disponibilidad" }), {
    target: { value: "OFFLINE" },
  });
  expect(screen.getByTestId("map-latitude")).toBeEmptyDOMElement();
  expect(riderService.getAll).toHaveBeenCalledTimes(1);
});
it("preserves filters on metadata refresh and clears them when the verified identity changes", async () => {
  render(<Page />);
  await screen.findByTestId("map-latitude");
  const search = screen.getByRole("textbox", { name: "Buscar repartidor" });
  fireEvent.change(search, { target: { value: "no-match" } });
  await React.act(async () => {
    useAuthStore.setState({
      user: { ...profile, first_name: "Updated metadata" },
    });
  });
  expect(search).toHaveValue("no-match");
  expect(riderService.getAll).toHaveBeenCalledTimes(1);
  await React.act(async () =>
    useAuthStore.setState({
      user: { ...profile, id: "owner-b" },
      sessionRevision: 2,
    }),
  );
  await screen.findByTestId("map-latitude");
  expect(
    screen.getByRole("textbox", { name: "Buscar repartidor" }),
  ).toHaveValue("");
  expect(riderService.getAll).toHaveBeenCalledTimes(2);
});
it("never invents an empty result after an initial read error", async () => {
  jest
    .mocked(riderService.getAll)
    .mockRejectedValueOnce(Error("PRIVATE_DETAIL"));
  render(<Page />);
  const modal = await screen.findByRole("dialog");
  expect(modal).not.toHaveTextContent("PRIVATE_DETAIL");
  fireEvent.click(within(modal).getByRole("button", { name: "Cerrar" }));
  expect(
    screen.getByText("Aún no hay una consulta completa de ubicaciones."),
  ).toBeInTheDocument();
  expect(
    screen.queryByText(
      "La consulta no contiene repartidores con ubicación representable.",
    ),
  ).not.toBeInTheDocument();
});
it("does not substitute a demonstration renderer when the old google_maps flag is set", async () => {
  process.env.NEXT_PUBLIC_MAP_PROVIDER = "google_maps";
  render(<Page />);
  expect(await screen.findByTestId("map-latitude")).toHaveTextContent("2");
  expect(screen.getByText("Visor OpenStreetMap")).toBeInTheDocument();
  expect(screen.queryByText(/Vista Previa/)).not.toBeInTheDocument();
  delete process.env.NEXT_PUBLIC_MAP_PROVIDER;
});
it("retires an old refresh after raw credentials change and only reads once for the new scope", async () => {
  render(<Page />);
  await screen.findByTestId("map-latitude");
  localStorage.setItem("access_token", "raw-next-owner");
  localStorage.setItem("refresh_token", "raw-next-refresh");
  fireEvent.click(screen.getByRole("button", { name: /actualizar/i }));
  await waitFor(() => expect(riderService.getAll).toHaveBeenCalledTimes(2));
  expect(orderService.getAll).toHaveBeenCalledTimes(2);
});

it.each([
  { isAuthenticated: false, active: true },
  { isAuthenticated: true, active: false },
])(
  "does not query private map sources for an unverified or disabled account: %j",
  ({ isAuthenticated, active }) => {
    useAuthStore.setState({
      user: { ...profile, is_active: active },
      isAuthenticated,
    });
    render(<Page />);
    expect(riderService.getAll).not.toHaveBeenCalled();
    expect(screen.queryByTestId("map-latitude")).not.toBeInTheDocument();
  },
);
it("does not reopen a dismissed recurring polling error until a successful read recovers", async () => {
  jest.useFakeTimers();
  try {
    render(<Page />);
    await screen.findByTestId("map-latitude");
    jest.mocked(riderService.getAll).mockRejectedValue(Error("NETWORK"));
    fireEvent.click(screen.getByRole("button", { name: "Actualizar" }));
    fireEvent.click(
      within(await screen.findByRole("dialog")).getByRole("button", {
        name: "Cerrar",
      }),
    );
    await React.act(async () => {
      jest.advanceTimersByTime(60000);
    });
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(riderService.getAll).toHaveBeenCalledTimes(3);
    jest
      .mocked(riderService.getAll)
      .mockResolvedValueOnce([row(3, "2026-10-27T11:00:00Z")] as never);
    fireEvent.click(screen.getByRole("button", { name: "Actualizar" }));
    await waitFor(() =>
      expect(screen.getByTestId("map-latitude")).toHaveTextContent("3"),
    );
    fireEvent.click(screen.getByRole("button", { name: "Actualizar" }));
    expect(await screen.findByRole("dialog")).toHaveTextContent(
      "No se pudo actualizar el mapa",
    );
  } finally {
    cleanup();
    jest.useRealTimers();
  }
});

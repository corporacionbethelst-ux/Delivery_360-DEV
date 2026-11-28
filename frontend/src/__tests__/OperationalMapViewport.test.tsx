import "@testing-library/jest-dom";
import { act, cleanup, render, screen, within } from "@testing-library/react";
import { DeliveryMap } from "@/components/maps/DeliveryMap";
import LiveTrackingMap from "@/components/maps/LiveTrackingMap";
jest.mock("react-dom/server", () => require("react-dom/server.node"));
const mockMap = { fitBounds: jest.fn(), invalidateSize: jest.fn() };
jest.mock("react-leaflet", () => ({
  useMap: () => mockMap,
  MapContainer: ({ children, center, zoom }: any) => (
    <div
      data-testid="viewport"
      data-center={JSON.stringify(center)}
      data-zoom={zoom}
    >
      {children}
    </div>
  ),
  TileLayer: () => null,
  Marker: ({ children, position }: any) => (
    <div data-testid="point" data-position={JSON.stringify(position)}>
      {children}
    </div>
  ),
  Popup: ({ children }: any) => <div>{children}</div>,
}));
jest.mock("leaflet", () => ({
  __esModule: true,
  default: {
    icon: () => ({}),
    divIcon: () => ({}),
    Marker: { prototype: { options: {} } },
  },
}));
beforeEach(() => {
  jest.clearAllMocks();
  jest.useFakeTimers();
});
afterEach(() => {
  cleanup();
  jest.useRealTimers();
});
const rider = {
  id: "r",
  name: "Received rider",
  lat: 0,
  lng: 0,
  status: "ONLINE" as const,
  lastUpdate: "Fecha conservada",
};
it("an empty map centers on Caracas and never creates a default rider point", () => {
  render(<DeliveryMap riders={[]} orders={[]} />);
  expect(screen.getByTestId("viewport")).toHaveAttribute(
    "data-center",
    "[10.4806,-66.9036]",
  );
  expect(screen.queryByTestId("point")).not.toBeInTheDocument();
});
it("represents the exact supplied coordinate, including zero, and fits only those points", () => {
  render(<DeliveryMap riders={[rider]} orders={[]} />);
  expect(screen.getByTestId("point")).toHaveAttribute("data-position", "[0,0]");
  expect(
    within(screen.getByTestId("point")).getByText("En línea", { exact: true }),
  ).toBeInTheDocument();
  act(() => jest.advanceTimersByTime(100));
  expect(mockMap.fitBounds).toHaveBeenCalledWith([[0, 0]], {
    padding: [50, 50],
  });
});
it("retires pending viewport callbacks when the private map unmounts", () => {
  const view = render(<DeliveryMap riders={[rider]} orders={[]} />);
  view.unmount();
  act(() => jest.advanceTimersByTime(100));
  expect(mockMap.fitBounds).not.toHaveBeenCalled();
  expect(mockMap.invalidateSize).not.toHaveBeenCalled();
});
it("keeps a valid explicit zero camera and clamps invalid zoom to its default", () => {
  render(<DeliveryMap riders={[]} orders={[]} center={[0, 0]} zoom={100} />);
  expect(screen.getByTestId("viewport")).toHaveAttribute(
    "data-center",
    "[0,0]",
  );
  expect(screen.getByTestId("viewport")).toHaveAttribute("data-zoom", "13");
});
it("the compatibility renderer uses actual received points instead of a simulated background", () => {
  render(
    <LiveTrackingMap
      riders={[
        {
          id: "legacy",
          first_name: "Legacy",
          last_name: "Rider",
          status: "OCUPADO" as never,
          lat: 10.5,
          lng: -66.9,
          isOnline: true,
        },
      ]}
    />,
  );
  expect(screen.getByTestId("point")).toHaveAttribute(
    "data-position",
    "[10.5,-66.9]",
  );
  expect(
    screen.queryByText(/Vista Previa|Instalar leaflet/),
  ).not.toBeInTheDocument();
});

it.each([
  ["BUSY", "Con orden"],
  ["OFFLINE", "Desconectado"],
] as const)(
  "the geographic popup describes received %s state without inferring availability",
  (status, label) => {
    render(<DeliveryMap riders={[{ ...rider, status }]} orders={[]} />);
    expect(
      within(screen.getByTestId("point")).getByText(label, { exact: true }),
    ).toBeInTheDocument();
  },
);

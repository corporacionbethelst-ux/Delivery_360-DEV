import "@testing-library/jest-dom";
import { fireEvent, render, screen } from "@testing-library/react";
import { OrderReadControl } from "@/components/orders/OrderReadControl";
it("shows a bounded-wait status without offering a cancellation that would bypass the server pause", () => {
  const cancel = jest.fn();
  const v = render(<OrderReadControl busy={false} waitSeconds={3} cancel={cancel}/>);
  expect(screen.getByRole("region", { name: "Pausa de consulta de órdenes" })).toHaveTextContent("3 s");
  expect(screen.queryByRole("button")).not.toBeInTheDocument(); expect(cancel).not.toHaveBeenCalled();
  expect(screen.getByRole("status")).toHaveAttribute("aria-live", "off");
  v.rerender(<OrderReadControl busy={false} waitSeconds={0} cancel={cancel}/>);
  expect(screen.queryByRole("region")).not.toBeInTheDocument(); expect(cancel).not.toHaveBeenCalled();
});
it("a pending transport keeps its own explicit cancel control", () => {
  const cancel = jest.fn();
  render(<OrderReadControl busy exporting cancel={cancel}/>);
  expect(screen.getByRole("status")).toHaveTextContent("Preparando exportación");
  fireEvent.click(screen.getByRole("button", { name: "Cancelar consulta" }));
  expect(cancel).toHaveBeenCalledTimes(1);
});

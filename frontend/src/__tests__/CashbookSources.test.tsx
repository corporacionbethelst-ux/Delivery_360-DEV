import { render,screen,fireEvent,within } from "@testing-library/react";
import { CashbookSources } from "@/components/financial/CashbookSources";
import { cashReport,cashRows } from "../../test-utils/customer-cashbook-fixtures";
it("labels all-source scope and keeps local search separate from the export action", () => {
  const onExport=jest.fn();
  render(<CashbookSources report={cashReport()} onExport={onExport}/>);
  const panel=screen.getByRole("region",{name:"Resumen por caja y cuenta"});
  expect(panel).toHaveTextContent("2 movimientos en el snapshot");
  fireEvent.change(within(panel).getByLabelText("Buscar caja/cuenta en este resumen"),{target:{value:"missing"}});
  expect(within(panel).queryAllByRole("article")).toHaveLength(0);
  expect(panel).toHaveTextContent("0 de 2 grupos");
  fireEvent.click(within(panel).getByRole("button",{name:"Exportar resumen por caja"}));
  expect(onExport).toHaveBeenCalledTimes(1);
});
it("paginates groups independently of the original cashbook and resets search to page one", () => {
  const rows=Array.from({length:121},(_,i)=>({...cashRows[1],key:"COBRO:"+i,source_key:"CAJA "+String(i).padStart(3,"0")}));
  render(<CashbookSources report={cashReport(rows)} onExport={jest.fn()}/>);
  const panel=screen.getByRole("region",{name:"Resumen por caja y cuenta"});
  expect(within(panel).getAllByRole("article")).toHaveLength(50);
  fireEvent.click(within(panel).getByRole("button",{name:"Cajas siguientes"}));
  expect(panel).toHaveTextContent("Página 2 de 3");
  fireEvent.change(within(panel).getByLabelText("Buscar caja/cuenta en este resumen"),{target:{value:"CAJA 120"}});
  expect(within(panel).getAllByRole("article")).toHaveLength(1);
  expect(panel).toHaveTextContent("Página 1 de 1");
});
it("distinguishes an empty snapshot from an empty local search", () => {
  render(<CashbookSources report={cashReport([])} onExport={jest.fn()}/>);
  expect(screen.getByRole("status")).toHaveTextContent("Sin cajas/cuentas con movimientos verificados");
  expect(screen.queryByRole("article")).not.toBeInTheDocument();
});

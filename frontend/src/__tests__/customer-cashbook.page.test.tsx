import {
  render,
  screen,
  fireEvent,
  waitFor,
  act,
} from "@testing-library/react";
import CustomerCashbookPage from "@/app/(dashboard)/manager/financial/customer-cashbook/page";
import { cashReport } from "../../test-utils/customer-cashbook-fixtures";
import { customerCashbookService } from "@/services/customer-cashbook.service";
import { downloadCSV } from "@/lib/csv-export";
const mockReplace = jest.fn();
let mockRole = "AUDITOR";
let mockCurrent = true;
jest.mock("next/navigation", () => ({
  useRouter: () => ({ replace: mockReplace }),
}));
jest.mock("@/stores/authStore", () => {
  const state = () => ({ isAuthenticated:true,sessionRevision:1,user:{id:"staff",role:mockRole,is_active:true} });
  return { useAuthStore:Object.assign((select?: any) => select ? select(state()) : state(),{getState:state}) };
});
jest.mock("@/lib/auth-session", () => ({
  getCredentialGeneration: () => 0,
  onCredentialsChanged: () => () => {},
}));
jest.mock("@/lib/private-task", () => ({
  capturePrivateTask: () => ({
    generation: 0,
    assertCurrent: () => {
      if (!mockCurrent) throw new Error("session");
    },
    isCurrent: () => mockCurrent,
  }),
}));
jest.mock("@/services/customer-cashbook.service", () => ({
  customerCashbookService: { report: jest.fn() },
}));
jest.mock("@/lib/csv-export", () => ({ downloadCSV: jest.fn() }));
jest.mock("@/lib/feedback", () => ({ toast: { info: jest.fn() } }));
beforeEach(() => {
  jest.resetAllMocks();
  mockRole = "AUDITOR";
  mockCurrent = true;
  (customerCashbookService.report as jest.Mock).mockResolvedValue(cashReport());
});
it("allows auditor read access, exports all loaded rows and clears results on filter edits", async () => {
  render(<CustomerCashbookPage />);
  await screen.findByRole("region", { name: "Libro confirmado" });
  fireEvent.click(
    screen.getByRole("button", { name: "Exportar CSV completo" }),
  );
  expect(downloadCSV).toHaveBeenCalledWith(
    expect.arrayContaining([
      expect.objectContaining({ kind: "COBRO" }),
      expect.objectContaining({ kind: "DEVOLUCION" }),
    ]),
    expect.any(String),
  );
  fireEvent.change(screen.getByLabelText("Moneda recibida", { exact: true }), {
    target: { value: "VES" },
  });
  expect(
    screen.queryByRole("region", { name: "Libro confirmado" }),
  ).not.toBeInTheDocument();
  expect(
    screen.getByRole("button", { name: "Exportar CSV completo" }),
  ).toBeDisabled();
  fireEvent.click(screen.getByRole("button", { name: "Aplicar consulta" }));
  await screen.findByRole("region", { name: "Libro confirmado" });
  expect(customerCashbookService.report).toHaveBeenLastCalledWith({
    date_from: "2026-11-14",
    date_to: "2026-11-14",
    currency: "VES",
    method: undefined,
    source_key: undefined,
  });
});
it("distinguishes a failed request from a confirmed empty report", async () => {
  (customerCashbookService.report as jest.Mock).mockRejectedValueOnce(
    new Error("Servicio temporalmente no disponible"),
  );
  render(<CustomerCashbookPage />);
  expect(await screen.findByRole("alert")).toHaveTextContent(
    "Servicio temporalmente no disponible",
  );
  fireEvent.click(screen.getByRole("button",{name:"Cerrar aviso del libro"}));
  expect(
    screen.getByRole("button", { name: "Exportar CSV completo" }),
  ).toBeDisabled();
  (customerCashbookService.report as jest.Mock).mockResolvedValue(
    cashReport([]),
  );
  fireEvent.click(screen.getByRole("button", { name: "Aplicar consulta" }));
  await screen.findByText("No hay movimientos verificados para estos filtros.");
  expect(
    screen.getByRole("button", { name: "Exportar CSV completo" }),
  ).toBeEnabled();
});
it("does not restore an old request after filters are edited", async () => {
  let resolve!: (v: ReturnType<typeof cashReport>) => void;
  (customerCashbookService.report as jest.Mock).mockReturnValue(
    new Promise((r) => {
      resolve = r;
    }),
  );
  render(<CustomerCashbookPage />);
  fireEvent.change(screen.getByLabelText("Caja o cuenta", { exact: true }), {
    target: { value: "CAJA NUEVA" },
  });
  await act(async () => {
    resolve(cashReport());
  });
  expect(
    screen.queryByRole("region", { name: "Libro confirmado" }),
  ).not.toBeInTheDocument();
  expect(
    screen.getByRole("button", { name: "Exportar CSV completo" }),
  ).toBeDisabled();
});
it("rejects an operator before requesting private financial data", async () => {
  mockRole = "OPERADOR";
  render(<CustomerCashbookPage />);
  await waitFor(() => expect(mockReplace).toHaveBeenCalledWith("/login"));
  expect(customerCashbookService.report).not.toHaveBeenCalled();
});

it("shows the server guidance when a range cannot be exported completely", async () => {
  (customerCashbookService.report as jest.Mock).mockRejectedValue({
    response: {
      status: 409,
      data: { detail: "El rango supera 5000 movimientos; reduce las fechas" },
    },
  });
  render(<CustomerCashbookPage />);
  expect(await screen.findByRole("alert")).toHaveTextContent(
    "reduce las fechas",
  );
  fireEvent.click(screen.getByRole("button",{name:"Cerrar aviso del libro"}));
  expect(
    screen.getByRole("button", { name: "Exportar CSV completo" }),
  ).toBeDisabled();
});

it("exports every source group even when the summary's local search hides all cards", async () => {
  render(<CustomerCashbookPage/>);
  await screen.findByRole("region",{name:"Libro confirmado"});
  fireEvent.change(screen.getByLabelText("Buscar caja/cuenta en este resumen"),{target:{value:"NO MATCH"}});
  fireEvent.click(screen.getByRole("button",{name:"Exportar resumen por caja"}));
  expect(downloadCSV).toHaveBeenCalledTimes(1);
  const rows=jest.mocked(downloadCSV).mock.calls[0][0];
  expect(rows).toHaveLength(2);
  expect(rows).toEqual(expect.arrayContaining([expect.objectContaining({source_key:"CAJA PRINCIPAL",collection_original:"0.75",movimientos_origen:2}),expect.objectContaining({source_key:"CAJA DEVOLUCIONES",net_original:"-0.01"})]));
});
it("blocks a retained financial export when the live role changes before rerender", async () => {
  render(<CustomerCashbookPage/>);
  await screen.findByRole("region",{name:"Libro confirmado"});
  mockRole="OPERADOR";
  fireEvent.click(screen.getByRole("button",{name:"Exportar resumen por caja"}));
  fireEvent.click(screen.getByRole("button",{name:"Exportar CSV completo"}));
  expect(downloadCSV).not.toHaveBeenCalled();
});
it("shows a centered financial error and revalidates by an explicit read", async () => {
  jest.mocked(customerCashbookService.report).mockRejectedValueOnce(new Error("unavailable"));
  render(<CustomerCashbookPage/>);
  const dialog=await screen.findByRole("dialog",{name:"Revisa la consulta del libro"});
  expect(dialog).toHaveTextContent("unavailable");
  jest.mocked(customerCashbookService.report).mockResolvedValueOnce(cashReport());
  fireEvent.click(screen.getByRole("button",{name:"Volver a consultar el libro"}));
  await screen.findByRole("region",{name:"Libro confirmado"});
  expect(downloadCSV).not.toHaveBeenCalled();
});

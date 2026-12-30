import { render,screen,fireEvent } from "@testing-library/react";
import { PhaseTwoAcceptanceGuide } from "@/components/acceptance/PhaseTwoAcceptanceGuide";
import { initialResults } from "@/lib/local-acceptance";
import { isPhaseTwoCase } from "@/lib/phase-two-acceptance";
it("shows five financial routes and navigation only, with explicit responsible review",()=>{
  const onFocus=jest.fn(),onShowAll=jest.fn(),onSelect=jest.fn();
  const {container}=render(<PhaseTwoAcceptanceGuide results={initialResults()} focused={false} onSelect={onSelect} onFocus={onFocus} onShowAll={onShowAll}/>);
  expect(screen.getByTestId("phase-two-declared-count")).toHaveTextContent("0/5");
  expect(container.querySelectorAll("[data-phase-two-case]")).toHaveLength(5);
  fireEvent.click(screen.getByRole("button",{name:"Trabajar fase 2 · 5 casos"}));expect(onFocus).toHaveBeenCalledTimes(1);
  fireEvent.click(screen.getByRole("button",{name:"Revisar siguiente de fase 2"}));expect(onSelect).toHaveBeenCalledWith("fin.bcv");
  fireEvent.click(screen.getByRole("button",{name:"Volver a los 15 casos"}));expect(onShowAll).toHaveBeenCalledTimes(1);
  expect(screen.getByRole("region",{name:"Control de fase 2"})).toHaveTextContent("no acreditan aceptación administrativa");
});
it("keeps all five passes as declarations instead of acceptance or bank confirmation",()=>{
  render(<PhaseTwoAcceptanceGuide results={initialResults().map(row=>({...row,status:isPhaseTwoCase(row.id)?"passed" as const:row.status}))} focused onSelect={jest.fn()} onFocus={jest.fn()} onShowAll={jest.fn()}/>);
  expect(screen.getByTestId("phase-two-declared-count")).toHaveTextContent("5/5");
  expect(screen.queryByRole("button",{name:"Revisar siguiente de fase 2"})).not.toBeInTheDocument();
  expect(screen.getByRole("region",{name:"Control de fase 2"})).toHaveTextContent("finance.acceptance sigue pendiente");
});

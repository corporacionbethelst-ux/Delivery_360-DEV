import {act,fireEvent,render,screen,waitFor} from "@testing-library/react";
import Riders from "@/app/(dashboard)/manager/fleet/riders/page";
import Vehicles from "@/app/(dashboard)/manager/fleet/vehicles/page";
import Zones from "@/app/(dashboard)/manager/fleet/zones/page";
import {riderService} from "@/services/rider.service";
import {vehicleService} from "@/services/vehicle.service";
import {zoneService} from "@/services/zone.service";
import {zoneTariffService} from "@/services/zone-tariff.service";
import {clearStoredTokens,storeTokens} from "@/lib/auth-session";
import {toast} from "@/lib/feedback";
let mockRole="GERENTE",mockAuthenticated=true;
const mockRouter={push:jest.fn(),replace:jest.fn(),back:jest.fn()};
jest.mock("next/navigation",()=>({useRouter:()=>mockRouter}));
jest.mock("@/stores/authStore",()=>({useAuthStore:()=>({isAuthenticated:mockAuthenticated,user:{id:"11111111-1111-4111-8111-111111111111",role:mockRole}})}));
jest.mock("@/lib/feedback",()=>({toast:{success:jest.fn(),info:jest.fn(),error:jest.fn()},showAlert:jest.fn()}));
jest.mock("@/services/rider.service",()=>({riderService:{getAll:jest.fn()}}));
jest.mock("@/services/vehicle.service",()=>({vehicleService:{getAll:jest.fn(),deactivate:jest.fn(),getById:jest.fn()}}));
jest.mock("@/services/zone.service",()=>({zoneService:{getAll:jest.fn(),getById:jest.fn(),create:jest.fn(),deleteWithReceipt:jest.fn(),getDeletionReceipt:jest.fn()}}));
jest.mock("@/services/zone-tariff.service",()=>({zoneTariffService:{getMany:jest.fn()}}));
const id="123e4567-e89b-42d3-a456-426614174000";
const zone={id,name:"Late294",code:"L294",metadata_revision:"a".repeat(64),description:null,estimated_time_min:30,is_priority:false,is_active:true,color_hex:"#3b82f6",center_lat:null,center_lng:null,riders_count:0,active_orders_count:0,created_at:"2026-01-01"};
const vehicle={id,plate:"Late294",type:"MOTO",status:"ACTIVO",year:2026,model:"Late294",color:"Azul",created_at:"2026-01-01",edit_revision:"a".repeat(64)};
const views=[{name:"riders",Page:Riders,service:jest.mocked(riderService).getAll,row:{id,first_name:"Late294",last_name:"",status:"ACTIVO"}}, {name:"vehicles",Page:Vehicles,service:jest.mocked(vehicleService).getAll,row:vehicle}, {name:"zones",Page:Zones,service:jest.mocked(zoneService).getAll,row:zone}];
function pending<T>(){let resolve!:(v:T)=>void,reject!:(e:Error)=>void;const promise=new Promise<T>((yes,no)=>{resolve=yes;reject=no});return{promise,resolve,reject};}
beforeEach(()=>{jest.clearAllMocks();mockRole="GERENTE";mockAuthenticated=true;clearStoredTokens();storeTokens({access_token:"pages294",refresh_token:"refresh294"});Object.defineProperty(globalThis.crypto,"randomUUID",{configurable:true,value:()=>"22222222-2222-4222-8222-222222222222"});for(const v of views)v.service.mockResolvedValue([] as never);jest.mocked(zoneTariffService).getMany.mockResolvedValue({});});
afterEach(()=>{clearStoredTokens();jest.useRealTimers();});
for(const {name,Page,service,row} of views){
 it(name+": cancellation aborts a hung request and admits a manual replacement",async()=>{
  const old=pending<unknown[]>();service.mockReturnValueOnce(old.promise as never);render(<Page/>);
  fireEvent.click(await screen.findByRole("button",{name:"Cancelar consulta"}));const args=service.mock.calls[0] as unknown[];const signal=args[args.length-1] as AbortSignal;expect(signal.aborted).toBe(true);
  const label=name==="riders"?"repartidores":name==="vehicles"?"vehículos":"zonas";
  expect(screen.getByText(`Consulta de ${label} no confirmada. Pulsa Actualizar para consultar.`)).toBeInTheDocument();
  expect(screen.queryByText(/No se encontraron (vehículos|zonas)/)).not.toBeInTheDocument();
  expect(screen.getByRole("button",{name:"Actualizar"})).toBeEnabled();fireEvent.click(screen.getByRole("button",{name:"Actualizar"}));await waitFor(()=>expect(service).toHaveBeenCalledTimes(2));
  await act(async()=>{old.resolve([row]);});expect(screen.queryByText(`Consulta de ${label} no confirmada. Pulsa Actualizar para consultar.`)).not.toBeInTheDocument();expect(screen.queryByText("Late294")).not.toBeInTheDocument();expect(screen.queryByRole("button",{name:"Cancelar consulta"})).not.toBeInTheDocument();expect(toast.info).toHaveBeenCalledTimes(1);
 });
 it(name+": the total deadline releases UI even when transport never settles",async()=>{
  jest.useFakeTimers();const old=pending<unknown[]>();service.mockReturnValueOnce(old.promise as never);render(<Page/>);await act(async()=>{});
  act(()=>jest.advanceTimersByTime(30000));expect(screen.getByText(/superó los 30 segundos/)).toBeInTheDocument();expect(screen.getByRole("button",{name:"Actualizar"})).toBeEnabled();expect(screen.queryByRole("button",{name:"Cancelar consulta"})).not.toBeInTheDocument();
  fireEvent.click(screen.getByRole("button",{name:"Actualizar"}));await act(async()=>{});expect(service).toHaveBeenCalledTimes(2);await act(async()=>old.resolve([row]));expect(screen.queryByText("Late294")).not.toBeInTheDocument();
 });
 it(name+": unmount cancels transport and suppresses late failures",async()=>{
  const old=pending<unknown[]>();service.mockReturnValueOnce(old.promise as never);const {unmount}=render(<Page/>);await screen.findByRole("button",{name:"Cancelar consulta"});const args=service.mock.calls[0] as unknown[];unmount();expect((args[args.length-1] as AbortSignal).aborted).toBe(true);await act(async()=>old.reject(new Error("private-late-failure294")));expect(toast.error).not.toHaveBeenCalled();
 });
 it(name+": credential replacement immediately aborts the old request",async()=>{
  const old=pending<unknown[]>();service.mockReturnValueOnce(old.promise as never);render(<Page/>);await screen.findByRole("button",{name:"Cancelar consulta"});const args=service.mock.calls[0] as unknown[];
  act(()=>{clearStoredTokens();storeTokens({access_token:"other294",refresh_token:"other-refresh294"});});expect((args[args.length-1] as AbortSignal).aborted).toBe(true);await act(async()=>old.resolve([row]));expect(screen.queryByText("Late294")).not.toBeInTheDocument();
 });
 it(name+": rejected roles do not read the catalog",async()=>{
  mockRole="REPARTIDOR";render(<Page/>);await waitFor(()=>expect(mockRouter.replace).toHaveBeenCalledWith("/login"));expect(service).not.toHaveBeenCalled();
 });
}
it("vehicles: Operator keeps read access without unsupported mutations or manager-only inventory",async()=>{
 mockRole="OPERADOR";jest.mocked(vehicleService).getAll.mockResolvedValue([vehicle] as never);render(<Vehicles/>);await screen.findByText("Solo consulta");expect(screen.getByText("Solo consulta")).toBeInTheDocument();expect(screen.queryByRole("button",{name:"Registrar Vehículo"})).not.toBeInTheDocument();expect(screen.queryByRole("link",{name:"Inventario completo y totales"})).not.toBeInTheDocument();expect(screen.queryByRole("link",{name:"Registrar con comprobante recuperable"})).not.toBeInTheDocument();expect(screen.queryByRole("button",{name:/Acciones de vehículo/})).not.toBeInTheDocument();
});
it("zones: cancelling tariffs preserves the confirmed operational catalog",async()=>{
 jest.mocked(zoneService).getAll.mockResolvedValue([zone] as never);const tariffs=pending<Record<string,never>>();jest.mocked(zoneTariffService).getMany.mockReturnValueOnce(tariffs.promise);render(<Zones/>);await screen.findByRole("article",{name:"Zona Late294"});fireEvent.click(screen.getByRole("button",{name:"Cancelar consulta"}));expect(screen.getByText(/Consulta de tarifas cancelada/)).toBeInTheDocument();expect(screen.getByRole("article",{name:"Zona Late294"})).toBeInTheDocument();const args=jest.mocked(zoneTariffService).getMany.mock.calls[0];expect(args[1]!.aborted).toBe(true);await act(async()=>tariffs.resolve({}));expect(screen.getByText(/Consulta de tarifas cancelada/)).toBeInTheDocument();
});
it("zones: tariff stage shares the catalog deadline instead of starting another 30 seconds",async()=>{
 jest.useFakeTimers();const catalog=pending<unknown[]>(),tariffs=pending<Record<string,never>>();jest.mocked(zoneService).getAll.mockReturnValueOnce(catalog.promise as never);jest.mocked(zoneTariffService).getMany.mockReturnValueOnce(tariffs.promise);render(<Zones/>);act(()=>jest.advanceTimersByTime(20000));await act(async()=>catalog.resolve([zone]));act(()=>jest.advanceTimersByTime(10000));expect(screen.getByText(/No se pudieron confirmar las tarifas USD dentro de los 30 segundos/)).toBeInTheDocument();expect(screen.getByRole("article",{name:"Zona Late294"})).toBeInTheDocument();expect(screen.queryByRole("button",{name:"Cancelar consulta"})).not.toBeInTheDocument();await act(async()=>tariffs.resolve({}));
});

import { api } from "@/lib/api";
import { vehicleService } from "@/services/vehicle.service";
import { riderService } from "@/services/rider.service";
import { zoneService } from "@/services/zone.service";
import { zoneTariffService } from "@/services/zone-tariff.service";
import { storeTokens, clearStoredTokens } from "@/lib/auth-session";
jest.mock("@/lib/api", () => ({api:{get:jest.fn(),put:jest.fn(),post:jest.fn(),patch:jest.fn(),delete:jest.fn()}}));
const id="11111111-1111-4111-8111-111111111111";
beforeEach(()=>{jest.clearAllMocks();clearStoredTokens();storeTokens({access_token:"signal294",refresh_token:"signal-refresh294"});jest.mocked(api.get).mockResolvedValue([]);});
afterEach(()=>clearStoredTokens());
it("rider catalog forwards the exact cancellation signal through its validated reader",async()=>{
 const controller=new AbortController();await riderService.getAll(controller.signal);expect(api.get).toHaveBeenCalledWith("/riders",{signal:controller.signal});
});
it("vehicle catalog keeps normalized filters and forwards its signal",async()=>{
 const controller=new AbortController();await vehicleService.getAll({type:"ALL",search:"  Ab  ",limit:500},controller.signal);expect(api.get).toHaveBeenCalledWith("/vehicles",{params:{search:"Ab",limit:500},signal:controller.signal});
});
it("zone catalog keeps pagination and forwards its signal",async()=>{
 const controller=new AbortController();await zoneService.getAll({limit:100,page:1},controller.signal);expect(api.get).toHaveBeenCalledWith("/zones",{params:{limit:100,page:1},signal:controller.signal});
});
it("dependent tariff batch uses the same signal and still validates exact USD responses",async()=>{
 const controller=new AbortController();const tariff={version:1,scope:"zone_usd_tariff",zone_id:id,revision:0,currency:null,base_usd:null,per_km_usd:null,updated_at:null,updated_by:null,application:"zone_configuration_only"};jest.mocked(api.get).mockResolvedValue({version:1,scope:"zone_usd_tariffs",items:[tariff]});expect(await zoneTariffService.getMany([id],controller.signal)).toEqual({[id]:tariff});const [path,config]=jest.mocked(api.get).mock.calls[0];expect(path).toBe("/zones/tariffs/exact");expect(config?.signal).toBe(controller.signal);expect((config?.params as URLSearchParams).getAll("zone_ids")).toEqual([id]);
});

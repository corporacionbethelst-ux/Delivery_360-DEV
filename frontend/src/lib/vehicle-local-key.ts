import { parseAcceptanceJson } from "@/lib/acceptance-file";
import {
  makeVehicleCreationKey,
  readVehicleCreationKey,
} from "@/lib/vehicle-creation-receipt";
/** Same minimal v1 key file; no draft, receipt, credentials or network requests. */
export function serializeVehicleLookupFile(
  actor: string,
  key: string,
): { contents: string } {
  return {
    contents:
      JSON.stringify(makeVehicleCreationKey(actor, key), null, 2) + "\n",
  };
}
export function readVehicleLookupFile(raw: unknown, actor: string): string {
  if (typeof raw !== "string" || raw.length > 4096)
    throw Error("Copia de clave no disponible");
  return readVehicleCreationKey(parseAcceptanceJson(raw), actor).request_key;
}

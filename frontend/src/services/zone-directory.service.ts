import { api } from "@/lib/api";
import {
  zoneQuery,
  zoneOffset,
  readZoneDirectory,
  type ZoneQuery,
} from "@/lib/zone-directory";
export async function fetchZoneDirectory(
  query: ZoneQuery,
  offset = 0,
  signal?: AbortSignal,
) {
  const q = zoneQuery(query),
    position = zoneOffset(offset);
  return readZoneDirectory(
    await api.get<unknown>("/zones/directory", {
      params: { ...q, offset: position, limit: 50 },
      signal,
    }),
    q,
    position,
  );
}

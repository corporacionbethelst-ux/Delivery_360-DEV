import { api } from "@/lib/api";
import {
  inventoryQuery,
  inventoryCursor,
  readInventory,
  type InventoryQuery,
} from "@/lib/vehicle-inventory";
export async function fetchInventory(
  query: InventoryQuery,
  cursor: string | null = null,
  signal?: AbortSignal,
) {
  const q = inventoryQuery(query);
  const position = inventoryCursor(cursor);
  const params = { ...q, limit: 50, ...(position ? { cursor: position } : {}) };
  return readInventory(
    await api.get<unknown>("/vehicles/inventory", { params, signal }),
    q,
    50,
  );
}

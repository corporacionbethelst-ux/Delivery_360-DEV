export interface Zone {
  id: string;
  metadata_revision?: string;
  name: string;
  code: string;
  description?: string | null;
  delivery_fee_base: number;
  cost_per_km: number;
  estimated_time_min: number;
  // FASE 3: Multiplicador de bono para repartidores
  bonus_multiplier?: number;
  is_priority: boolean;
  is_active: boolean;
  color_hex: string;
  center_lat?: number | null;
  center_lng?: number | null;
  riders_count: number;
  active_orders_count: number;
  created_at: string;
  updated_at?: string | null;
}

export type ZoneMetadataResponse = Required<Pick<Zone, "id" | "name" | "code" | "description" | "estimated_time_min" | "is_priority" | "is_active" | "color_hex" | "center_lat" | "center_lng" | "metadata_revision">>;

export interface ZoneCreateInput {
  name: string;
  code: string;
  description?: string | null;
  delivery_fee_base?: number;
  cost_per_km?: number;
  estimated_time_min: number;
  // FASE 3: Multiplicador de bono para repartidores (default 1.0)
  bonus_multiplier?: number;
  is_priority?: boolean;
  is_active?: boolean;
  color_hex?: string;
  center_lat?: number | null;
  center_lng?: number | null;
}

export type ZoneUpdateInput = Partial<ZoneCreateInput>;

export interface ZoneFilters {
  search?: string | null;
  active_only?: boolean | null;
  limit?: number | null;
  page?: number | null;
}

export interface ZoneDeletionReceipt {
  version: 1;
  request_key: string;
  actor_id: string;
  zone_id: string;
  metadata_revision: string;
  created_at: string;
  result: { id: string; message: "Zona eliminada exitosamente"; metadata_revision: string };
}

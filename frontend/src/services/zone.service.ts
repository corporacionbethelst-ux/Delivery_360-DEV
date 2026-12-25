import { readZoneDeletionReceipt } from '@/lib/zone-deletion-receipt';
import type { ZoneDeletionReceipt } from '@/types/zone';
import { apiDetail as formatApiDetail } from '@/lib/service-error';
import { api } from '@/lib/api';
import { AxiosError } from 'axios';
import { zoneMetadataIfMatch } from '@/lib/zone-metadata-revision';
import { Zone, ZoneCreateInput, ZoneFilters, ZoneUpdateInput, ZoneMetadataResponse } from '@/types/zone';

export type { Zone, ZoneCreateInput, ZoneFilters, ZoneUpdateInput } from '@/types/zone';

class ZoneServiceError extends Error {
  constructor(
    message: string,
    public status?: number,
    public code?: string
  ) {
    super(message);
    this.name = 'ZoneServiceError';
  }
}

const HEX_COLOR_RE = /^#[0-9a-fA-F]{6}$/;

const handleApiError = (error: unknown, context: string): never => {
  console.error(`[ZoneService] ${context}:`, { status: error instanceof AxiosError ? error.response?.status : undefined });

  if (error instanceof AxiosError) {
    const message = formatApiDetail(error.response?.data) || error.message || 'Error desconocido';
    const data = error.response?.data;
    const conflict = error.response?.status === 409 && [data?.detail, data?.message].some(
      value => value && typeof value === 'object' && value.code === 'ZONE_METADATA_CONFLICT'
    );
    throw new ZoneServiceError(message, error.response?.status, conflict ? 'ZONE_METADATA_CONFLICT' : error.code);
  }

  if (error instanceof Error) {
    throw new ZoneServiceError(error.message);
  }

  throw new ZoneServiceError('Error inesperado en el servicio de zonas');
};

const isValidUuid = (id: string): boolean => {
  const uuidRegex = /^[0-9a-f]{8}-[0-9a-f]{4}-[1-5][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i;
  return uuidRegex.test(id);
};

const sanitizePositiveInteger = (value: number | null | undefined, fallback: number, max: number): number => {
  if (!Number.isFinite(value)) return fallback;
  return Math.min(Math.max(Math.trunc(Number(value)), 1), max);
};

export const normalizeZoneFilters = (params?: Readonly<ZoneFilters>): Record<string, string | boolean | number> => {
  const clean: Record<string, string | boolean | number> = {};
  const search = params?.search?.trim();
  if (search) clean.search = search;
  if (params?.active_only === true) clean.active_only = true;
  if (params?.limit !== undefined && params.limit !== null) clean.limit = sanitizePositiveInteger(params.limit, 100, 500);
  if (params?.page !== undefined && params.page !== null) clean.page = sanitizePositiveInteger(params.page, 1, Number.MAX_SAFE_INTEGER);
  return clean;
};

const normalizeZonePayload = <T extends ZoneCreateInput | ZoneUpdateInput>(data: T): T => {
  const payload: any = { ...data };

  if (typeof payload.name === 'string') payload.name = payload.name.trim();
  if (typeof payload.code === 'string') payload.code = payload.code.trim().toUpperCase();
  if (typeof payload.description === 'string') payload.description = payload.description.trim() || null;
  if (typeof payload.color_hex === 'string') payload.color_hex = payload.color_hex.trim().toLowerCase();

  return payload;
};

const validateZonePayload = (data: ZoneCreateInput | ZoneUpdateInput, requireRequiredFields = false): void => {
  if (requireRequiredFields && (!data.name?.trim() || !data.code?.trim())) {
    throw new ZoneServiceError('Nombre y código son requeridos', 400);
  }

  if (data.delivery_fee_base !== undefined && (!Number.isFinite(data.delivery_fee_base) || data.delivery_fee_base < 0)) {
    throw new ZoneServiceError('La tarifa base no puede ser negativa', 400);
  }
  if (data.cost_per_km !== undefined && (!Number.isFinite(data.cost_per_km) || data.cost_per_km < 0)) {
    throw new ZoneServiceError('El costo por kilómetro no puede ser negativo', 400);
  }
  if (data.estimated_time_min !== undefined && (!Number.isInteger(data.estimated_time_min) || data.estimated_time_min < 1)) {
    throw new ZoneServiceError('El tiempo estimado debe ser mayor a cero', 400);
  }
  if (data.color_hex && !HEX_COLOR_RE.test(data.color_hex)) {
    throw new ZoneServiceError('El color debe tener formato hexadecimal #RRGGBB', 400);
  }
};

export const zoneService = {
  getAll: async (params?: Readonly<ZoneFilters>, signal?: AbortSignal): Promise<Zone[]> => {
    try {
      return await api.get<Zone[]>('/zones', { params: normalizeZoneFilters(params), ...(signal ? { signal } : {}) });
    } catch (error) {
      throw handleApiError(error, 'Error fetching zones');
    }
  },

  getById: async (id: string): Promise<Zone> => {
    if (!id || !isValidUuid(id)) throw new ZoneServiceError('ID de zona inválido', 400);
    try {
      return await api.get<Zone>(`/zones/${id}`);
    } catch (error) {
      throw handleApiError(error, `Error fetching zone ${id}`);
    }
  },

  create: async (data: ZoneCreateInput): Promise<Zone> => {
    const payload = normalizeZonePayload(data);
    validateZonePayload(payload, true);

    try {
      return await api.post<Zone>('/zones', payload);
    } catch (error) {
      throw handleApiError(error, 'Error creating zone');
    }
  },

  update: async (id: string, data: ZoneUpdateInput, metadataRevision?: string): Promise<Zone | ZoneMetadataResponse> => {
    if (!id || !isValidUuid(id)) throw new ZoneServiceError('ID de zona inválido', 400);
    const payload = normalizeZonePayload(data);
    validateZonePayload(payload);

    try {
      if (metadataRevision !== undefined) {
        return await api.patch<ZoneMetadataResponse>(`/zones/${id}/metadata`, payload, {
          headers: { 'If-Match': zoneMetadataIfMatch(metadataRevision) }
        });
      }
      return await api.patch<Zone>(`/zones/${id}`, payload);
    } catch (error) {
      throw handleApiError(error, `Error updating zone ${id}`);
    }
  },

  deleteWithReceipt: async (id: string, revision: string, requestKey: string, actorId: string): Promise<ZoneDeletionReceipt> => {
    if (!isValidUuid(id) || !isValidUuid(requestKey) || !isValidUuid(actorId)) throw new ZoneServiceError('Identidad de solicitud inválida', 400);
    const headers = { 'If-Match': zoneMetadataIfMatch(revision) };
    try {
      const value = await api.post<unknown>(`/zones/${id}/deletion-requests/${requestKey}`, undefined, { headers });
      return readZoneDeletionReceipt(value, { requestKey, actorId, zoneId: id, metadataRevision: revision });
    } catch (error) { throw handleApiError(error, 'Error confirming zone deletion receipt'); }
  },

  getDeletionReceipt: async (requestKey: string, actorId: string): Promise<ZoneDeletionReceipt> => {
    if (!isValidUuid(requestKey) || !isValidUuid(actorId)) throw new ZoneServiceError('Identidad de solicitud inválida', 400);
    try {
      const value = await api.get<unknown>(`/zones/deletion-requests/${requestKey}`);
      return readZoneDeletionReceipt(value, { requestKey, actorId });
    } catch (error) { throw handleApiError(error, 'Error reading zone deletion receipt'); }
  },

  delete: async (id: string, metadataRevision?: string): Promise<unknown> => {
    if (!id || !isValidUuid(id)) throw new ZoneServiceError('ID de zona inválido', 400);
    try {
      if (metadataRevision !== undefined) {
        return await api.delete<unknown>(`/zones/${id}/metadata`, {
          headers: { 'If-Match': zoneMetadataIfMatch(metadataRevision) }
        });
      }
      return await api.delete<unknown>(`/zones/${id}`);
    } catch (error) {
      throw handleApiError(error, `Error deleting zone ${id}`);
    }
  }
};

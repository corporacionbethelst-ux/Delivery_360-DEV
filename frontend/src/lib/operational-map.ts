import { normalizeTrackingTimestamp } from '@/lib/realtime-client';
import type { MapRider } from '@/components/maps/DeliveryMap';
export const OPERATIONAL_MAP_CENTER: [number, number] = [10.4806, -66.9036];
export function positionObservedAt(value: unknown): string {
  const normalized = normalizeTrackingTimestamp(value);
  return normalized
    ? new Date(normalized).toLocaleString('es-VE', {
        timeZone: 'America/Caracas',
        year: 'numeric',
        month: '2-digit',
        day: '2-digit',
        hour: '2-digit',
        minute: '2-digit',
        second: '2-digit',
        hour12: false,
      })
    : 'Fecha no disponible';
}
export function legacyMapRiders(values: readonly unknown[]): MapRider[] {
  const output: MapRider[] = [],
    seen = new Set<string>();
  for (const value of values) {
    if (!value || typeof value !== 'object' || Array.isArray(value)) continue;
    const r = value as Record<string, unknown>;
    if (
      typeof r.id !== 'string' ||
      !r.id.trim() ||
      seen.has(r.id) ||
      typeof r.lat !== 'number' ||
      !Number.isFinite(r.lat) ||
      Math.abs(r.lat) > 90 ||
      typeof r.lng !== 'number' ||
      !Number.isFinite(r.lng) ||
      Math.abs(r.lng) > 180 ||
      typeof r.isOnline !== 'boolean'
    )
      continue;
    seen.add(r.id);
    const name = [r.first_name, r.last_name]
      .filter((v) => typeof v === 'string')
      .join(' ')
      .trim();
    output.push({
      id: r.id,
      name: name || 'Repartidor',
      lat: r.lat,
      lng: r.lng,
      status: r.isOnline ? (r.status === 'OCUPADO' ? 'BUSY' : 'ONLINE') : 'OFFLINE',
      lastUpdate: 'Fecha no disponible',
    });
  }
  return output;
}

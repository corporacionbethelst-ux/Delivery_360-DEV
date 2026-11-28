'use client';
import type { Rider } from '@/types/user';
import { DeliveryMap } from '@/components/maps/DeliveryMap';
import { legacyMapRiders } from '@/lib/operational-map';
interface RiderLocation extends Pick<Rider, 'id' | 'first_name' | 'last_name' | 'status'> {
  lat: number;
  lng: number;
  isOnline: boolean;
}
interface LiveTrackingMapProps {
  center?: [number, number];
  zoom?: number;
  riders?: RiderLocation[];
  height?: string;
}
/** Compatibility visor for existing consumers; every marker uses received coordinates. */
export default function LiveTrackingMap({
  center,
  zoom,
  riders = [],
  height = 'h-[500px]',
}: LiveTrackingMapProps) {
  return (
    <div className={`${height} relative isolate w-full min-w-0 overflow-hidden rounded-xl`}>
      <DeliveryMap riders={legacyMapRiders(riders)} orders={[]} center={center} zoom={zoom} />
    </div>
  );
}
export { LiveTrackingMap };

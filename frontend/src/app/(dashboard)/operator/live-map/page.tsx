'use client';
import dynamic from 'next/dynamic';
const ScopedOperationalMap = dynamic(() => import('@/components/maps/ScopedOperationalMap'), {
  ssr: false,
  loading: () => <div role="status">Cargando mapa…</div>,
});
export default function OperatorLiveMapPage() {
  return <ScopedOperationalMap />;
}

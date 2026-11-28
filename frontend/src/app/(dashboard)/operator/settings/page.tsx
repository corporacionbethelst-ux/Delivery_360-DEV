'use client';
import { useSyncExternalStore } from 'react';
import Link from 'next/link';
import { BellRing, CalendarClock, MapPinned, Settings2, ShieldCheck } from 'lucide-react';
import { useAuthStore } from '@/stores/authStore';
import { getCredentialGeneration, onCredentialsChanged } from '@/lib/auth-session';
import { PrivateNotificationPreferences } from '@/components/notifications/PrivateNotificationPreferences';

const destinations = [
  {
    href: '/notifications',
    title: 'Bandeja personal',
    text: 'Consulta tus avisos y su estado de lectura.',
    action: 'Abrir bandeja',
    Icon: BellRing,
  },
  {
    href: '/operator/live-map',
    title: 'Mapa operativo',
    text: 'Consulta las ubicaciones disponibles y el estado de conexión del mapa.',
    action: 'Abrir mapa',
    Icon: MapPinned,
  },
  {
    href: '/operator/shifts',
    title: 'Gestión de turnos',
    text: 'Consulta los turnos y confirma tus decisiones desde su panel.',
    action: 'Abrir turnos',
    Icon: CalendarClock,
  },
];
export default function OperatorSettingsPage() {
  const generation = useSyncExternalStore(onCredentialsChanged, getCredentialGeneration, () => 0);
  const { user, sessionRevision } = useAuthStore();
  if (!user)
    return <p className="p-6 text-slate-600">Inicia sesión para consultar la configuración.</p>;
  if (!['SUPERADMIN', 'GERENTE', 'OPERADOR'].includes(user.role))
    return (
      <p className="p-6 text-slate-600">
        Esta configuración requiere acceso al portal de operaciones.
      </p>
    );
  return (
    <div className="mx-auto max-w-5xl space-y-6 p-4 md:p-6">
      <header className="rounded-2xl border border-emerald-100 bg-gradient-to-br from-emerald-50 via-sky-50 to-indigo-50 p-5 shadow-sm sm:p-6">
        <div className="flex items-start gap-3">
          <span className="rounded-2xl bg-emerald-600 p-3 text-white">
            <Settings2 aria-hidden="true" className="h-6 w-6" />
          </span>
          <div className="min-w-0">
            <p className="text-xs font-medium uppercase tracking-wide text-emerald-700">
              Mi espacio de trabajo
            </p>
            <h1 className="break-words text-2xl font-semibold text-slate-900">
              Configuración de operador
            </h1>
          </div>
        </div>
        <p className="mt-4 text-sm text-slate-600">
          Gestiona los avisos de tu cuenta y accede a tus herramientas operativas.
        </p>
        <p className="mt-3 flex items-start gap-2 rounded-xl bg-white/80 p-3 text-xs text-indigo-900">
          <ShieldCheck aria-hidden="true" className="h-4 w-4 shrink-0" />
          Las preferencias de notificación se guardan en tu cuenta. El mapa y los turnos se
          gestionan desde sus propias pantallas.
        </p>
      </header>
      <section aria-label="Herramientas operativas" className="grid gap-4 sm:grid-cols-3">
        {destinations.map(({ href, title, text, action, Icon }) => (
          <article
            key={href}
            className="flex min-w-0 flex-col rounded-2xl border border-slate-200 bg-white p-5 shadow-sm"
          >
            <Icon aria-hidden="true" className="h-5 w-5 text-indigo-600" />
            <h2 className="mt-3 font-semibold text-slate-800">{title}</h2>
            <p className="mb-4 mt-2 text-sm text-slate-600">{text}</p>
            <Link
              href={href}
              className="mt-auto inline-flex min-h-10 items-center self-start rounded-lg border border-indigo-200 bg-indigo-50 px-3 py-2 text-sm font-medium text-indigo-700 hover:bg-indigo-100"
            >
              {action}
            </Link>
          </article>
        ))}
      </section>
      <section aria-label="Avisos de mi cuenta">
        {process.env.NEXT_PUBLIC_FEATURE_NOTIFICATIONS === 'false' ? (
          <p className="rounded-xl border border-slate-200 bg-white p-4 text-sm text-slate-600">
            Las notificaciones están deshabilitadas en este entorno.
          </p>
        ) : (
          <PrivateNotificationPreferences
            key={JSON.stringify([generation, sessionRevision, user.id, user.role])}
            scopeGeneration={generation}
            role={user.role}
            embedded
          />
        )}
      </section>
    </div>
  );
}

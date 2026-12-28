"use client";

import { CalendarDays, Clock3 } from "lucide-react";
import type { DashboardSnapshot } from "@/services/operational-dashboard.service";

type CalendarPeriod = Pick<DashboardSnapshot, "period_start" | "period_end" | "timezone">;

export default function DashboardCalendar({ period }: { period: CalendarPeriod }) {
  const formatter = new Intl.DateTimeFormat("es-VE", {
    timeZone: period.timezone,
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
    hourCycle: "h23",
  });

  return (
    <section
      aria-label="Calendario del período"
      className="min-w-0 rounded-2xl border border-teal-200 bg-gradient-to-br from-teal-50 via-white to-sky-50 p-4 shadow-sm sm:p-5"
    >
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 className="flex items-center gap-2 text-sm font-semibold text-teal-950">
          <CalendarDays aria-hidden="true" className="h-5 w-5 text-teal-700" />
          Calendario del período
        </h2>
        <span className="max-w-full break-words rounded-full border border-teal-200 bg-white px-3 py-1 text-xs font-medium text-teal-900">
          {period.timezone}
        </span>
      </div>
      <dl className="mt-4 grid min-w-0 gap-3 sm:grid-cols-2">
        <div className="min-w-0 rounded-xl border border-white bg-white/80 p-3">
          <dt className="text-xs font-medium text-slate-600">Desde, incluido</dt>
          <dd className="mt-1 break-words text-sm font-semibold text-slate-950">
            <time dateTime={period.period_start}>
              {formatter.format(new Date(period.period_start))}
            </time>
          </dd>
        </div>
        <div className="min-w-0 rounded-xl border border-white bg-white/80 p-3">
          <dt className="flex items-center gap-1 text-xs font-medium text-slate-600">
            <Clock3 aria-hidden="true" className="h-3.5 w-3.5" />Hasta, excluido
          </dt>
          <dd className="mt-1 break-words text-sm font-semibold text-slate-950">
            <time dateTime={period.period_end}>
              {formatter.format(new Date(period.period_end))}
            </time>
          </dd>
        </div>
      </dl>
      <p className="mt-3 text-xs leading-5 text-slate-600">
        La actividad usa el calendario del reporte y el corte confirmado por el servidor.
        El estado actual de órdenes y repartidores se presenta por separado.
      </p>
    </section>
  );
}

"use client";

import React, { useEffect, useState, useRef, useCallback } from "react";
import { useAuthStore } from "@/stores/authStore";
import {
  TrendingUp,
  Award,
  Clock,
  Target,
  Activity,
  Loader2,
  AlertCircle,
  ArrowUpRight,
  ArrowDownRight,
  Medal,
  Star,
  Zap,
  Calendar,
  ChevronRight,
  DollarSign,
  MapPin,
  Shield,
} from "lucide-react";
import {
  Card,
  CardContent,
  CardHeader,
  CardTitle,
  CardDescription,
} from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Progress } from "@/components/ui/progress";
import { cashText } from "@/lib/customer-cashbook";
import { capturePrivateTask } from "@/lib/private-task";
import { ManagerPageBoundary } from "@/components/layout/ManagerPageBoundary";
import { getCredentialGeneration } from "@/lib/auth-session";
import { ProductivityIdentityError, readRiderProductivity, type ProductivityStats } from "@/services/rider-productivity.service";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { PRODUCTIVITY_ORDER_LIMIT } from "@/lib/rider-productivity-sample";
import { RiderCompletedHistory } from "@/components/productivity/RiderCompletedHistory";
import {
  AreaChart,
  Area,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
  BarChart,
  Bar,
  Cell,
  PieChart,
  Pie,
} from "recharts";

export default function RiderProductivityPage() {
  return (
    <ManagerPageBoundary roles={["REPARTIDOR"]} scope="rider-productivity">
      <PrivateRiderProductivity />
    </ManagerPageBoundary>
  );
}
function PrivateRiderProductivity() {
  const { user } = useAuthStore();
  const generation = getCredentialGeneration();
  const alive = useRef(false), sequence = useRef(0), busy = useRef(false);
  const [stats, setStats] = useState<ProductivityStats | null>(null);
  const [loadingData, setLoadingData] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [dismissed, setDismissed] = useState(false);
  const userId = user?.id;
  const loadStats = useCallback(async () => {
    if (!userId || busy.current || generation !== getCredentialGeneration()) return;
    busy.current = true;
    const ticket = ++sequence.current;
    let task: ReturnType<typeof capturePrivateTask> | undefined;
    const current = () => alive.current && ticket === sequence.current && generation === getCredentialGeneration() && (!task || task.isCurrent());
    setLoadingData(true); setError(null); setDismissed(false);
    try {
      task = capturePrivateTask();
      if (task.generation !== generation) return;
      const result = await readRiderProductivity(userId);
      task.assertCurrent();
      if (current()) setStats(result);
    } catch (err) {
      if (!current()) return;
      const failure = err as { status?: number; response?: { status?: number } };
      const status = failure?.status ?? failure?.response?.status;
      if (status === 401 || status === 403 || err instanceof ProductivityIdentityError) setStats(null);
      setError("No se pudo confirmar esta consulta. Los datos anteriores de esta sesión, si existen, no se consideran actualizados. Un fallo no significa que no tengas actividad. Consulta de nuevo; no se modifica ninguna orden ni cifra financiera.");
    } finally {
      if (current()) { setLoadingData(false); busy.current = false; }
    }
  }, [userId, generation]);
  useEffect(() => {
    alive.current = true; void loadStats();
    return () => { alive.current = false; sequence.current++; busy.current = false; };
  }, [loadStats]);
  const recovery = <Dialog open={!!error && !dismissed} onOpenChange={open => { if (!open) setDismissed(true); }}>
    <DialogContent className="w-[calc(100vw-2rem)] max-h-[85dvh] overflow-y-auto rounded-xl sm:max-w-md"><DialogHeader><DialogTitle className="pr-6">Productividad por confirmar</DialogTitle><DialogDescription>{error}</DialogDescription></DialogHeader><DialogFooter className="gap-2"><Button variant="outline" onClick={() => setDismissed(true)}>Volver</Button><Button disabled={loadingData} onClick={() => void loadStats()}>Consultar de nuevo</Button></DialogFooter></DialogContent>
  </Dialog>;
  if (!user) return null;
  if (!stats) return <div className="mx-auto max-w-4xl space-y-4 p-4 sm:p-6">
    <section aria-label="Estado de la productividad" className="rounded-2xl border border-teal-200 bg-gradient-to-br from-teal-50 via-white to-sky-50 p-5 shadow-sm">
      <h1 className="text-2xl font-bold text-slate-950">Mi Rendimiento</h1>
      <p role="status" className="mt-3 text-sm text-slate-600">{loadingData ? "Consultando tu productividad…" : "Productividad por confirmar. No hay una consulta vigente para mostrar."}</p>
      <Button className="mt-4" disabled={loadingData} onClick={() => void loadStats()}>Consultar productividad</Button>
    </section>{recovery}
  </div>;

  const slaColor = stats.sla_compliance_rate === null ? "text-slate-600" :
    stats.sla_compliance_rate !== null && stats.sla_compliance_rate >= 90
      ? "text-emerald-600"
      : stats.sla_compliance_rate !== null && stats.sla_compliance_rate >= 75
        ? "text-yellow-600"
        : "text-red-600";
  const timeColor = stats.avg_time_minutes === null ? "text-slate-600" :
    stats.avg_time_minutes <= 30
      ? "text-emerald-600"
      : stats.avg_time_minutes <= 45
        ? "text-yellow-600"
        : "text-red-600";

  return (
    <div aria-busy={loadingData} className="min-w-0 space-y-6 pb-10">
      {recovery}
      {error && <div role="status" className="rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-950">Última consulta conservada; actualización por confirmar. <Button variant="outline" disabled={loadingData} onClick={() => void loadStats()}>Reintentar consulta</Button></div>}
      {loadingData && <p role="status" className="text-sm text-slate-600">Consultando actualización…</p>}
      {/* Header */}
      <div className="flex flex-col sm:flex-row justify-between items-start sm:items-center gap-4 bg-white p-4 rounded-xl shadow-sm border border-gray-100">
        <div>
          <h1 className="text-2xl font-bold text-gray-900 tracking-tight">
            Mi Rendimiento
          </h1>
          <p className="text-gray-500 text-sm mt-1">
            Actividad de la muestra de órdenes consultada y créditos registrados.
          </p>
        </div>
        <Button
          variant="outline"
          size="sm"
          disabled={loadingData}
          onClick={() => void loadStats()}
          className="gap-2 whitespace-normal bg-white shadow-sm hover:bg-gray-50"
        >
          <Activity className="w-4 h-4" /> Actualizar Datos
        </Button>
      </div>

      <section
        aria-label="Alcance de la productividad"
        className="min-w-0 rounded-2xl border border-teal-200 bg-gradient-to-br from-teal-50 via-white to-sky-50 p-5 shadow-sm"
      >
        <h2 className="flex items-center gap-2 font-semibold text-teal-950">
          <Calendar className="h-5 w-5 shrink-0 text-teal-700" aria-hidden="true" />
          Alcance de la productividad
        </h2>
        <p className="mt-2 text-sm text-slate-700">
          Muestra de {stats.sampled_orders}{" "}
          {stats.sampled_orders === 1 ? "orden consultada" : "órdenes consultadas"}; máximo {PRODUCTIVITY_ORDER_LIMIT}.{" "}
          {stats.sample_at_limit
            ? "Se alcanzó el límite; puede haber más actividad fuera de esta muestra."
            : "Esta lectura no acredita toda tu actividad histórica."}
        </p>
        <p className="mt-2 text-xs leading-5 text-slate-600">
          Los últimos siete días usan America/Caracas, con referencia {stats.reference_day}.
          El tiempo mide aceptación o creación hasta entrega; {stats.known_duration_count}{" "}
          órdenes tienen duración válida y {stats.unknown_sla_count} no tienen SLA confirmado. {stats.unknown_duration_count} no tienen duración evaluable y {stats.unknown_completion_count} no tienen fecha de finalización evaluable en este corte.
        </p>
        <p className="mt-2 text-xs leading-5 text-slate-600">
          Corte financiero: <time dateTime={stats.generated_at}>{new Intl.DateTimeFormat("es-VE", { timeZone: "America/Caracas", dateStyle: "short", timeStyle: "medium" }).format(new Date(stats.generated_at))}</time>. Las lecturas de perfil y órdenes son independientes; no constituyen una instantánea conjunta.
        </p>
        <p className="mt-2 text-xs leading-5 text-slate-600">
          Los créditos USD registrados corresponden a todo el historial financiero.
          Son una consulta independiente y no representan ingresos de esta muestra.
        </p>
      </section>

      {/* Tarjeta de Nivel (Hero Section) */}
      <Card className="overflow-hidden border-0 shadow-lg bg-gradient-to-r from-blue-600 via-indigo-600 to-purple-600 text-white relative">
        <div className="absolute top-0 right-0 p-32 bg-white/5 rounded-full blur-3xl -translate-y-1/2 translate-x-1/2"></div>
        <CardContent className="p-6 sm:p-8 relative z-10">
          <div className="flex flex-col md:flex-row justify-between items-center gap-8">
            <div className="flex min-w-0 flex-col items-center gap-4 sm:flex-row sm:gap-6">
              <div className="relative">
                <div className="w-24 h-24 rounded-2xl bg-white/20 backdrop-blur-sm flex items-center justify-center border border-white/30 shadow-inner">
                  <Award className="w-12 h-12 text-white drop-shadow-md" />
                </div>
                <div className="absolute -bottom-2 -right-2 bg-yellow-400 text-yellow-900 text-xs font-bold px-2 py-1 rounded-full shadow-lg border-2 border-blue-600">
                  LVL {stats.level ?? "—"}
                </div>
              </div>
              <div>
                <h2 className="break-words text-2xl font-extrabold tracking-tight sm:text-3xl">
                  Nivel {stats.level ?? "por confirmar"}
                </h2>
                <p className="text-blue-100 font-medium mt-1 flex items-center gap-2">
                  <Star className="w-4 h-4 fill-yellow-400 text-yellow-400" />{" "}
                  {stats.points === null ? "Puntos por confirmar" : `${stats.points.toLocaleString()} pts registrados`}
                </p>
                <p className="mt-4 max-w-md rounded-xl border border-white/20 bg-white/10 p-3 text-xs text-blue-100">
                  El avance al siguiente nivel está por confirmar; no hay una regla de progreso verificada en esta consulta.
                </p>
              </div>
            </div>

            <div className="grid min-w-0 grid-cols-1 gap-4 w-full sm:grid-cols-2 md:w-auto">
              <div className="bg-white/10 backdrop-blur-md p-4 rounded-xl border border-white/10 text-center">
                <Zap className="w-6 h-6 text-yellow-300 mx-auto mb-2" />
                <p className="break-words text-2xl font-bold">{stats.total_deliveries}</p>
                <p className="text-xs text-blue-100 uppercase tracking-wider">
                  Entregas
                </p>
              </div>
              <div className="bg-white/10 backdrop-blur-md p-4 rounded-xl border border-white/10 text-center">
                <TrendingUp className="w-6 h-6 text-green-300 mx-auto mb-2" />
                <p className="break-all text-2xl font-bold">
                  {cashText(stats.total_earnings)}
                </p>
                <p className="text-xs text-blue-100 uppercase tracking-wider">
                  Créditos USD registrados
                </p>
              </div>
            </div>
          </div>
        </CardContent>
      </Card>

      {/* Grid de Métricas Principales */}
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
        <MetricCard
          title="Tiempo Promedio"
          value={stats.avg_time_minutes === null ? "Por confirmar" : `${Math.round(stats.avg_time_minutes)} min`}
          icon={Clock}
          color={timeColor}
          trend={
            stats.avg_time_minutes === null ? undefined : stats.avg_time_minutes < 30
              ? "positive"
              : stats.avg_time_minutes < 45
                ? "neutral"
                : "negative"
          }
          description="Duraciones válidas de la muestra"
        />
        <MetricCard
          title="Cumplimiento SLA"
          value={stats.sla_compliance_rate === null ? "Por confirmar" : `${stats.sla_compliance_rate.toFixed(1)}%`}
          icon={Target}
          color={slaColor}
          trend={stats.sla_compliance_rate === null ? undefined : stats.sla_compliance_rate >= 90 ? "positive" : "negative"}
          description="Órdenes con fecha y SLA evaluables"
        />
        <MetricCard
          title="Ritmo en la muestra"
          value={`${(stats.dailyDeliveries.reduce((acc, curr) => acc + curr.count, 0) / 7).toFixed(1)} /día`}
          icon={Calendar}
          color="text-blue-600"
          trend="neutral"
          description="Órdenes de la muestra en siete días"
        />
        <MetricCard
          title="Valoración Cliente"
          value="Por confirmar"
          icon={Medal}
          color="text-purple-600"
          description="No hay valoraciones verificadas"
        />
      </div>

      {/* Sección de Gráficos */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Gráfico de Actividad Diaria */}
        <Card className="lg:col-span-2 shadow-sm border-gray-100">
          <CardHeader>
            <CardTitle className="text-base font-bold text-gray-800 flex items-center gap-2">
              <Activity className="w-5 h-5 text-blue-600" /> Actividad de
              Entregas (Últimos 7 días)
            </CardTitle>
            <CardDescription>
              Órdenes entregadas de esta muestra, por día de Venezuela.
            </CardDescription>
          </CardHeader>
          <CardContent className="h-[300px]">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={stats.dailyDeliveries}>
                <defs>
                  <linearGradient id="colorCount" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="5%" stopColor="#2563eb" stopOpacity={0.3} />
                    <stop offset="95%" stopColor="#2563eb" stopOpacity={0} />
                  </linearGradient>
                </defs>
                <CartesianGrid
                  strokeDasharray="3 3"
                  vertical={false}
                  stroke="#f3f4f6"
                />
                <XAxis
                  dataKey="day"
                  axisLine={false}
                  tickLine={false}
                  tick={{ fontSize: 12, fill: "#6b7280" }}
                  dy={10}
                />
                <YAxis
                  axisLine={false}
                  tickLine={false}
                  tick={{ fontSize: 12, fill: "#6b7280" }}
                />
                <Tooltip
                  contentStyle={{
                    borderRadius: "8px",
                    border: "none",
                    boxShadow: "0 4px 6px -1px rgb(0 0 0 / 0.1)",
                  }}
                  cursor={{ stroke: "#2563eb", strokeWidth: 2 }}
                />
                <Area
                  type="monotone"
                  dataKey="count"
                  stroke="#2563eb"
                  strokeWidth={3}
                  fillOpacity={1}
                  fill="url(#colorCount)"
                  animationDuration={1500}
                />
              </AreaChart>
            </ResponsiveContainer>
          </CardContent>
        </Card>

        {/* Gráfico de Distribución SLA */}
        <Card className="shadow-sm border-gray-100">
          <CardHeader>
            <CardTitle className="text-base font-bold text-gray-800 flex items-center gap-2">
              <Target className="w-5 h-5 text-emerald-600" /> Calidad de
              Servicio
            </CardTitle>
            <CardDescription>
              Distribución de entregas a tiempo vs. retrasos.
            </CardDescription>
          </CardHeader>
          <CardContent className="h-[360px] min-w-0 flex flex-col items-center justify-center">
            {stats.statusDistribution.some((s) => s.value > 0) ? (
              <ResponsiveContainer width="100%" height="100%">
                <PieChart>
                  <Pie
                    data={stats.statusDistribution}
                    cx="50%"
                    cy="50%"
                    innerRadius={60}
                    outerRadius={80}
                    paddingAngle={5}
                    dataKey="value"
                    stroke="none"
                  >
                    {stats.statusDistribution.map((entry, index) => (
                      <Cell key={`cell-${index}`} fill={entry.color} />
                    ))}
                  </Pie>
                  <Tooltip
                    contentStyle={{
                      borderRadius: "8px",
                      border: "none",
                      boxShadow: "0 4px 6px -1px rgb(0 0 0 / 0.1)",
                    }}
                  />
                </PieChart>
              </ResponsiveContainer>
            ) : (
              <div className="text-center text-gray-400">
                <p className="text-sm">Sin datos suficientes</p>
              </div>
            )}
            <div className="mt-4 flex flex-wrap justify-center gap-3">
              {stats.statusDistribution.map((item, idx) => (
                <div key={idx} className="flex items-center gap-2 text-sm">
                  <div
                    className="w-3 h-3 rounded-full"
                    style={{ backgroundColor: item.color }}
                  ></div>
                  <span className="font-medium text-gray-600">{item.name}</span>
                </div>
              ))}
            </div>
          </CardContent>
        </Card>
      </div>

      <RiderCompletedHistory riderId={stats.rider_id} userId={user.id} />

      {/* Consejos y Badges */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
        <Card className="border-l-4 border-l-indigo-500 shadow-sm bg-gradient-to-br from-indigo-50/50 to-white">
          <CardContent className="p-6">
            <div className="flex items-start gap-4">
              <div className="p-3 bg-indigo-100 rounded-xl">
                <Award className="w-6 h-6 text-indigo-600" />
              </div>
              <div>
                <h3 className="font-bold text-gray-900 text-lg">Consejo Pro</h3>
                <p className="text-gray-600 text-sm mt-2 leading-relaxed">
                  La muestra contiene <strong>{stats.total_deliveries}</strong> órdenes entregadas. Revisa los casos sin fechas o SLA antes de comparar resultados; los datos ausentes requieren confirmación.
                </p>
              </div>
            </div>
          </CardContent>
        </Card>

        <Card className="shadow-sm border-gray-100">
          <CardHeader className="pb-2">
            <CardTitle className="text-base font-bold text-gray-800">
              Insignias
            </CardTitle>
          </CardHeader>
          <CardContent>
            <div className="rounded-xl border border-dashed border-purple-200 bg-purple-50/50 p-5 text-center text-sm text-slate-600">
              <Star className="mx-auto mb-2 h-7 w-7 text-purple-500" aria-hidden="true" />
              Sin insignias verificadas en esta consulta.
            </div>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}

// --- Componentes Auxiliares ---

function MetricCard({
  title,
  value,
  icon: Icon,
  color,
  trend,
  description,
}: any) {
  return (
    <Card className="shadow-sm hover:shadow-md transition-shadow duration-200 border-gray-100 bg-white">
      <CardContent className="p-5">
        <div className="flex justify-between items-start mb-2">
          <div
            className={`p-2 rounded-lg bg-opacity-10 ${color.replace("text-", "bg-")}`}
          >
            <Icon className={`w-5 h-5 ${color}`} />
          </div>
          {trend && (
            <div
              className={`flex items-center text-xs font-bold px-2 py-1 rounded-full ${
                trend === "positive"
                  ? "bg-green-100 text-green-700"
                  : trend === "negative"
                    ? "bg-red-100 text-red-700"
                    : "bg-gray-100 text-gray-600"
              }`}
            >
              {trend === "positive" ? (
                <ArrowUpRight className="w-3 h-3 mr-1" />
              ) : trend === "negative" ? (
                <ArrowDownRight className="w-3 h-3 mr-1" />
              ) : null}
              {trend === "positive"
                ? "Óptimo"
                : trend === "negative"
                  ? "Mejorar"
                  : "Normal"}
            </div>
          )}
        </div>
        <h3 className="text-gray-500 text-xs font-semibold uppercase tracking-wider">
          {title}
        </h3>
        <p className={`text-2xl font-extrabold mt-1 ${color}`}>{value}</p>
        <p className="text-xs text-gray-400 mt-1">{description}</p>
      </CardContent>
    </Card>
  );
}

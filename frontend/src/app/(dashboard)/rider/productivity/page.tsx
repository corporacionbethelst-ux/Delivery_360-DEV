"use client";

import React, { useEffect, useState, useMemo, useRef } from "react";
import { useRouter } from "next/navigation";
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
import { settingsTime } from "@/lib/bonus-settings-exact";
import { riderExactService } from "@/services/rider-earnings-exact.service";
import { cashText } from "@/lib/customer-cashbook";
import { capturePrivateTask } from "@/lib/private-task";
import { PayoutSessionBoundary } from "@/components/financial/PayoutSessionBoundary";
import { PRODUCTIVITY_ORDER_LIMIT, summarizeRiderOrders } from "@/lib/rider-productivity-sample";
import { orderService } from "@/services/order.service";
import { riderService } from "@/services/rider.service";
import { deliveryBonusService } from "@/services/delivery-bonus-exact.service";
import type { BonusRecord } from "@/lib/delivery-bonus-exact";
import { BonusBreakdownCard } from "@/components/productivity/BonusBreakdownCard";
import { deliveryService } from "@/services/delivery.service";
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

// --- Tipos ---
interface ProductivityStats {
  total_deliveries: number;
  avg_time_minutes: number | null;
  sla_compliance_rate: number | null;
  total_earnings: string;
  level: number | null;
  points: number | null;
  sampled_orders: number;
  sample_at_limit: boolean;
  known_duration_count: number;
  unknown_sla_count: number;
  reference_day: string;
  dailyDeliveries: { day: string; count: number }[];
  statusDistribution: { name: string; value: number; color: string }[];
}

interface RecentDelivery {
  id: string;
  customer_name: string;
  completed_at: string;
  status: string;
  order_id: string;
  bonus: BonusRecord | null;
  delivery_address?: string;
  distance_total?: number;
  total_time?: number;
}

export default function RiderProductivityPage() {
  return (
    <PayoutSessionBoundary>
      <PrivateRiderProductivity />
    </PayoutSessionBoundary>
  );
}
function PrivateRiderProductivity() {
  const router = useRouter();
  const { user, isAuthenticated } = useAuthStore();

  const alive = useRef(false),
    sequence = useRef(0);
  useEffect(() => {
    alive.current = true;
    return () => {
      alive.current = false;
    };
  }, []);
  const [stats, setStats] = useState<ProductivityStats | null>(null);
  const [bonusContext, setBonusContext] = useState<{
    at: string;
    hash: string;
  } | null>(null);
  const [bonusError, setBonusError] = useState<string | null>(null);
  const [recentDeliveries, setRecentDeliveries] = useState<RecentDelivery[]>(
    [],
  );
  const [loadingData, setLoadingData] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [isMounted, setIsMounted] = useState(false);

  useEffect(() => {
    setIsMounted(true);
  }, []);

  useEffect(() => {
    if (!isMounted || !isAuthenticated || !user) return;
    if (user.role !== "REPARTIDOR") {
      router.push("/login");
      return;
    }
    void loadStats();
  }, [user?.id, user?.role, isAuthenticated, router, isMounted]);

  const loadStats = async () => {
    const ticket = ++sequence.current;
    let task: ReturnType<typeof capturePrivateTask> | undefined;
    const current = () =>
      alive.current &&
      ticket === sequence.current &&
      (!task || task.isCurrent());
    setLoadingData(true);
    setError(null);

    try {
      task = capturePrivateTask();
      const [profile, earnings, orders, deliveriesResponse] = await Promise.all(
        [
          riderService.getProfile(),
          riderExactService.report(user!.id),
          orderService.getAll({ limit: PRODUCTIVITY_ORDER_LIMIT }),
          deliveryService.getAll({ status: "COMPLETADA", limit: 10 }), // Últimas 10 entregas completadas
        ],
      );

      task.assertCurrent();
      if (!current()) return;
      if (earnings.rider_id !== profile.id)
        throw new Error("Las ganancias pertenecen a otra cuenta");
      const sample = summarizeRiderOrders(orders, earnings);
      setStats({
        ...sample,
        total_earnings: earnings.lifetime.credit_usd,
        level: Number.isSafeInteger(profile.level) && Number(profile.level) >= 1 ? Number(profile.level) : null,
        points: Number.isSafeInteger(profile.total_points) && Number(profile.total_points) >= 0 ? Number(profile.total_points) : null,
        reference_day: earnings.today,
      });

      // Real delivery metadata and stored bonuses are independent reads.
      const recent = (deliveriesResponse.items || [])
        .filter((d: any) => !d.id.startsWith("order-") && d.order_id)
        .slice(0, 10);
      let records: BonusRecord[] = [];
      try {
        if (recent.length) {
          const bonuses = await deliveryBonusService.read(
            recent.map((d: any) => d.order_id),
            { user_id: user!.id, role: user!.role },
          );
          task.assertCurrent();
          records = bonuses.records;
          if (current())
            setBonusContext({
              at: bonuses.generated_at,
              hash: bonuses.content_sha256,
            });
          if (
            recent.some(
              (d: any) =>
                records.find((r) => r.order_id === d.order_id)?.delivery_id !==
                d.id,
            )
          )
            throw new Error("Identidad de bono contradictoria");
        }
        if (!current()) return;
        setBonusError(null);
        if (!recent.length) setBonusContext(null);
      } catch {
        if (!current()) return;
        records = [];
        setBonusContext(null);
        setBonusError(
          "No se pudieron confirmar los bonos. Los importes no se sustituyen por cero; recarga la productividad para reintentar.",
        );
      }
      if (!current()) return;
      const recentDeliveriesData: RecentDelivery[] = recent.map((d: any) => ({
        id: d.id,
        order_id: d.order_id,
        customer_name: d.customer_name || "Cliente",
        completed_at: d.completed_at || "",
        status: d.status,
        bonus: records.find((r) => r.order_id === d.order_id) ?? null,
        delivery_address: d.delivery_address,
        distance_total: d.distance_total,
        total_time: d.total_time,
      }));
      setRecentDeliveries(recentDeliveriesData);
    } catch (err) {
      if (!current()) return;
      console.error("Error loading productivity:", err);
      setError("No se pudo cargar tu productividad. Verifica tu conexión.");
    } finally {
      if (current()) setLoadingData(false);
    }
  };

  if (!isMounted || !isAuthenticated || !user || loadingData) {
    return (
      <div className="flex flex-col items-center justify-center min-h-[60vh] bg-gray-50/50">
        <Loader2 className="animate-spin h-10 w-10 text-blue-600 mb-4" />
        <p className="text-gray-500 font-medium animate-pulse">
          Analizando tu rendimiento...
        </p>
      </div>
    );
  }

  if (error) {
    return (
      <div className="p-6 max-w-4xl mx-auto">
        <Card className="border-red-200 bg-red-50 shadow-sm">
          <CardContent className="p-6 flex items-center gap-4">
            <div className="p-3 bg-red-100 rounded-full">
              <AlertCircle className="w-6 h-6 text-red-600" />
            </div>
            <div>
              <h3 className="font-bold text-red-900">Error de Carga</h3>
              <p className="text-red-700 text-sm">{error}</p>
              <Button
                variant="outline"
                size="sm"
                onClick={loadStats}
                className="mt-2 border-red-200 text-red-700 hover:bg-red-100"
              >
                Reintentar
              </Button>
            </div>
          </CardContent>
        </Card>
      </div>
    );
  }

  if (!stats) {
    return (
      <div className="p-6 max-w-4xl mx-auto text-center py-20">
        <Activity className="w-16 h-16 text-gray-300 mx-auto mb-4" />
        <h2 className="text-xl font-bold text-gray-900">
          Sin datos suficientes
        </h2>
        <p className="text-gray-500 mt-2">
          Completa más entregas para ver tus estadísticas detalladas.
        </p>
      </div>
    );
  }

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
    <div className="space-y-6 pb-10">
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
          onClick={loadStats}
          className="gap-2 bg-white shadow-sm hover:bg-gray-50"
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
          órdenes tienen duración válida y {stats.unknown_sla_count} no tienen SLA confirmado.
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

            <div className="grid grid-cols-2 gap-4 w-full md:w-auto">
              <div className="bg-white/10 backdrop-blur-md p-4 rounded-xl border border-white/10 text-center">
                <Zap className="w-6 h-6 text-yellow-300 mx-auto mb-2" />
                <p className="text-2xl font-bold">{stats.total_deliveries}</p>
                <p className="text-xs text-blue-100 uppercase tracking-wider">
                  Entregas
                </p>
              </div>
              <div className="bg-white/10 backdrop-blur-md p-4 rounded-xl border border-white/10 text-center">
                <TrendingUp className="w-6 h-6 text-green-300 mx-auto mb-2" />
                <p className="text-2xl font-bold">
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
          <CardContent className="h-[300px] flex flex-col items-center justify-center">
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
            <div className="flex gap-4 mt-4">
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

      {/* Sección de Entregas Recientes con Desglose de Bonos (FASE 5) */}
      <Card className="shadow-sm border-gray-100">
        <CardHeader>
          <CardTitle className="text-base font-bold text-gray-800 flex items-center gap-2">
            <DollarSign className="w-5 h-5 text-green-600" /> Últimas Entregas -
            Desglose de Pagos
          </CardTitle>
          <CardDescription>
            Visualiza exactamente cómo se calculó el bono de cada entrega.
          </CardDescription>
        </CardHeader>
        <CardContent>
          {bonusContext && (
            <p className="mb-3 break-all text-xs text-slate-500">
              Bonos consultados: {settingsTime(bonusContext.at)} ·
              America/Caracas. Huella: {bonusContext.hash}
            </p>
          )}
          {bonusError && (
            <p
              role="alert"
              className="mb-4 rounded-xl border border-amber-200 bg-amber-50 p-3 text-sm text-amber-950"
            >
              {bonusError}
            </p>
          )}
          {recentDeliveries.length > 0 ? (
            <div className="space-y-4">
              {recentDeliveries.map((delivery) => (
                <div
                  key={delivery.id}
                  className="border rounded-lg p-4 hover:bg-gray-50 transition-colors"
                >
                  <div className="flex justify-between items-start mb-3">
                    <div>
                      <p className="font-semibold text-gray-900">
                        {delivery.customer_name}
                      </p>
                      <p className="text-xs text-gray-500">
                        {new Date(delivery.completed_at).toLocaleDateString(
                          "es-ES",
                          {
                            weekday: "short",
                            year: "numeric",
                            month: "short",
                            day: "numeric",
                            hour: "2-digit",
                            minute: "2-digit",
                          },
                        )}
                      </p>
                    </div>
                    <Badge
                      variant="outline"
                      className="bg-green-50 text-green-700 border-green-200"
                    >
                      Completada
                    </Badge>
                  </div>

                  {/* Componente de desglose del bono */}
                  <BonusBreakdownCard
                    snapshot={delivery.bonus}
                    compact={true}
                    hideIfEmpty={false}
                  />
                </div>
              ))}
            </div>
          ) : (
            <div className="text-center py-8 text-gray-400">
              <DollarSign className="w-12 h-12 mx-auto mb-2 opacity-50" />
              <p className="text-sm">No hay entregas completadas recientes</p>
              <p className="text-xs mt-1">
                Completa una entrega para ver el desglose de tu bono
              </p>
            </div>
          )}
        </CardContent>
      </Card>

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

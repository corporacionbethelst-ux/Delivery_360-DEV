"use client";
import {
  useZoneMutation,
  ZoneMutationDialog,
} from "@/components/zones/ZoneMutationDialog";

import { ZoneRecoveryVault } from "@/components/zones/ZoneRecoveryVault";
import { ZoneDeletionRecoveryFile } from "@/components/zones/ZoneDeletionRecoveryFile";
import { ZoneDeletionReceiptLookup } from "@/components/zones/ZoneDeletionReceiptLookup";

import React, { useState, useEffect, useMemo, useRef } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import {
  OperationNotice,
  OperationsHeader,
  SectionHeading,
  operationStyles,
} from "@/components/operations/OperationsUI";
import { moneyText } from "@/lib/currency";
import { useFleetCatalogRead, type CatalogReadLease } from "@/hooks/useFleetCatalogRead";
import { toast } from "@/lib/feedback";
import { useAuthStore } from "@/stores/authStore";
import { readZoneCatalog } from "@/lib/zone-create-outcome";
import {
  ZoneCreateDialog,
  type ZoneCreatePhase,
} from "@/components/zones/ZoneCreateDialog";
import { ManagerPageBoundary } from "@/components/layout/ManagerPageBoundary";
import { zoneTariffService } from "@/services/zone-tariff.service";
import type { ZoneTariff } from "@/lib/zone-tariffs";
import {
  Card,
  CardContent,
  CardHeader,
  CardTitle,
  CardDescription,
  CardFooter,
} from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import {
  MapPin,
  Plus,
  Search,
  Globe,
  Edit,
  Trash2,
  Users,
  DollarSign,
  Clock,
  AlertCircle,
  Layers,
  CheckCircle,
  Loader2,
  AlertTriangle,
  RefreshCw, // MODIFICACIÓN: Agregado RefreshCw
} from "lucide-react";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { zoneService, Zone as ZoneType } from "@/services/zone.service";

// Adaptamos la interfaz local para manejar tanto la respuesta de la API como la visualización
interface ZoneDisplay extends ZoneType {
  // Mapeamos campos snake_case a camelCase si es necesario para la UI local
  colorClass?: string; // Para mantener la lógica de colores visuales
}

// Mapa simple de códigos a colores Tailwind (en producción esto vendría de la DB 'color_hex')
const COLOR_MAP: Record<string, string> = {
  "#3b82f6": "bg-blue-500",
  "#22c55e": "bg-green-500",
  "#a855f7": "bg-purple-500",
  "#f97316": "bg-orange-500",
  "#ef4444": "bg-red-500",
  "#14b8a6": "bg-teal-500",
  "#6b7280": "bg-gray-500",
};

const DEFAULT_COLOR = "bg-gray-500";
const countLabel = (value: number) =>
  Number.isSafeInteger(value) && value >= 0 ? value : "No informado";

export default function ZonesPage() {
  return (
    <ManagerPageBoundary
      scope="zone-catalog"
      roles={["SUPERADMIN", "GERENTE", "OPERADOR"]}
    >
      <ZoneCatalog />
    </ManagerPageBoundary>
  );
}
function ZoneCatalog() {
  const router = useRouter();
  const { user } = useAuthStore();
  const canWrite = !!user && ["SUPERADMIN", "GERENTE"].includes(user.role);

  // Estados de Datos
  const [zones, setZones] = useState<ZoneDisplay[]>([]);
  const [catalogConfirmed, setCatalogConfirmed] = useState(false);
  const [tariffs, setTariffs] = useState<Record<string, ZoneTariff>>({});
  const [tariffError, setTariffError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const { busy, begin, cancel } = useFleetCatalogRead();
  const readPhase = useRef<"zones" | "tariffs">("zones");

  // MODIFICACIÓN: Estado para el botón de actualizar
  const [isRefreshing, setIsRefreshing] = useState(false);

  // Estados de UI
  const [searchTerm, setSearchTerm] = useState("");

  // Estados del diálogo de creación
  const [isCreateOpen, setIsCreateOpen] = useState(false);
  const [createPhase, setCreatePhase] = useState<ZoneCreatePhase>("editing");

  // Estado para eliminación
  const mutation = useZoneMutation({
    onRefresh: () => handleRefresh(),
    onRecord: (record) =>
      setZones((previous) =>
        previous.map((zone) =>
          zone.id === record.id
            ? {
                ...zone,
                ...record,
                colorClass: COLOR_MAP[record.color_hex] || DEFAULT_COLOR,
              }
            : zone,
        ),
      ),
  });
  const createLocked = ["sending", "uncertain", "denied"].includes(createPhase);

  // Carga inicial de datos
  useEffect(() => {
    loadZones();
  }, []);

  const loadZones = async (isRefresh = false): Promise<boolean> => {
    let lease: CatalogReadLease | null = null;
    try {
      lease = begin(() => {
        setLoading(false); setIsRefreshing(false);
        if (readPhase.current === "tariffs") setTariffError("No se pudieron confirmar las tarifas USD dentro de los 30 segundos de esta actualización. Los datos operativos confirmados siguen disponibles; actualiza para reintentar.");
        else { const message = "La consulta de zonas superó los 30 segundos. Se conserva la última lista válida; puedes reintentar sin modificar datos."; setError(message); toast.error(message); }
      }, true);
      if (!lease) return false;
      readPhase.current = "zones";
      setTariffs({}); setTariffError(null); setError(null);
      if (isRefresh) setIsRefreshing(true); else setLoading(true);
      const response = await zoneService.getAll({ limit: 100, page: 1 }, lease.signal);
      lease.assertCurrent();
      const data = readZoneCatalog(response);
      setCatalogConfirmed(true);
      setZones(data.map((z) => ({ ...z, colorClass: z.color_hex ? COLOR_MAP[z.color_hex] || DEFAULT_COLOR : DEFAULT_COLOR })));
      setLoading(false);
      readPhase.current = "tariffs";
      try {
        const next = await zoneTariffService.getMany(data.map((z) => z.id), lease.signal);
        lease.assertCurrent();
        setTariffs(next);
      } catch {
        if (lease.isCurrent()) setTariffError("No se pudieron confirmar las tarifas USD. Actualiza el catálogo para reintentar; los datos operativos siguen disponibles.");
      }
      return lease.isCurrent();
    } catch {
      if (lease && !lease.isCurrent()) return false;
      setError("No se pudo confirmar el catálogo de zonas. Vuelve a consultar; se conserva la última lista válida.");
      return false;
    } finally {
      if (!lease || lease.isCurrent()) { setLoading(false); setIsRefreshing(false); }
      lease?.finish();
    }
  };
  const handleRefresh = async () => loadZones(true);

  // Filtrado optimizado en cliente
  const filteredZones = useMemo(() => {
    return zones.filter(
      (z) =>
        z.name.toLowerCase().includes(searchTerm.toLowerCase()) ||
        z.code.toLowerCase().includes(searchTerm.toLowerCase()),
    );
  }, [zones, searchTerm]);

  return (
    <div className={operationStyles.page}>
      {tariffError && (
        <p
          role="alert"
          className="rounded-xl border border-amber-200 bg-amber-50 p-3 text-sm text-amber-900"
        >
          {tariffError}
        </p>
      )}
      {/* Header */}
      <OperationsHeader
        audit
        icon={Globe}
        eyebrow="Flota · Cobertura"
        title="Zonas de Reparto"
        description={
          canWrite
            ? "Configura áreas, tarifas y asignación de flota"
            : "Consulta áreas, tarifas y asignación de flota"
        }
        actions={
          <div className="flex w-full min-w-0 max-w-full flex-wrap items-center gap-2 xl:max-w-sm">
            {mutation.operation && (
              <Button
                className={operationStyles.button}
                disabled={mutation.sending || mutation.reading}
                onClick={() => mutation.changeOpen(true)}
              >
                Revisar eliminación pendiente
              </Button>
            )}
            <Button
              variant="outline"
              className={operationStyles.button}
              onClick={handleRefresh}
              disabled={busy || isRefreshing || loading}
            >
              <RefreshCw
                aria-hidden="true"
                className={`h-4 w-4 ${isRefreshing ? "animate-spin motion-reduce:animate-none" : ""}`}
              />
              Actualizar
            </Button>
            {busy && <Button variant="outline" className={operationStyles.button} onClick={() => {
              if (cancel()) {
                setLoading(false); setIsRefreshing(false);
                if (readPhase.current === "tariffs") setTariffError("Consulta de tarifas cancelada. Los datos operativos confirmados siguen disponibles; las tarifas no se confirmaron.");
                toast.info("Consulta de zonas cancelada. Se conserva la última lista confirmada.");
              }
            }}>Cancelar consulta</Button>}
            {canWrite && (
              <Button
                className={operationStyles.primaryButton}
                onClick={() => setIsCreateOpen(true)}
                disabled={mutation.busy || busy || loading || isRefreshing}
              >
                <Plus aria-hidden="true" className="h-4 w-4" />
                {createPhase === "uncertain"
                  ? "Revisar alta pendiente"
                  : createPhase === "confirmed"
                    ? "Zona confirmada"
                    : createPhase === "denied"
                      ? "Revisar acceso al alta"
                      : "Nueva Zona"}
              </Button>
            )}
          </div>
        }
      />

      {error && (
        <Alert variant="destructive" className="bg-red-50 border-red-200">
          <AlertCircle className="h-4 w-4" />
          <AlertDescription>{error}</AlertDescription>
          <Button
            variant="ghost"
            size="sm"
            onClick={() => {
              void loadZones();
            }}
            className="ml-auto"
          >
            Reintentar
          </Button>
        </Alert>
      )}

      {canWrite && <><ZoneDeletionReceiptLookup /><ZoneDeletionRecoveryFile disabled={mutation.busy} />
          <ZoneRecoveryVault disabled={mutation.sending || mutation.reading} /></>}

      {canWrite && (
        <Link href="/manager/fleet/zones/directory" className={operationStyles.link}>
          Consultar directorio completo de zonas y sus totales
        </Link>
      )}

      {/* Barra de Búsqueda y Filtros Rápidos */}
      <Card className={operationStyles.panel}>
        <CardHeader className="pb-3">
          <SectionHeading
            icon={Search}
            tone="violet"
            title="Buscar zonas cargadas"
            description="Búsqueda local sobre hasta 100 zonas de la primera página. No representa el catálogo completo."
          />
        </CardHeader>
        <CardContent className="p-4 flex flex-col md:flex-row gap-4 items-center">
          <div className="relative w-full md:flex-1">
            <Search className="absolute left-3 top-1/2 transform -translate-y-1/2 text-gray-400 w-5 h-5" />
            <Input
              aria-label="Buscar zonas por nombre o código"
              placeholder="Buscar por nombre o código..."
              value={searchTerm}
              onChange={(e) => setSearchTerm(e.target.value)}
              className={`${operationStyles.field} pl-10`}
              disabled={loading}
            />
          </div>
          <div className="text-sm text-gray-500 whitespace-nowrap">
            {loading
              ? "Cargando..."
              : (error && !zones.length) || !catalogConfirmed
                ? "Consulta no confirmada"
                : `Mostrando ${filteredZones.length} zonas cargadas`}
          </div>
        </CardContent>
      </Card>

      <Card
        className={operationStyles.panel}
        role="region"
        aria-label="Vista esquemática de zonas"
      >
        <CardHeader>
          <SectionHeading
            icon={Layers}
            tone="violet"
            title="Vista de zonas"
            description="Hasta ocho coincidencias de la consulta cargada. Representación esquemática, sin ubicación geográfica."
          />
        </CardHeader>
        <CardContent className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
          {loading ? (
            <p role="status" className="col-span-full p-5 text-slate-600">
              Consultando zonas…
            </p>
          ) : (error && !zones.length) || !catalogConfirmed ? (
            <p className="col-span-full text-sm text-slate-600">
              La vista estará disponible al confirmar la consulta.
            </p>
          ) : !filteredZones.length ? (
            <p className="col-span-full text-sm text-slate-600">
              Sin zonas para mostrar
            </p>
          ) : (
            filteredZones.slice(0, 8).map((zone) => (
              <Link
                key={zone.id}
                aria-label={`Ver zona ${zone.name}`}
                href={`/manager/fleet/zones/${encodeURIComponent(zone.id)}`}
                className="min-w-0 rounded-xl border border-slate-200 bg-slate-50/50 p-4 transition-colors hover:border-violet-300 hover:bg-violet-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-violet-600"
              >
                <span
                  aria-hidden="true"
                  className={`mb-3 block h-2 w-10 rounded-full ${zone.colorClass}`}
                />
                <p className="break-words text-sm font-semibold text-slate-900">
                  {zone.name}
                </p>
                <p className="mt-1 break-all font-mono text-xs text-slate-600">
                  {zone.code}
                </p>
                <p className="mt-2 text-xs text-slate-600">
                  {zone.is_active ? "Activa" : "Inactiva"}
                </p>
              </Link>
            ))
          )}
        </CardContent>
      </Card>

      {/* Grid de Tarjetas Detalladas */}
      {loading ? (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
          {[1, 2, 3].map((i) => (
            <Card
              key={i}
              className="h-64 animate-pulse bg-gray-100 border-0"
            ></Card>
          ))}
        </div>
      ) : error && !zones.length ? (
        <OperationNotice>
          La consulta no está confirmada. Reintenta para conocer las zonas
          disponibles.
        </OperationNotice>
      ) : !catalogConfirmed ? (
        <OperationNotice role="status">Consulta de zonas no confirmada. Pulsa Actualizar para consultar.</OperationNotice>
      ) : filteredZones.length === 0 ? (
        <div className="text-center py-20 bg-white rounded-xl border border-dashed border-gray-300">
          <Search className="w-12 h-12 mx-auto text-gray-300 mb-4" />
          <h3 className="text-lg font-medium text-gray-900">
            No se encontraron zonas
          </h3>
          <p className="text-gray-500">
            {canWrite ? "Intenta con otro término de búsqueda o crea una nueva." : "Intenta con otro término de búsqueda o consulta a un responsable."}
          </p>
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
          {filteredZones.map((zone) => (
            <Card
              key={zone.id}
              role="article"
              aria-label={`Zona ${zone.name}`}
              className={`${operationStyles.panel} group flex min-w-0 flex-col overflow-hidden transition-shadow hover:shadow-md`}
            >
              <div className={`h-2 w-full ${zone.colorClass}`} />
              <CardHeader className="pb-3 relative">
                <div className="flex justify-between items-start">
                  <div
                    className={`w-12 h-12 rounded-xl flex items-center justify-center text-white shadow-md motion-safe:transition-transform motion-safe:group-hover:scale-105 ${zone.colorClass}`}
                  >
                    <MapPin className="w-6 h-6" />
                  </div>
                  <div className="flex gap-1">
                    {zone.is_priority && (
                      <Badge
                        variant="destructive"
                        className="text-[10px] shadow-sm"
                      >
                        Prioritaria
                      </Badge>
                    )}
                    {!zone.is_active && (
                      <Badge
                        variant="secondary"
                        className="text-[10px] bg-gray-100 text-gray-600"
                      >
                        Inactiva
                      </Badge>
                    )}
                  </div>
                </div>
                <CardTitle className="mt-4 break-words text-lg">
                  <Link
                    className={operationStyles.link}
                    href={`/manager/fleet/zones/${encodeURIComponent(zone.id)}`}
                  >
                    {zone.name}
                  </Link>
                </CardTitle>
                <CardDescription className="flex items-center gap-2">
                  Código:{" "}
                  <span className="font-mono font-bold text-gray-700 bg-gray-100 px-2 py-0.5 rounded">
                    {zone.code}
                  </span>
                </CardDescription>
              </CardHeader>

              <CardContent className="space-y-4 flex-1">
                <div className="grid grid-cols-2 gap-4 pt-4 border-t border-gray-100">
                  <div className="space-y-1">
                    <div className="text-xs text-gray-500 flex items-center gap-1">
                      <Users className="w-3 h-3" /> Repartidores
                    </div>
                    <div className="font-bold text-lg text-gray-900">
                      {countLabel(zone.riders_count)}
                    </div>
                  </div>
                  <div className="space-y-1">
                    <div className="text-xs text-gray-500 flex items-center gap-1">
                      <Clock className="w-3 h-3" /> Pedidos Activos
                    </div>
                    <div className="font-bold text-lg text-gray-900">
                      {countLabel(zone.active_orders_count)}
                    </div>
                  </div>
                </div>

                <div className="flex justify-between items-center bg-gray-50 p-3 rounded-lg border border-gray-100">
                  <div className="text-sm text-gray-600 flex items-center gap-2">
                    <DollarSign className="w-4 h-4 text-gray-400" /> Tarifa Base
                  </div>
                  <div className="max-w-[60%] text-right text-sm font-bold text-indigo-800">
                    {tariffs[zone.id] ? (
                      tariffs[zone.id].revision === 0 ? (
                        "Tarifas USD sin configurar"
                      ) : (
                        <>
                          <span className="block">
                            {moneyText(tariffs[zone.id].base_usd!, "USD")}
                          </span>
                          <span className="block text-xs font-normal">
                            {moneyText(tariffs[zone.id].per_km_usd!, "USD")} /
                            km · rev. {tariffs[zone.id].revision}
                          </span>
                        </>
                      )
                    ) : (
                      "Tarifas USD no confirmadas"
                    )}
                  </div>
                </div>
              </CardContent>

              <CardFooter className="pt-2 border-t bg-gray-50/50 p-3 gap-2">
                <Button
                  variant="outline"
                  size="sm"
                  className="flex-1 hover:border-indigo-300 hover:text-indigo-700 hover:bg-indigo-50 transition-colors"
                  onClick={() =>
                    router.push(
                      `/manager/fleet/zones/${encodeURIComponent(zone.id)}`,
                    )
                  }
                >
                  <Edit className="w-3 h-3 mr-2" />{" "}
                  {canWrite ? "Configurar" : "Consultar"}
                </Button>
                {canWrite && (
                  <Button
                    variant="ghost"
                    size="icon"
                    className="text-red-500 hover:text-red-700 hover:bg-red-50"
                    disabled={
                      createLocked ||
                      (mutation.busy &&
                        mutation.operation?.target.id !== zone.id)
                    }
                    onClick={() => {
                      if (!createLocked)
                        mutation.beginDelete({
                          id: zone.id,
                          name: zone.name,
                          metadata_revision: zone.metadata_revision,
                        });
                    }}
                    aria-label={`${mutation.operation?.target.id === zone.id ? "Revisar eliminación de" : "Eliminar zona"} ${zone.name}`}
                    title="Eliminar zona"
                  >
                    <Trash2 className="w-4 h-4" />
                  </Button>
                )}
              </CardFooter>
            </Card>
          ))}
        </div>
      )}

      {canWrite && (
        <ZoneCreateDialog
          open={isCreateOpen}
          onOpenChange={setIsCreateOpen}
          onPhaseChange={setCreatePhase}
          onRefresh={handleRefresh}
        />
      )}

      <ZoneMutationDialog control={mutation} deleteLabel="Sí, eliminar" />
    </div>
  );
}

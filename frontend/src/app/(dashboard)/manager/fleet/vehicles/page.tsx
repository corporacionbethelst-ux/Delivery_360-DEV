"use client";

import Link from "next/link";
import { ManagerPageBoundary } from "@/components/layout/ManagerPageBoundary";
import { useAuthStore } from "@/stores/authStore";
import { useFleetCatalogRead, type CatalogReadLease } from "@/hooks/useFleetCatalogRead";
import React, {
  useState,
  useEffect,
  useCallback,
  useMemo,
  useRef,
} from "react";
import { useRouter } from "next/navigation";
import { Card, CardContent, CardHeader } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import {
  Truck,
  Search,
  Plus,
  Filter,
  MoreVertical,
  Edit,
  Trash2,
  AlertTriangle,
  CheckCircle,
  Calendar,
  ShieldAlert,
  Loader2,
  AlertCircle,
  Zap,
  RefreshCw,
  Bike,
  Car,
  ListFilter, // <--- MODIFICACIÓN: Agregado RefreshCw a los imports
} from "lucide-react";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
  DropdownMenuSeparator,
} from "@/components/ui/dropdown-menu";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import {
  vehicleService,
  Vehicle,
  VehicleType,
  VehicleStatus,
} from "@/services/vehicle.service";
import { toast } from "@/lib/feedback";
import {
  OperationNotice,
  OperationsHeader,
  SectionHeading,
  operationStyles,
} from "@/components/operations/OperationsUI";
import { VehicleDeactivationDialog } from "@/components/vehicles/VehicleDeactivationDialog";

// --- Configuración Visual ---

const STATUS_CONFIG: Record<
  VehicleStatus,
  { label: string; colorClass: string; icon: any }
> = {
  ACTIVO: {
    label: "Activo",
    colorClass: "bg-green-100 text-green-800 border-green-200",
    icon: CheckCircle,
  },
  MANTENIMIENTO: {
    label: "Mantenimiento",
    colorClass: "bg-yellow-100 text-yellow-800 border-yellow-200",
    icon: AlertTriangle,
  },
  BAJA: {
    label: "Dado de Baja",
    colorClass: "bg-red-100 text-red-800 border-red-200",
    icon: ShieldAlert,
  },
};

const TYPE_CONFIG = {
  MOTO: { icon: Bike, label: "Motocicleta" },
  AUTO: { icon: Car, label: "Automóvil" },
  FURGONETA: { icon: Truck, label: "Furgoneta" },
  BICICLETA: { icon: Bike, label: "Bicicleta" },
};

export default function VehiclesPage() {
  return <ManagerPageBoundary scope="vehicle-catalog" roles={["GERENTE", "SUPERADMIN", "OPERADOR"]}><VehicleCatalog /></ManagerPageBoundary>;
}
function VehicleCatalog() {
  const { user } = useAuthStore();
  const canWrite = !!user && ["GERENTE", "SUPERADMIN"].includes(user.role);
  const { busy, begin, cancel } = useFleetCatalogRead();
  const router = useRouter();

  // Estados
  const [vehicles, setVehicles] = useState<Vehicle[]>([]);
  const [loading, setLoading] = useState(true);
  const [isRefreshing, setIsRefreshing] = useState(false); // <--- MODIFICACIÓN: Estado para el botón de actualizar
  const [error, setError] = useState<string | null>(null);
  const [confirmedQuery, setConfirmedQuery] = useState<{
    type: string;
    search: string;
  } | null>(null);


  // Filtros
  const [searchInput, setSearchInput] = useState("");
  const [searchTerm, setSearchTerm] = useState("");
  const [filterType, setFilterType] = useState<VehicleType | "ALL">("ALL");

  // Acciones
  const [vehicleToDeactivate, setVehicleToDeactivate] =
    useState<Vehicle | null>(null);
  const reviewOnlyVehicleIds = useRef(new Set<string>());

  // Carga de datos
  const loadVehicles = useCallback(
    async (isRefresh = false) => {
      let lease: CatalogReadLease | null = null;
      try {
        lease = begin(() => {
          setLoading(false); setIsRefreshing(false);
          const message = "La consulta de vehículos superó los 30 segundos. Puedes reintentar; no hubo reintento automático.";
          setError(message); toast.error(message);
        }, true);
        if (!lease) return;
        if (isRefresh) setIsRefreshing(true); else setLoading(true);
        setError(null);
        const data = await vehicleService.getAll({ type: filterType, search: searchTerm, limit: 500 }, lease.signal);
        lease.assertCurrent();
        setVehicles(data);
        setConfirmedQuery({ type: filterType, search: searchTerm });
      } catch (err: unknown) {
        if (lease && !lease.isCurrent()) return;
        const message = err instanceof Error ? err.message : "No se pudieron cargar los vehículos.";
        setError(message); toast.error(message);
      } finally {
        if (!lease || lease.isCurrent()) { setLoading(false); setIsRefreshing(false); }
        lease?.finish();
      }
    },
    [filterType, searchTerm, begin],
  );

  useEffect(() => {
    const timeoutId = window.setTimeout(() => {
      setSearchTerm(searchInput.trim());
    }, 350);

    return () => window.clearTimeout(timeoutId);
  }, [searchInput]);

  useEffect(() => {
    loadVehicles();
  }, [loadVehicles]);

  // <--- MODIFICACIÓN: Función handler para el botón Actualizar
  const handleRefresh = () => {
    loadVehicles(true);
  };

  // El backend ya aplica búsqueda y filtro por tipo con parámetros normalizados.
  const filteredVehicles = useMemo(() => vehicles, [vehicles]);

  return (
    <div className={operationStyles.page}>
      <p className="rounded-xl border border-indigo-200 bg-indigo-50 p-4 text-sm text-indigo-950">Los indicadores de esta gestión corresponden a los vehículos cargados, hasta 500. {canWrite ? "Abre «Inventario completo y totales» para consultar toda la selección." : "Esta lista de consulta está limitada; no representa un inventario completo."}</p>
      {/* Header */}
      <OperationsHeader
        icon={Truck}
        eyebrow="Flota · Vehículos"
        title="Flota de Vehículos"
        description={canWrite ? "Gestiona el inventario, seguros y asignaciones de vehículos." : "Consulta los vehículos cargados, sus seguros y asignaciones registradas."}
        actions={
          <div className="flex w-full min-w-0 max-w-full flex-wrap items-center gap-2 xl:max-w-sm">
            {canWrite && <Link href="/manager/fleet/vehicles/inventory" className={operationStyles.button}>Inventario completo y totales</Link>}
            <Button
              variant="outline"
              className={operationStyles.button}
              onClick={handleRefresh}
              disabled={isRefreshing || loading}
            >
              <RefreshCw
                aria-hidden="true"
                className={`h-4 w-4 ${isRefreshing ? "animate-spin motion-reduce:animate-none" : ""}`}
              />
              Actualizar
            </Button>
            {busy && <Button variant="outline" className={operationStyles.button} onClick={() => {
              if (cancel()) { setLoading(false); setIsRefreshing(false); toast.info("Consulta de vehículos cancelada. Se conserva la última lista confirmada."); }
            }}>Cancelar consulta</Button>}
            {canWrite && <Button
              className={operationStyles.primaryButton}
              onClick={() => router.push("/manager/fleet/vehicles/new")}
              disabled={loading}
            >
              <Plus aria-hidden="true" className="h-4 w-4" />
              Registrar Vehículo
            </Button>}
          </div>
        }
      />

      {/* Alertas */}
      {error && (
        <Alert
          variant="destructive"
          className="max-w-7xl mx-auto bg-red-50 border-red-200"
        >
          <AlertCircle className="h-4 w-4" />
          <AlertTitle>Error</AlertTitle>
          <AlertDescription className="flex items-center justify-between">
            {error}
            <Button
              variant="ghost"
              size="sm"
              onClick={() => loadVehicles()}
              className="ml-auto text-red-700 hover:text-red-900 hover:bg-red-100"
            >
              Reintentar
            </Button>
          </AlertDescription>
        </Alert>
      )}

      {/* Panel de Filtros */}
      {canWrite && <Link href="/manager/fleet/vehicles/registration" className="mb-4 inline-flex rounded-xl border border-indigo-200 bg-indigo-50 px-4 py-3 font-semibold text-indigo-900">Registrar con comprobante recuperable</Link>}
      <Card className={operationStyles.panel}>
        <CardHeader className="pb-4">
          <SectionHeading
            icon={ListFilter}
            title="Buscar en la flota"
            description="La búsqueda y el tipo se consultan juntos. Hasta 500 vehículos por consulta; no es un total global."
          />
        </CardHeader>
        <CardContent className="p-4 flex flex-col md:flex-row gap-4 items-center">
          <div className="relative w-full md:flex-1">
            <Search className="absolute left-3 top-1/2 transform -translate-y-1/2 text-slate-400 w-4 h-4" />
            <Input
              aria-label="Buscar vehículos por placa, modelo o repartidor"
              placeholder="Buscar por placa, modelo o repartidor..."
              value={searchInput}
              onChange={(e) => setSearchInput(e.target.value)}
              className={`${operationStyles.field} pl-9`}
              disabled={loading}
            />
          </div>
          <div className="flex items-center gap-2 w-full md:w-auto">
            <div className="hidden md:flex items-center justify-center w-8 h-10 bg-slate-100 rounded-lg text-slate-500">
              <Filter className="w-4 h-4" />
            </div>
            <select
              aria-label="Tipo de vehículo en la consulta"
              value={filterType}
              onChange={(e) =>
                setFilterType(e.target.value as VehicleType | "ALL")
              }
              className={`${operationStyles.field} md:w-auto`}
              disabled={loading}
            >
              <option value="ALL">Todos los tipos</option>
              <option value="MOTO">Motos</option>
              <option value="AUTO">Autos</option>
              <option value="FURGONETA">Furgonetas</option>
              <option value="BICICLETA">Bicicletas</option>
            </select>
          </div>
        </CardContent>
      </Card>

      {confirmedQuery && (
        <OperationNotice>
          <p className="font-semibold">
            Consulta cargada: tipo{" "}
            {confirmedQuery.type === "ALL" ? "Todos" : confirmedQuery.type};
            búsqueda {confirmedQuery.search || "Sin búsqueda"}.
          </p>
          <p>
            {vehicles.length} vehículos cargados.{" "}
            {error
              ? "Se conserva la última consulta confirmada."
              : "Alcance limitado a los registros recibidos."}
          </p>
        </OperationNotice>
      )}
      {/* Tabla de Datos */}
      <Card className={`${operationStyles.panel} overflow-hidden`}>
        <CardContent className="p-0">
          {loading ? (
            <div className="flex flex-col items-center justify-center py-20 bg-white">
              <Loader2 className="animate-spin h-10 w-10 text-blue-600 mb-4" />
              <p className="text-slate-500 font-medium">Cargando flota...</p>
            </div>
          ) : error && filteredVehicles.length === 0 ? (
            <div className="p-5">
              <OperationNotice>
                El inventario no está confirmado. Reintenta la consulta para
                conocer los vehículos.
              </OperationNotice>
            </div>
          ) : !confirmedQuery ? (
            <div className="p-5"><OperationNotice role="status">Consulta de vehículos no confirmada. Pulsa Actualizar para consultar.</OperationNotice></div>
          ) : filteredVehicles.length === 0 ? (
            <div className="flex flex-col items-center justify-center py-20 bg-white text-center">
              <div className="bg-slate-100 p-4 rounded-full mb-4">
                <Truck className="w-8 h-8 text-slate-400" />
              </div>
              <h3 className="text-lg font-semibold text-slate-900">
                No se encontraron vehículos
              </h3>
              <p className="text-slate-500 max-w-sm mt-2">
                {canWrite ? "Intenta ajustar los filtros o registra un nuevo vehículo para comenzar." : "Intenta ajustar los filtros o solicita una revisión del catálogo a un responsable."}
              </p>
            </div>
          ) : (
            <div
              className="overflow-x-auto focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-600"
              tabIndex={0}
              role="region"
              aria-label="Inventario de vehículos, desplazamiento horizontal"
            >
              <table className="w-full min-w-[900px] text-sm text-left">
                <caption className="sr-only">
                  Vehículos de la consulta cargada, hasta 500 registros
                </caption>
                <thead className="text-xs text-slate-500 uppercase bg-slate-50 border-b border-slate-200">
                  <tr>
                    <th scope="col" className="px-6 py-4 font-semibold">
                      Vehículo
                    </th>
                    <th scope="col" className="px-6 py-4 font-semibold">
                      Placa
                    </th>
                    <th scope="col" className="px-6 py-4 font-semibold">
                      Asignado a
                    </th>
                    <th scope="col" className="px-6 py-4 font-semibold">
                      Seguro
                    </th>
                    <th scope="col" className="px-6 py-4 font-semibold">
                      Estado
                    </th>
                    <th
                      scope="col"
                      className="px-6 py-4 text-right font-semibold"
                    >
                      Acciones
                    </th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 bg-white">
                  {filteredVehicles.map((vehicle) => {
                    const statusCfg = STATUS_CONFIG[vehicle.status] ?? {
                      label: vehicle.status || "Estado no informado",
                      colorClass:
                        "bg-slate-100 text-slate-700 border-slate-200",
                      icon: AlertCircle,
                    };
                    const typeCfg = TYPE_CONFIG[vehicle.type] ?? {
                      icon: Truck,
                      label: vehicle.type || "Tipo no informado",
                    };
                    const TypeIcon = typeCfg.icon;
                    const StatusIcon = statusCfg.icon;

                    return (
                      <tr
                        key={vehicle.id}
                        className="hover:bg-slate-50/80 transition-colors group"
                      >
                        <td className="px-6 py-4">
                          <div className="flex items-center gap-3">
                            <span className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl border border-blue-200 bg-blue-50 text-blue-700">
                              <TypeIcon
                                aria-hidden="true"
                                className="h-6 w-6"
                              />
                            </span>
                            <div>
                              <div className="font-semibold text-slate-900">
                                {vehicle.model}
                              </div>
                              <div className="mt-1 text-xs text-slate-500">
                                {typeCfg.label} · {vehicle.year} ·{" "}
                                {vehicle.color}
                              </div>
                            </div>
                          </div>
                        </td>
                        <td className="px-6 py-4 font-mono font-medium text-slate-700 uppercase tracking-wide">
                          {vehicle.plate}
                        </td>
                        <td className="px-6 py-4">
                          {vehicle.rider_name ? (
                            <div className="flex items-center gap-2">
                              <div className="w-7 h-7 rounded-full bg-blue-100 text-blue-700 flex items-center justify-center text-xs font-bold ring-2 ring-white shadow-sm">
                                {vehicle.rider_name.charAt(0).toUpperCase()}
                              </div>
                              <span className="font-medium text-slate-700 truncate max-w-[150px]">
                                {vehicle.rider_name}
                              </span>
                            </div>
                          ) : (
                            <span className="text-slate-600 text-xs italic flex items-center gap-1">
                              <Zap aria-hidden="true" className="w-3 h-3" />{" "}
                              {vehicle.rider_id || vehicle.rider_profile_id
                                ? "Nombre de repartidor no informado"
                                : "Sin asignar"}
                            </span>
                          )}
                        </td>
                        <td className="px-6 py-4">
                          <div className="flex items-center gap-2">
                            <Calendar
                              className={`w-4 h-4 ${!vehicle.insurance_expiry ? "text-slate-300" : "text-slate-400"}`}
                            />
                            <span
                              className={`text-xs ${!vehicle.insurance_expiry ? "text-slate-600" : "text-slate-600 font-medium"}`}
                            >
                              {vehicle.insurance_expiry || "Fecha no informada"}
                            </span>
                          </div>
                        </td>
                        <td className="px-6 py-4">
                          <Badge
                            className={`${statusCfg.colorClass} border font-medium text-xs px-2.5 py-1 shadow-sm`}
                          >
                            <StatusIcon className="w-3 h-3 mr-1.5" />
                            {statusCfg.label}
                          </Badge>
                        </td>
                        <td className="px-6 py-4 text-right">
                          {canWrite ? <DropdownMenu>
                            <DropdownMenuTrigger asChild>
                              <Button
                                variant="ghost"
                                size="icon"
                                aria-label={`Acciones de vehículo ${vehicle.plate}`}
                                className="rounded-xl text-slate-600 hover:bg-blue-50 hover:text-blue-800 focus-visible:ring-2 focus-visible:ring-blue-600"
                              >
                                <MoreVertical className="w-4 h-4" />
                              </Button>
                            </DropdownMenuTrigger>
                            <DropdownMenuContent align="end" className="w-48">
                              <DropdownMenuItem
                                onClick={() =>
                                  router.push(
                                    `/manager/fleet/vehicles/${encodeURIComponent(vehicle.id)}`,
                                  )
                                }
                              >
                                <Edit className="w-4 h-4 mr-2 text-slate-600" />{" "}
                                Editar Detalles
                              </DropdownMenuItem>
                              <DropdownMenuSeparator />
                              {vehicle.status !== "BAJA" ? (
                                <DropdownMenuItem
                                  className="text-red-600 focus:text-red-700 focus:bg-red-50 cursor-pointer"
                                  onClick={() => {
                                    setVehicleToDeactivate({ ...vehicle });
                                  }}
                                >
                                  <Trash2 className="w-4 h-4 mr-2" /> Dar de
                                  baja
                                </DropdownMenuItem>
                              ) : (
                                <DropdownMenuItem
                                  disabled
                                  className="text-slate-400 cursor-not-allowed"
                                >
                                  <ShieldAlert className="w-4 h-4 mr-2" /> Ya
                                  dado de baja
                                </DropdownMenuItem>
                              )}
                            </DropdownMenuContent>
                          </DropdownMenu> : <span className="text-xs text-slate-600">Solo consulta</span>}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </CardContent>
      </Card>

      {canWrite && vehicleToDeactivate && (
        <VehicleDeactivationDialog
          key={vehicleToDeactivate.id}
          vehicle={vehicleToDeactivate}
          initiallyUncertain={reviewOnlyVehicleIds.current.has(
            vehicleToDeactivate.id,
          )}
          onUncertain={(id) => {
            reviewOnlyVehicleIds.current.add(id);
          }}
          onConfirmed={() => {
            setVehicleToDeactivate(null);
            void loadVehicles(true);
          }}
          onClose={() => {
            const uncertain = reviewOnlyVehicleIds.current.has(
              vehicleToDeactivate.id,
            );
            setVehicleToDeactivate(null);
            if (uncertain) void loadVehicles(true);
          }}
        />
      )}
    </div>
  );
}

"use client";
import { useEffect, useMemo, useRef, useState } from "react";
import {
  MapPinned,
  RefreshCw,
  Search,
  Radio,
  Users,
  Package,
  ShieldCheck,
  Phone,
} from "lucide-react";
import { Input } from "@/components/ui/input";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogDescription,
  DialogFooter,
} from "@/components/ui/dialog";
import { DeliveryMap } from "@/components/maps/DeliveryMap";
import { useTrackingWebSocket } from "@/hooks/useTrackingWebSocket";
import { useLiveMapData } from "@/hooks/useLiveMapData";
import { mergeMapPositions } from "@/lib/live-map-data";
import { positionObservedAt } from "@/lib/operational-map";
import { riderMapTelephone } from "@/lib/rider-map";
import { capturePrivateTask } from "@/lib/private-task";
const WS_ACTIVE =
  (process.env.NEXT_PUBLIC_TRACKING_WS || "true").toLowerCase() !== "false";
const STATES = {
  ALL: "Todos",
  ONLINE: "En línea",
  BUSY: "Con orden",
  OFFLINE: "Desconectados",
};
export function OperationalLiveMap({
  scopeGeneration,
}: {
  scopeGeneration: number;
}) {
  const [search, setSearch] = useState(""),
    [filter, setFilter] = useState<keyof typeof STATES>("ALL");
  const [modal, setModal] = useState<string | null>(null);
  const shown = useRef<string | null>(null),
    successful = useRef(0);
  const { positions, isConnected, latencyMs, reconnect } = useTrackingWebSocket(
    "dashboard",
    {
      enabled: WS_ACTIVE,
    },
  );
  const {
    riders: base,
    orders,
    onlineWithoutLocation,
    isLoadingInitial,
    isRefreshing,
    error,
    accessDenied,
    fetchData,
    readRevision,
  } = useLiveMapData(isConnected);
  const riders = useMemo(
    () =>
      accessDenied || !readRevision ? [] : mergeMapPositions(base, positions),
    [base, positions, accessDenied, readRevision],
  );
  const filtered = useMemo(
    () =>
      riders.filter(
        (r) =>
          [r.name, r.id, r.orderId, r.phone]
            .filter(Boolean)
            .join(" ")
            .toLocaleLowerCase("es")
            .includes(search.trim().toLocaleLowerCase("es")) &&
          (filter === "ALL" || r.status === filter),
      ),
    [riders, search, filter],
  );
  useEffect(() => {
    if (readRevision > successful.current) {
      successful.current = readRevision;
      shown.current = null;
    }
    if (error && shown.current !== error) {
      shown.current = error;
      setModal(error);
    }
  }, [error, readRevision]);
  function current() {
    try {
      return capturePrivateTask().generation === scopeGeneration;
    } catch {
      return false;
    }
  }
  function contact(phone: string) {
    const href = riderMapTelephone(phone);
    if (href && current()) window.location.href = href;
  }
  function retry() {
    if (current()) void fetchData(true);
  }
  return (
    <div className="mx-auto max-w-[1600px] space-y-5 p-4 md:p-6">
      <header className="rounded-2xl border border-sky-100 bg-gradient-to-br from-sky-50 via-indigo-50 to-violet-50 p-5 shadow-sm sm:p-6">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="flex items-start gap-3">
            <span className="rounded-2xl bg-indigo-600 p-3 text-white">
              <MapPinned aria-hidden="true" className="h-6 w-6" />
            </span>
            <div className="min-w-0">
              <p className="text-xs font-medium uppercase tracking-wide text-indigo-600">
                Coordinación de operaciones
              </p>
              <h1 className="break-words text-2xl font-semibold text-slate-900">
                Mapa en vivo
              </h1>
            </div>
          </div>
          <Button
            variant="outline"
            disabled={isRefreshing || isLoadingInitial}
            onClick={retry}
          >
            <RefreshCw
              aria-hidden="true"
              className={`mr-2 h-4 w-4 ${isRefreshing ? "animate-spin" : ""}`}
            />
            {isRefreshing ? "Actualizando…" : "Actualizar"}
          </Button>
        </div>
        <p className="mt-4 text-sm text-slate-600">
          Consulta las ubicaciones recibidas y los destinos disponibles. Cada
          punto conserva su fecha; revisa su antigüedad al coordinar una
          entrega.
        </p>
        <div className="mt-3 flex flex-wrap items-center gap-3 text-xs">
          <Badge variant="outline">
            <Radio aria-hidden="true" className="mr-1 h-3 w-3" />
            {WS_ACTIVE && isConnected
              ? "Canal conectado"
              : "Consulta periódica"}
            {WS_ACTIVE && isConnected && latencyMs != null
              ? ` · ${latencyMs} ms`
              : ""}
          </Badge>
          <span className="text-slate-600">Visor OpenStreetMap</span>
          {WS_ACTIVE && !isConnected && (
            <Button
              size="sm"
              variant="ghost"
              onClick={() => {
                if (current()) reconnect();
              }}
            >
              Reconectar canal
            </Button>
          )}
        </div>
        <p
          role="status"
          className="mt-3 flex items-start gap-2 rounded-xl bg-white/80 p-3 text-xs text-indigo-900"
        >
          <ShieldCheck aria-hidden="true" className="h-4 w-4 shrink-0" />
          {accessDenied
            ? "Acceso pendiente de verificación. Las ubicaciones están ocultas."
            : error
              ? "Consulta pendiente de recuperación. Puedes consultar de nuevo."
              : isLoadingInitial
                ? "Consultando ubicaciones…"
                : "Ubicaciones recibidas por consulta y, cuando está conectado, por el canal de seguimiento."}
        </p>
      </header>
      <section
        aria-label="Alcance del mapa"
        className="grid gap-3 sm:grid-cols-3"
      >
        {[
          {
            label: "Repartidores con ubicación en el mapa",
            value: riders.length,
            Icon: Users,
          },
          {
            label: "Destinos activos representables en la consulta",
            value: accessDenied ? 0 : orders.length,
            Icon: Package,
          },
          {
            label: "En línea sin coordenadas válidas en el catálogo",
            value: accessDenied ? 0 : onlineWithoutLocation,
            Icon: MapPinned,
          },
        ].map(({ label, value, Icon }) => (
          <div
            key={label}
            className="min-w-0 rounded-xl border border-slate-200 bg-white p-4 shadow-sm"
          >
            <Icon aria-hidden="true" className="h-4 w-4 text-indigo-600" />
            <p className="mt-2 text-2xl font-semibold text-slate-900">
              {isLoadingInitial || !readRevision ? "—" : value}
            </p>
            <p className="mt-1 text-xs text-slate-600">{label}</p>
          </div>
        ))}
      </section>
      <section
        aria-label="Filtros de repartidores"
        className="flex flex-wrap gap-3 rounded-xl border border-slate-200 bg-white p-4"
      >
        <div className="relative min-w-0 flex-[2_1_15rem]">
          <Search
            aria-hidden="true"
            className="absolute left-3 top-3 h-4 w-4 text-slate-400"
          />
          <Input
            aria-label="Buscar repartidor"
            placeholder="Nombre, teléfono, orden o identificador"
            className="pl-9"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
        </div>
        <select
          aria-label="Disponibilidad"
          value={filter}
          onChange={(e) => setFilter(e.target.value as keyof typeof STATES)}
          className="h-10 min-w-0 flex-[1_1_10rem] rounded-md border border-input bg-background px-3 text-sm"
        >
          {Object.entries(STATES).map(([value, label]) => (
            <option key={value} value={value}>
              {label}
            </option>
          ))}
        </select>
      </section>
      <div className="grid min-w-0 gap-4 lg:grid-cols-[20rem_minmax(0,1fr)]">
        <section
          aria-label="Repartidores consultados"
          className="order-2 min-w-0 rounded-2xl border border-slate-200 bg-white shadow-sm lg:order-1"
        >
          <div className="border-b border-slate-100 p-4">
            <h2 className="font-semibold text-slate-800">
              Repartidores en el mapa
            </h2>
            <p className="mt-1 text-xs text-slate-600">
              {error && !readRevision
                ? "Consulta completa pendiente. "
                : `${filtered.length} de ${riders.length} según los filtros. `}
              Fechas en America/Caracas.
            </p>
          </div>
          <div className="max-h-[48dvh] space-y-3 overflow-y-auto p-3 lg:max-h-[66dvh]">
            {filtered.map((r) => {
              const telephone = riderMapTelephone(r.phone);
              return (
                <article
                  key={r.id}
                  aria-label={`Repartidor: ${r.name}`}
                  className="min-w-0 space-y-2 rounded-xl border border-slate-200 bg-slate-50 p-3"
                >
                  <h3 className="break-words font-semibold text-slate-800">
                    {r.name}
                  </h3>
                  <Badge variant="outline">
                    {r.status === "ONLINE"
                      ? "En línea"
                      : r.status === "BUSY"
                        ? "Con orden"
                        : "Desconectado"}
                  </Badge>
                  <p className="break-all text-xs text-slate-500">{r.id}</p>
                  <p className="break-words text-xs text-slate-600">
                    Ubicación recibida:{" "}
                    {positionObservedAt(r.positionTimestamp)}
                  </p>
                  <p className="break-all text-xs text-slate-600">
                    Coordenadas recibidas: {r.lat}, {r.lng}
                  </p>
                  {r.orderId && (
                    <p className="break-all text-xs text-slate-600">
                      Orden: {r.orderId}
                    </p>
                  )}
                  {telephone ? (
                    <a
                      href={telephone}
                      onClick={(e) => {
                        if (!current()) e.preventDefault();
                      }}
                      className="inline-flex min-h-10 items-center gap-2 rounded-lg border border-indigo-200 bg-white px-3 py-2 text-sm font-medium text-indigo-700"
                    >
                      <Phone aria-hidden="true" className="h-4 w-4" />
                      Contactar a {r.name}
                    </a>
                  ) : (
                    <p className="text-xs text-slate-500">
                      Sin teléfono utilizable
                    </p>
                  )}
                </article>
              );
            })}
            {!filtered.length && (
              <p className="p-3 text-sm text-slate-600">
                {accessDenied
                  ? "Consulta tu acceso antes de mostrar ubicaciones."
                  : isLoadingInitial
                    ? "Consultando repartidores…"
                    : error && !readRevision
                      ? "Aún no hay una consulta completa de ubicaciones."
                      : riders.length
                        ? "No hay coincidencias con estos filtros."
                        : "La consulta no contiene repartidores con ubicación representable."}
              </p>
            )}
          </div>
        </section>
        <section
          aria-label="Visor cartográfico operativo"
          className="order-1 min-w-0 rounded-2xl border border-slate-200 bg-white p-3 shadow-sm lg:order-2"
        >
          <div className="mb-3">
            <h2 className="font-semibold text-slate-800">
              Ubicaciones y destinos consultados
            </h2>
            <p className="mt-1 text-xs text-slate-600">
              Destinos de órdenes activas del catálogo consultado en páginas de
              50. Los filtros afectan la lista y los puntos de repartidores.
            </p>
            {!riders.length && !orders.length && !isLoadingInitial && (
              <p className="mt-2 text-xs text-slate-600">
                Caracas es la referencia inicial del visor cuando no hay puntos
                disponibles.
              </p>
            )}
          </div>
          <div className="relative isolate h-[55dvh] min-h-[360px] min-w-0 overflow-hidden rounded-xl lg:h-[66dvh]">
            {isLoadingInitial ? (
              <p role="status" className="p-4 text-sm text-slate-600">
                Consultando ubicaciones para el visor…
              </p>
            ) : (
              <DeliveryMap
                riders={filtered.map((r) => ({
                  ...r,
                  lastUpdate: positionObservedAt(r.positionTimestamp),
                }))}
                orders={accessDenied ? [] : orders}
                onContactRider={contact}
              />
            )}
          </div>
        </section>
      </div>
      <Dialog
        open={!!modal}
        onOpenChange={(open) => {
          if (!open) setModal(null);
        }}
      >
        <DialogContent className="max-h-[90dvh] w-[calc(100vw-2rem)] overflow-y-auto sm:max-w-md">
          <DialogHeader>
            <DialogTitle>No se pudo actualizar el mapa</DialogTitle>
            <DialogDescription>{modal}</DialogDescription>
          </DialogHeader>
          <DialogFooter className="gap-2">
            <Button variant="outline" onClick={() => setModal(null)}>
              Cerrar
            </Button>
            <Button
              disabled={isRefreshing}
              onClick={() => {
                setModal(null);
                retry();
              }}
            >
              Consultar de nuevo
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}

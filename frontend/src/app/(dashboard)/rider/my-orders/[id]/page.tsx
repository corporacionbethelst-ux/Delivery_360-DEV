"use client";
import { showAlert, toast } from "@/lib/feedback";

import { useCallback, useEffect, useRef, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import {
  orderService,
  type Order,
  type DeliverySummary,
} from "@/services/order.service";
import { capturePrivateTask } from "@/lib/private-task";
import { getCredentialGeneration } from "@/lib/auth-session";
import { ManagerPageBoundary } from "@/components/layout/ManagerPageBoundary";
import { RiderDeliveryConfirmation } from "@/components/deliveries/RiderDeliveryConfirmation";
import {
  deliveryService,
  FailureCause,
  type UpdateStatusPayload,
} from "@/services/delivery.service";
import { DeliveryStatus } from "@/types/delivery";
import {
  Package,
  Clock,
  DollarSign,
  AlertCircle,
  CheckCircle,
  Truck,
  XCircle,
  MapPin,
  Phone,
  MessageSquare,
} from "lucide-react";
import Link from "next/link";
import { useAuthStore } from "@/stores/authStore";
import { deliveryBonusService } from "@/services/delivery-bonus-exact.service";
import type { BonusRecord } from "@/lib/delivery-bonus-exact";
import { BonusBreakdownCard } from "@/components/productivity/BonusBreakdownCard";
import { settingsTime } from "@/lib/bonus-settings-exact";
import { isDeliveryCancelled, isDeliveryTerminal } from "@/lib/delivery-status";

import { FAILURE_CAUSES } from "@/lib/delivery-failure";

// Operational timestamps are stored in UTC and displayed in Venezuela.
const safeDate = (value: string | Date | null | undefined): string => {
  if (!value) return "--:--";
  if (value instanceof Date && !Number.isFinite(value.getTime()))
    return "--:--";
  const text = value instanceof Date ? value.toISOString() : value;
  const date = new Date(
    /(?:Z|[+-]\d{2}:?\d{2})$/i.test(text) ? text : text + "Z",
  );
  return Number.isFinite(date.getTime())
    ? date.toLocaleTimeString("es-VE", {
        timeZone: "America/Caracas",
        hour: "2-digit",
        minute: "2-digit",
        hour12: false,
      })
    : "--:--";
};
function verifiedCompletion(
  value: unknown,
  deliveryId: string,
  orderId: string,
) {
  if (!value || typeof value !== "object" || Array.isArray(value)) return false;
  const raw = value as Record<string, unknown>;
  return (
    raw.id === deliveryId &&
    raw.order_id === orderId &&
    raw.status === DeliveryStatus.COMPLETADA
  );
}
interface CompletionTarget {
  orderId: string;
  deliveryId: string;
  generation: number;
}
const RIDER_ROLES = ["REPARTIDOR"];
export default function RiderOrderDetailPage() {
  const params = useParams();
  const id = typeof params.id === "string" ? params.id : "";
  return (
    <ManagerPageBoundary scope={`rider-order-detail:${id}`} roles={RIDER_ROLES}>
      {id ? (
        <RiderOrderDetailContent id={id} />
      ) : (
        <p role="alert">Identificador de orden no válido.</p>
      )}
    </ManagerPageBoundary>
  );
}
function RiderOrderDetailContent({ id }: { id: string }) {
  const router = useRouter();
  const { user } = useAuthStore();
  const actorId = user?.id,
    actorRole = user?.role;
  const alive = useRef(false),
    sequence = useRef(0);

  const [order, setOrder] = useState<Order | null>(null);
  const [delivery, setDelivery] = useState<DeliverySummary | null>(null);
  const [loading, setLoading] = useState(true);
  const [actionLoading, setActionLoading] = useState<string | null>(null);

  const [showFailModal, setShowFailModal] = useState(false);
  const generation = useRef(getCredentialGeneration());
  const mutationLock = useRef(false);
  const reviewLock = useRef(false);
  const renderedRead = sequence.current;
  const reading = useRef(true);
  const completionRef = useRef<CompletionTarget | null>(null);
  const [completion, setCompletion] = useState<CompletionTarget | null>(null);
  const [completionError, setCompletionError] = useState<string | null>(null);
  const [needsReview, setNeedsReview] = useState(false);
  const active = () =>
    alive.current && generation.current === getCredentialGeneration();
  const closeCompletion = () => {
    if (mutationLock.current) return;
    completionRef.current = null;
    setCompletion(null);
    setCompletionError(null);
  };

  // Nuevo estado para causa seleccionada
  const [selectedFailureCause, setSelectedFailureCause] = useState<
    FailureCause | ""
  >("");
  const [failNotes, setFailNotes] = useState(""); // Opcional: notas adicionales

  const [error, setError] = useState<string | null>(null);

  const [bonus, setBonus] = useState<BonusRecord | null>(null);
  const [bonusError, setBonusError] = useState<string | null>(null);
  const [bonusLoading, setBonusLoading] = useState(false);
  const [bonusContext, setBonusContext] = useState<{
    at: string;
    hash: string;
  } | null>(null);
  const loadOrderData = useCallback(async () => {
    if (!alive.current || generation.current !== getCredentialGeneration())
      return null;
    const ticket = ++sequence.current;
    let task: ReturnType<typeof capturePrivateTask> | undefined;
    const current = () =>
      alive.current &&
      ticket === sequence.current &&
      generation.current === getCredentialGeneration() &&
      (!task || task.isCurrent());
    reading.current = true;
    setLoading(true);
    setError(null);
    setOrder(null);
    setDelivery(null);
    setBonus(null);
    setBonusError(null);
    setBonusContext(null);
    try {
      task = capturePrivateTask();
      const data = await orderService.getById(id);
      if (!current()) return;
      if (!data || data.id !== id)
        throw new Error("No se pudo confirmar la identidad de la orden.");
      if (data.delivery && (!data.delivery.id || data.delivery.order_id !== id))
        throw new Error("Identidad de entrega no confirmada");
      setOrder(data);
      setDelivery(data.delivery ?? null);
      reviewLock.current = false;
      setNeedsReview(false);
      setBonusLoading(true);
      try {
        if (!actorId || !actorRole)
          throw new Error("La sesión no permite confirmar el bono.");
        const result = await deliveryBonusService.read([id], {
          user_id: actorId,
          role: actorRole,
        });
        if (!current()) return;
        const recorded = result.records[0],
          embedded = data.delivery;
        if (embedded && recorded.delivery_id !== embedded.id)
          throw new Error(
            "La identidad de la entrega cambió; recarga antes de consultar su bono.",
          );
        setBonus(recorded);
        setBonusContext({
          at: result.generated_at,
          hash: result.content_sha256,
        });
      } catch {
        if (current())
          setBonusError(
            "No se pudo confirmar el bono conservado. Su importe no se reemplaza por cero.",
          );
      } finally {
        if (current()) setBonusLoading(false);
      }
      return data;
    } catch {
      if (current()) {
        const message =
          "No se pudo confirmar la orden. Revisa tu sesión y vuelve a consultar antes de realizar otra acción.";
        setOrder(null);
        setDelivery(null);
        setError(message);
        showAlert(message, { title: "Revisa la consulta de la orden" });
      }
      return null;
    } finally {
      if (current()) {
        reading.current = false;
        setLoading(false);
      }
    }
  }, [id, actorId, actorRole]);
  useEffect(() => {
    const requests = sequence;
    alive.current = true;
    void loadOrderData();
    return () => {
      alive.current = false;
      requests.current++;
      completionRef.current = null;
    };
  }, [loadOrderData]);

  const canTransitionTo = (target: DeliveryStatus): boolean => {
    if (
      !delivery ||
      needsReview ||
      reviewLock.current ||
      isDeliveryTerminal(delivery.status) ||
      order?.status === "CANCELADO"
    )
      return false;

    switch (delivery.status) {
      case DeliveryStatus.INICIADA:
        return (
          target === DeliveryStatus.EN_PICKUP ||
          target === DeliveryStatus.EN_ROUTE ||
          target === DeliveryStatus.FALLIDA
        );
      case DeliveryStatus.EN_PICKUP:
        return (
          target === DeliveryStatus.EN_ROUTE ||
          target === DeliveryStatus.FALLIDA
        );
      case DeliveryStatus.EN_ROUTE:
        return (
          target === DeliveryStatus.EN_DESTINO ||
          target === DeliveryStatus.COMPLETADA ||
          target === DeliveryStatus.FALLIDA
        );
      case DeliveryStatus.EN_DESTINO:
        return (
          target === DeliveryStatus.COMPLETADA ||
          target === DeliveryStatus.FALLIDA
        );
      default:
        return false;
    }
  };

  const handleQuickAction = (newStatus: DeliveryStatus) => {
    if (
      !delivery ||
      isDeliveryTerminal(delivery.status) ||
      order?.status === "CANCELADO"
    )
      return;

    if (
      !active() ||
      renderedRead !== sequence.current ||
      reviewLock.current ||
      reading.current ||
      mutationLock.current ||
      needsReview ||
      !canTransitionTo(newStatus)
    )
      return;
    if (newStatus === DeliveryStatus.COMPLETADA) {
      const target = {
        orderId: id,
        deliveryId: delivery.id,
        generation: generation.current,
      };
      completionRef.current = target;
      setCompletion(target);
      setCompletionError(null);
      return;
    }
    if (newStatus === DeliveryStatus.FALLIDA) {
      setShowFailModal(true);
      return;
    }

    executeStatusChange(newStatus);
  };

  const executeStatusChange = async (
    newStatus: DeliveryStatus,
    cause?: FailureCause,
    notes?: string,
    otp?: string,
    target?: CompletionTarget,
  ) => {
    if (
      !active() ||
      renderedRead !== sequence.current ||
      reviewLock.current ||
      reading.current ||
      mutationLock.current ||
      needsReview ||
      !delivery ||
      !canTransitionTo(newStatus)
    )
      return;
    if (
      newStatus === DeliveryStatus.COMPLETADA &&
      (!target ||
        completionRef.current !== target ||
        target.orderId !== id ||
        target.deliveryId !== delivery.id ||
        target.generation !== generation.current)
    )
      return;
    let task: ReturnType<typeof capturePrivateTask>;
    try {
      task = capturePrivateTask();
    } catch {
      return;
    }
    const current = () => active() && task.isCurrent();
    const deliveryId = delivery.id;
    mutationLock.current = true;
    setActionLoading(newStatus);
    try {
      if (newStatus === DeliveryStatus.FALLIDA) {
        if (!cause) throw new Error("Causa requerida");
        await deliveryService.failDelivery(deliveryId, cause, notes);
      } else {
        const payload: UpdateStatusPayload = { status: newStatus };
        if (newStatus === DeliveryStatus.COMPLETADA && otp?.trim())
          payload.otp_code = otp.trim();
        const response = await deliveryService.updateStatus(
          deliveryId,
          payload,
        );
        if (!current()) return;
        if (
          newStatus === DeliveryStatus.COMPLETADA &&
          !verifiedCompletion(response, deliveryId, id)
        )
          throw new Error("Resultado no verificable");
      }
      if (!current()) return;
      completionRef.current = null;
      setCompletion(null);
      setCompletionError(null);
      const fresh = await loadOrderData();
      if (!current() || !fresh) return;
      if (
        newStatus === DeliveryStatus.COMPLETADA &&
        (fresh.delivery?.id !== deliveryId ||
          fresh.delivery.status !== DeliveryStatus.COMPLETADA)
      ) {
        reviewLock.current = true;
        setNeedsReview(true);
        showAlert(
          "La consulta no confirma el cierre de esta entrega. Revisa el estado actual antes de realizar otra acción.",
        );
        return;
      }
      toast.success("Estado de la entrega consultado después de actualizar.", {
        position: "bottom-right",
      });
    } catch {
      if (!current()) return;
      reviewLock.current = true;
      completionRef.current = null;
      setNeedsReview(true);
      const message =
        "No se pudo confirmar el resultado. Revisa el código con el destinatario y consulta el estado actual antes de intentar otro envío.";
      if (newStatus === DeliveryStatus.COMPLETADA) setCompletionError(message);
      else showAlert(message);
    } finally {
      if (current()) {
        mutationLock.current = false;
        setActionLoading(null);
        setShowFailModal(false);
        setSelectedFailureCause("");
        setFailNotes("");
      }
    }
  };
  const reviewCurrentState = async () => {
    if (!active() || mutationLock.current) return;
    let task: ReturnType<typeof capturePrivateTask>;
    try {
      task = capturePrivateTask();
    } catch {
      return;
    }
    closeCompletion();
    const fresh = await loadOrderData();
    if (active() && task.isCurrent() && fresh)
      toast.info(
        "Estado consultado. Revisa la entrega antes de realizar otra acción.",
        { position: "bottom-right" },
      );
  };

  if (loading) {
    return (
      <div className="flex items-center justify-center min-h-[60vh]">
        <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-primary"></div>
      </div>
    );
  }

  if (error || !order) {
    return (
      <div className="container mx-auto p-6 text-center">
        <div className="bg-red-50 text-red-600 p-6 rounded-lg inline-block">
          <AlertCircle className="w-12 h-12 mx-auto mb-4" />
          <h2 className="text-xl font-bold mb-2">Error al cargar</h2>
          <p>{error || "La orden no existe o no tienes permiso para verla."}</p>
          <button
            onClick={() => router.push("/rider/my-orders")}
            className="mt-4 px-4 py-2 bg-red-600 text-white rounded hover:bg-red-700"
          >
            Volver a Mis Órdenes
          </button>
        </div>
      </div>
    );
  }

  if (!delivery) {
    return (
      <div className="container mx-auto p-6 text-center">
        <div className="bg-yellow-50 text-yellow-800 p-6 rounded-lg inline-block max-w-md">
          <Clock className="w-12 h-12 mx-auto mb-4 animate-pulse" />
          <h2 className="text-xl font-bold mb-2">Esperando confirmación</h2>
          <p className="mb-4">
            La orden ha sido asignada, pero el sistema de entregas aún no ha
            generado tu hoja de ruta.
          </p>
          <button
            onClick={() => loadOrderData()}
            className="mt-4 px-4 py-2 bg-yellow-600 text-white rounded hover:bg-yellow-700"
          >
            Reintentar Carga
          </button>
        </div>
      </div>
    );
  }

  return (
    <div className="container mx-auto p-4 max-w-5xl space-y-6 pb-20">
      <RiderDeliveryConfirmation
        open={!!completion}
        busy={!!actionLoading}
        reviewRequired={needsReview}
        reference={order.external_id || order.id.slice(0, 8)}
        customer={order.customer_name || "Sin nombre registrado"}
        destination={order.delivery_address || "Dirección no informada"}
        error={completionError}
        close={closeCompletion}
        review={() => void reviewCurrentState()}
        confirm={(code) =>
          void executeStatusChange(
            DeliveryStatus.COMPLETADA,
            undefined,
            undefined,
            code,
            completion ?? undefined,
          )
        }
      />
      {needsReview && !completion && (
        <div
          role="alert"
          className="rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-950"
        >
          Consulta el estado actual antes de realizar otra acción.
          <button
            className="mt-3 block rounded-lg border border-amber-300 bg-white p-3 font-semibold"
            disabled={!!actionLoading}
            onClick={() => void reviewCurrentState()}
          >
            Consultar estado actual
          </button>
        </div>
      )}
      {/* Modal de Reporte de Fallo ACTUALIZADO */}
      {showFailModal && (
        <div className="fixed inset-0 bg-black/60 backdrop-blur-sm flex items-center justify-center z-50 p-4">
          <div
            role="dialog"
            aria-modal="true"
            aria-labelledby="delivery-failure-title"
            className="bg-white rounded-xl shadow-2xl max-w-md w-full overflow-hidden"
          >
            <div className="bg-red-50 p-4 border-b border-red-100 flex items-center gap-3">
              <AlertCircle className="w-6 h-6 text-red-600" />
              <h3
                id="delivery-failure-title"
                className="text-lg font-bold text-red-800"
              >
                Reportar Entrega Fallida
              </h3>
            </div>
            <div className="p-6">
              <p className="text-sm text-gray-600 mb-4">
                Selecciona el motivo exacto. Esto determinará automáticamente si
                aplica el bono. El importe se consulta desde el bono conservado
                después del cierre.
              </p>

              <div className="space-y-4">
                <div>
                  <label
                    htmlFor="delivery-failure-cause"
                    className="block text-sm font-medium text-gray-700 mb-1"
                  >
                    Causa del fallo <span className="text-red-500">*</span>
                  </label>
                  <select
                    id="delivery-failure-cause"
                    className="w-full border border-gray-300 rounded-lg p-3 focus:ring-2 focus:ring-red-500 focus:border-transparent outline-none transition-shadow bg-white"
                    value={selectedFailureCause}
                    onChange={(e) =>
                      setSelectedFailureCause(e.target.value as FailureCause)
                    }
                    autoFocus
                  >
                    <option value="">-- Selecciona una opción --</option>
                    {FAILURE_CAUSES.map((opt) => (
                      <option key={opt.value} value={opt.value}>
                        {opt.label}{" "}
                        {opt.bonificable ? "(✅ Aplica Bono)" : "(❌ Sin Bono)"}
                      </option>
                    ))}
                  </select>
                </div>

                <div>
                  <label
                    htmlFor="delivery-failure-notes"
                    className="block text-sm font-medium text-gray-700 mb-1"
                  >
                    Notas adicionales (Opcional)
                  </label>
                  <textarea
                    id="delivery-failure-notes"
                    className="w-full border border-gray-300 rounded-lg p-3 focus:ring-2 focus:ring-red-500 focus:border-transparent outline-none transition-shadow min-h-[80px]"
                    placeholder="Detalles extra que ayuden a la revisión..."
                    value={failNotes}
                    onChange={(e) => setFailNotes(e.target.value)}
                  />
                </div>
              </div>

              <div className="mt-6 flex justify-end gap-3">
                <button
                  onClick={() => {
                    setShowFailModal(false);
                    setSelectedFailureCause("");
                    setFailNotes("");
                  }}
                  className="px-4 py-2 text-gray-600 hover:bg-gray-100 rounded-lg transition-colors font-medium"
                >
                  Cancelar
                </button>
                <button
                  onClick={() =>
                    executeStatusChange(
                      DeliveryStatus.FALLIDA,
                      selectedFailureCause || undefined,
                      failNotes,
                    )
                  }
                  disabled={!selectedFailureCause}
                  className="px-4 py-2 bg-red-600 text-white rounded-lg hover:bg-red-700 disabled:opacity-50 disabled:cursor-not-allowed transition-colors font-medium flex items-center gap-2"
                >
                  <XCircle className="w-4 h-4" /> Confirmar Reporte
                </button>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <Link
            href="/rider/my-orders"
            className="text-sm text-gray-500 hover:text-primary flex items-center gap-1 mb-2 w-fit"
          >
            ← Volver al listado
          </Link>
          <h1 className="text-2xl font-bold text-gray-900">
            Orden #{order.id}
          </h1>
        </div>
        <div className="flex gap-2 flex-wrap">
          <span
            className={`px-3 py-1 rounded-full text-xs font-bold uppercase tracking-wide border ${order.status === "ASIGNADO" ? "bg-blue-50 text-blue-700 border-blue-200" : "bg-gray-50 text-gray-600 border-gray-200"}`}
          >
            Orden: {order.status}
          </span>
          <span
            className={`px-3 py-1 rounded-full text-xs font-bold uppercase tracking-wide border ${
              delivery.status === DeliveryStatus.COMPLETADA
                ? "bg-green-50 text-green-700 border-green-200"
                : delivery.status === DeliveryStatus.FALLIDA
                  ? "bg-red-50 text-red-700 border-red-200"
                  : isDeliveryCancelled(delivery.status)
                    ? "bg-gray-50 text-gray-700 border-gray-200"
                    : "bg-yellow-50 text-yellow-700 border-yellow-200"
            }`}
          >
            Entrega: {delivery.status.replace("_", " ")}
          </span>
        </div>
      </div>

      {(isDeliveryCancelled(delivery.status) ||
        order.status === "CANCELADO") && (
        <div
          role="status"
          className="rounded-xl border border-gray-200 bg-gray-50 p-4 text-gray-700"
        >
          <p className="font-semibold">
            Orden cancelada. Las acciones de entrega están cerradas.
          </p>
          {order.cancellation_reason && (
            <p className="mt-1">Motivo: {order.cancellation_reason}</p>
          )}
        </div>
      )}

      {/* Panel Principal */}
      <div className="bg-white rounded-xl shadow-sm border border-gray-200 overflow-hidden">
        {/* Acciones Rápidas */}
        {!isDeliveryTerminal(delivery.status) &&
          order.status !== "CANCELADO" && (
            <div className="bg-gray-50 border-b border-gray-200 p-6">
              <h3 className="text-sm font-semibold text-gray-700 mb-4 flex items-center gap-2">
                <Truck className="w-4 h-4" /> Acciones de Entrega
              </h3>
              <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
                {/* Botón: Recolectar */}
                <button
                  onClick={() => handleQuickAction(DeliveryStatus.EN_PICKUP)}
                  disabled={
                    !canTransitionTo(DeliveryStatus.EN_PICKUP) ||
                    !!actionLoading
                  }
                  className={`group relative flex flex-col items-center justify-center p-4 rounded-xl border-2 transition-all duration-200
                  ${canTransitionTo(DeliveryStatus.EN_PICKUP) ? "bg-white border-gray-200 hover:border-orange-500 hover:shadow-md cursor-pointer" : "bg-gray-100 border-gray-100 opacity-50 cursor-not-allowed"}
                `}
                >
                  <div
                    className={`p-3 rounded-full mb-2 transition-colors ${canTransitionTo(DeliveryStatus.EN_PICKUP) ? "bg-orange-50 group-hover:bg-orange-100" : "bg-gray-200"}`}
                  >
                    <Package
                      className={`w-6 h-6 ${canTransitionTo(DeliveryStatus.EN_PICKUP) ? "text-orange-600" : "text-gray-400"}`}
                    />
                  </div>
                  <span className="font-semibold text-sm text-gray-700">
                    Recolectar Pedido
                  </span>
                  {actionLoading === DeliveryStatus.EN_PICKUP && (
                    <div className="absolute inset-0 bg-white/80 flex items-center justify-center rounded-xl">
                      <div className="animate-spin h-6 w-6 border-2 border-orange-500 border-t-transparent rounded-full"></div>
                    </div>
                  )}
                </button>

                {/* Botón: En Ruta */}
                <button
                  onClick={() => handleQuickAction(DeliveryStatus.EN_ROUTE)}
                  disabled={
                    !canTransitionTo(DeliveryStatus.EN_ROUTE) || !!actionLoading
                  }
                  className={`group relative flex flex-col items-center justify-center p-4 rounded-xl border-2 transition-all duration-200
                  ${canTransitionTo(DeliveryStatus.EN_ROUTE) ? "bg-white border-gray-200 hover:border-blue-500 hover:shadow-md cursor-pointer" : "bg-gray-100 border-gray-100 opacity-50 cursor-not-allowed"}
                `}
                >
                  <div
                    className={`p-3 rounded-full mb-2 transition-colors ${canTransitionTo(DeliveryStatus.EN_ROUTE) ? "bg-blue-50 group-hover:bg-blue-100" : "bg-gray-200"}`}
                  >
                    <Truck
                      className={`w-6 h-6 ${canTransitionTo(DeliveryStatus.EN_ROUTE) ? "text-blue-600" : "text-gray-400"}`}
                    />
                  </div>
                  <span className="font-semibold text-sm text-gray-700">
                    En Ruta
                  </span>
                  {actionLoading === DeliveryStatus.EN_ROUTE && (
                    <div className="absolute inset-0 bg-white/80 flex items-center justify-center rounded-xl">
                      <div className="animate-spin h-6 w-6 border-2 border-blue-500 border-t-transparent rounded-full"></div>
                    </div>
                  )}
                </button>

                {/* Botón: Completar */}
                <button
                  onClick={() => handleQuickAction(DeliveryStatus.COMPLETADA)}
                  disabled={
                    !canTransitionTo(DeliveryStatus.COMPLETADA) ||
                    !!actionLoading
                  }
                  className={`group relative flex flex-col items-center justify-center p-4 rounded-xl border-2 transition-all duration-200
                  ${canTransitionTo(DeliveryStatus.COMPLETADA) ? "bg-white border-gray-200 hover:border-green-500 hover:shadow-md cursor-pointer" : "bg-gray-100 border-gray-100 opacity-50 cursor-not-allowed"}
                `}
                >
                  <div
                    className={`p-3 rounded-full mb-2 transition-colors ${canTransitionTo(DeliveryStatus.COMPLETADA) ? "bg-green-50 group-hover:bg-green-100" : "bg-gray-200"}`}
                  >
                    <CheckCircle
                      className={`w-6 h-6 ${canTransitionTo(DeliveryStatus.COMPLETADA) ? "text-green-600" : "text-gray-400"}`}
                    />
                  </div>
                  <span className="font-semibold text-sm text-gray-700">
                    Entregado
                  </span>
                  {actionLoading === DeliveryStatus.COMPLETADA && (
                    <div className="absolute inset-0 bg-white/80 flex items-center justify-center rounded-xl">
                      <div className="animate-spin h-6 w-6 border-2 border-green-500 border-t-transparent rounded-full"></div>
                    </div>
                  )}
                </button>

                {/* Botón: Reportar Fallo */}
                <button
                  onClick={() => handleQuickAction(DeliveryStatus.FALLIDA)}
                  disabled={
                    !canTransitionTo(DeliveryStatus.FALLIDA) || !!actionLoading
                  }
                  className={`group relative flex flex-col items-center justify-center p-4 rounded-xl border-2 transition-all duration-200
                  ${canTransitionTo(DeliveryStatus.FALLIDA) ? "bg-white border-gray-200 hover:border-red-500 hover:shadow-md cursor-pointer" : "bg-gray-100 border-gray-100 opacity-50 cursor-not-allowed"}
                `}
                >
                  <div
                    className={`p-3 rounded-full mb-2 transition-colors ${canTransitionTo(DeliveryStatus.FALLIDA) ? "bg-red-50 group-hover:bg-red-100" : "bg-gray-200"}`}
                  >
                    <AlertCircle
                      className={`w-6 h-6 ${canTransitionTo(DeliveryStatus.FALLIDA) ? "text-red-600" : "text-gray-400"}`}
                    />
                  </div>
                  <span className="font-semibold text-sm text-gray-700">
                    Reportar Fallo
                  </span>
                  {actionLoading === DeliveryStatus.FALLIDA && (
                    <div className="absolute inset-0 bg-white/80 flex items-center justify-center rounded-xl">
                      <div className="animate-spin h-6 w-6 border-2 border-red-500 border-t-transparent rounded-full"></div>
                    </div>
                  )}
                </button>
              </div>
            </div>
          )}

        {/* Contenido Principal */}
        <div className="p-6 grid grid-cols-1 lg:grid-cols-2 gap-8">
          {/* Columna Izquierda: Ubicaciones */}
          <div className="space-y-6">
            <div>
              <h4 className="text-xs font-bold text-gray-400 uppercase tracking-wider mb-3 flex items-center gap-2">
                <MapPin className="w-4 h-4 text-orange-500" /> Punto de
                Recolección
              </h4>
              <div className="bg-gray-50 rounded-xl p-4 border border-gray-100">
                <h5 className="font-bold text-lg text-gray-900">
                  {order.pickup_name || "Punto de recogida"}
                </h5>
                <p className="text-gray-600 mt-1">
                  {order.pickup_address || "Dirección no informada"}
                </p>
                {order.pickup_phone && (
                  <a
                    href={`tel:${order.pickup_phone}`}
                    className="inline-flex items-center gap-2 mt-3 text-sm font-medium text-orange-600 hover:text-orange-700 bg-orange-50 px-3 py-1.5 rounded-lg transition-colors"
                  >
                    <Phone className="w-4 h-4" /> Llamar al origen
                  </a>
                )}
              </div>
            </div>

            <div>
              <h4 className="text-xs font-bold text-gray-400 uppercase tracking-wider mb-3 flex items-center gap-2">
                <MapPin className="w-4 h-4 text-blue-500" /> Punto de Entrega
              </h4>
              <div className="bg-gray-50 rounded-xl p-4 border border-gray-100">
                <h5 className="font-bold text-lg text-gray-900">
                  {order.customer_name}
                </h5>
                <p className="text-gray-600 mt-1">{order.delivery_address}</p>

                {order.delivery_instructions && (
                  <div className="mt-4 pt-4 border-t border-gray-200">
                    <div className="flex items-start gap-2">
                      <MessageSquare className="w-4 h-4 text-gray-400 mt-0.5 shrink-0" />
                      <p className="text-sm text-gray-700 italic bg-white p-2 rounded border border-gray-100">
                        &quot;{order.delivery_instructions}&quot;
                      </p>
                    </div>
                  </div>
                )}

                {order.customer_phone && (
                  <a
                    href={`tel:${order.customer_phone}`}
                    className="inline-flex items-center gap-2 mt-3 text-sm font-medium text-blue-600 hover:text-blue-700 bg-blue-50 px-3 py-1.5 rounded-lg transition-colors"
                  >
                    <Phone className="w-4 h-4" /> Llamar al Cliente
                  </a>
                )}
              </div>
            </div>
          </div>

          {/* Columna Derecha: Finanzas y Timeline */}
          <div className="space-y-6">
            {(isDeliveryCancelled(delivery.status) ||
              order.status === "CANCELADO") && (
              <p className="rounded-xl border border-amber-200 bg-amber-50 p-3 text-sm text-amber-950">
                Cancelada: sin bono de entrega nuevo. El historial conservado no
                se recalcula.
              </p>
            )}
            {bonusLoading && (
              <p className="text-sm text-slate-600">
                Consultando bono conservado…
              </p>
            )}
            {bonusError && (
              <div
                role="alert"
                className="rounded-xl border border-amber-200 bg-amber-50 p-3 text-sm text-amber-950"
              >
                <p>{bonusError}</p>
                <button
                  onClick={() => void loadOrderData()}
                  className="mt-2 rounded-lg border border-amber-300 bg-white px-3 py-2 font-medium"
                >
                  Reintentar bono
                </button>
              </div>
            )}
            <BonusBreakdownCard snapshot={bonus} hideIfEmpty={false} />
            {bonusContext && (
              <p className="break-all text-xs text-slate-500">
                Lectura: {settingsTime(bonusContext.at)} · America/Caracas.
                Huella: {bonusContext.hash}
              </p>
            )}
            {delivery.status === DeliveryStatus.FALLIDA && (
              <p className="rounded-lg border border-red-100 bg-red-50 p-3 text-sm text-red-900">
                Motivo del fallo:{" "}
                {FAILURE_CAUSES.find(
                  (f) => f.value === (delivery as any).failure_cause,
                )?.label ||
                  (delivery as any).issue_type ||
                  (order as any).failure_reason ||
                  "Sin informar"}
              </p>
            )}

            {/* Timeline de Estados */}
            <div>
              <h4 className="text-xs font-bold text-gray-400 uppercase tracking-wider mb-4 flex items-center gap-2">
                <Clock className="w-4 h-4" /> Bitácora de Eventos
              </h4>

              <div className="relative border-l-2 border-gray-200 ml-3 space-y-6 pb-2">
                {/* Evento: Iniciada */}
                <div className="relative pl-6">
                  <div
                    className={`absolute -left-[9px] top-1 w-4 h-4 rounded-full border-2 ${delivery.started_at ? "bg-green-500 border-green-500" : "bg-white border-gray-300"}`}
                  ></div>
                  <p className="text-sm font-medium text-gray-900">
                    Entrega Iniciada
                  </p>
                  <p className="text-xs text-gray-500">
                    {safeDate(delivery.started_at)}
                  </p>
                </div>

                {/* Evento: Llegada a Pickup */}
                <div className="relative pl-6">
                  <div
                    className={`absolute -left-[9px] top-1 w-4 h-4 rounded-full border-2 ${delivery.arrived_pickup_at ? "bg-orange-500 border-orange-500" : "bg-white border-gray-300"}`}
                  ></div>
                  <p
                    className={`text-sm font-medium ${delivery.arrived_pickup_at ? "text-gray-900" : "text-gray-400"}`}
                  >
                    Llegada al Restaurante
                  </p>
                  <p className="text-xs text-gray-500">
                    {safeDate(delivery.arrived_pickup_at)}
                  </p>
                </div>

                {/* Evento: Salida de Pickup (Recolectado) */}
                <div className="relative pl-6">
                  <div
                    className={`absolute -left-[9px] top-1 w-4 h-4 rounded-full border-2 ${delivery.left_pickup_at ? "bg-green-500 border-green-500" : "bg-white border-gray-300"}`}
                  ></div>
                  <p
                    className={`text-sm font-medium ${delivery.left_pickup_at ? "text-gray-900" : "text-gray-400"}`}
                  >
                    Pedido Recolectado
                  </p>
                  <p className="text-xs text-gray-500">
                    {safeDate(delivery.left_pickup_at)}
                  </p>
                </div>

                {/* Evento: En Ruta */}
                {delivery.status === DeliveryStatus.EN_ROUTE ||
                delivery.status === DeliveryStatus.EN_DESTINO ||
                delivery.status === DeliveryStatus.COMPLETADA ||
                delivery.status === DeliveryStatus.FALLIDA ? (
                  <div className="relative pl-6">
                    <div className="absolute -left-[9px] top-1 w-4 h-4 rounded-full bg-blue-500 border-2 border-blue-500"></div>
                    <p className="text-sm font-medium text-gray-900">
                      En Ruta a Destino
                    </p>
                    <p className="text-xs text-gray-500">
                      {safeDate(delivery.left_pickup_at)}
                    </p>
                  </div>
                ) : (
                  <div className="relative pl-6 opacity-50">
                    <div className="absolute -left-[9px] top-1 w-4 h-4 rounded-full bg-white border-2 border-gray-300"></div>
                    <p className="text-sm text-gray-500">
                      Pendiente de salida...
                    </p>
                  </div>
                )}

                {/* Evento: Completado */}
                {delivery.status === DeliveryStatus.COMPLETADA && (
                  <div className="relative pl-6">
                    <div className="absolute -left-[9px] top-1 w-4 h-4 rounded-full bg-green-600 border-2 border-green-600 shadow-lg shadow-green-200"></div>
                    <p className="text-sm font-bold text-green-700">
                      ¡Entrega Completada!
                    </p>
                    <p className="text-xs text-gray-500">
                      {safeDate(delivery.completed_at)}
                    </p>
                  </div>
                )}

                {/* Evento: Fallido */}
                {delivery.status === DeliveryStatus.FALLIDA && (
                  <div className="relative pl-6">
                    <div className="absolute -left-[9px] top-1 w-4 h-4 rounded-full bg-red-500 border-2 border-red-500 shadow-lg shadow-red-200"></div>
                    <p className="text-sm font-bold text-red-700">
                      Entrega Fallida
                    </p>
                    <p className="text-xs text-red-600 italic mt-1">
                      {(delivery as any).failure_cause
                        ? FAILURE_CAUSES.find(
                            (f) => f.value === (delivery as any).failure_cause,
                          )?.label
                        : (delivery as any).issue_type ||
                          (order as any).failure_reason ||
                          "Sin especificar"}
                    </p>
                    <p className="text-xs text-gray-500">
                      {safeDate(undefined)}
                    </p>
                  </div>
                )}
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}

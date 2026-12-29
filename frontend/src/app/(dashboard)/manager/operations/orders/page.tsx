"use client";
import { showAlert, toast } from "@/lib/feedback";
import { confirmAction } from "@/lib/feedback";

import { canAssignOrder, orderView } from "@/lib/order-view";
import React, {
  useState,
  useEffect,
  useRef,
  useSyncExternalStore,
} from "react";
import {
  getCredentialGeneration,
  onCredentialsChanged,
  getStoredTokens,
} from "@/lib/auth-session";
import { capturePrivateTask } from "@/lib/private-task";
import { useAuthStore } from "@/stores/authStore";
import { useRouter } from "next/navigation";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import {
  Plus,
  Search,
  Download,
  Package,
  Clock,
  Trash2,
  Eye,
  AlertCircle,
  Truck,
  Zap,
  CheckCircle,
  MapPin,
  RefreshCw,
} from "lucide-react";
import type { OperationalHttpOrder } from "@/lib/operational-catalog";
import { orderService, OrderStatus } from "@/services/order.service";
import { riderService } from "@/services/rider.service";
import { vehicleService, Vehicle } from "@/services/vehicle.service";
import { OrderPriceAmount } from "@/components/orders/OperationalOrderPrice";
import { catalogDate, catalogHttpStatus } from "@/lib/manager-order-catalog";
import { useManagerOrderPage } from "@/hooks/useManagerOrderPage";
import { useOrderCancellationGuard } from "@/hooks/useOrderCancellationGuard";
import { OrderCancellationWorkflow } from "@/components/orders/OrderCancellationWorkflow";
import { ManagerPageBoundary } from "@/components/layout/ManagerPageBoundary";
import { DeliveryReadDialog } from "@/components/operations/DeliveryReadDialog";
import { OrderFailureDialog } from "@/components/orders/OrderFailureDialog";
import { OrderSkeleton } from "@/components/loaders/OrderSkeleton";
import { Alert, AlertDescription } from "@/components/ui/alert";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Label } from "@/components/ui/label";
import { Rider } from "@/types/user";

export default function OrdersPage() {
  const generation = useSyncExternalStore(
    onCredentialsChanged,
    getCredentialGeneration,
    () => 0,
  );
  const { user } = useAuthStore();
  return (
    <ManagerPageBoundary scope="manager-order-catalog" roles={["SUPERADMIN", "GERENTE", "OPERADOR"]}>
      <SessionOrdersPage key={JSON.stringify([generation, user?.id, user?.role])}/>
    </ManagerPageBoundary>
  );
}

const reference = (value: unknown): string =>
  typeof value === "string" && value.trim()
    ? value
    : value == null
      ? "No registrado"
      : "Referencia no válida";

function loadFailure(error: unknown): string {
  const e = error as {
    message?: unknown;
    status?: unknown;
    response?: { status?: unknown; data?: { detail?: unknown } };
  } | null;
  const status = e?.response?.status ?? e?.status;
  const detail = e?.response?.data?.detail;
  const reason =
    typeof detail === "string"
      ? detail
      : typeof e?.message === "string"
        ? e.message
        : "Vuelve a intentarlo.";
  return `${typeof status === "number" ? `HTTP ${status}: ` : ""}${reason}`;
}

function SessionOrdersPage() {
  const { user } = useAuthStore();
  const [pageGeneration] = useState(() => getCredentialGeneration());
  const cancellationGuard = useOrderCancellationGuard(user?.id);
  const [cancellationEpoch, setCancellationEpoch] = useState(0);
  const canCancel = ["SUPERADMIN", "GERENTE"].includes(user?.role ?? "");
  const requestSequence = useRef(0),
    pageAlive = useRef(true);
  useEffect(() => {
    pageAlive.current = true;
    return () => {
      pageAlive.current = false;
      requestSequence.current++;
    };
  }, []);
  function capturePageTask() {
    const task = capturePrivateTask();
    const isCurrent = () => pageAlive.current && task.isCurrent();
    return {
      ...task,
      isCurrent,
      assertCurrent: () => {
        task.assertCurrent();
        if (!pageAlive.current) throw Error("La pantalla ya cambió.");
      },
    };
  }
  const router = useRouter();
  const [riders, setRiders] = useState<Rider[]>([]);
  const [companyVehicles, setCompanyVehicles] = useState<Vehicle[]>([]);
  const [filterStatus, setFilterStatus] = useState<string>("ALL");
  const [filterRider, setFilterRider] = useState<string>("ALL");
  const [searchTerm, setSearchTerm] = useState("");
  const [pageSize, setPageSize] = useState(20);
  const [ridersError, setRidersError] = useState<string | null>(null);
  const [vehiclesError, setVehiclesError] = useState<string | null>(null);
  const [ridersLoading, setRidersLoading] = useState(true);

  // Estados para Cancelación
  const [orderToCancel, setOrderToCancel] = useState<{
    id: string;
    externalId: string;
  } | null>(null);
  const [cancelling, setCancelling] = useState(false);

  // Estados para Asignación
  const [orderToAssign, setOrderToAssign] =
    useState<OperationalHttpOrder | null>(null);
  const [selectedRiderId, setSelectedRiderId] = useState<string>("");
  const [orderToReview, setOrderToReview] =
    useState<OperationalHttpOrder | null>(null);
  const [assigningAuto, setAssigningAuto] = useState(false);
  const [assigningManual, setAssigningManual] = useState(false);
  const [orderToFail, setOrderToFail] = useState<OperationalHttpOrder | null>(
    null,
  );
  const [orderToDeliver, setOrderToDeliver] =
    useState<OperationalHttpOrder | null>(null);
  const [deliveryOtp, setDeliveryOtp] = useState("");
  const [delivering, setDelivering] = useState(false);
  const [sendingOtp, setSendingOtp] = useState(false);
  const [otpEmailNotice, setOtpEmailNotice] = useState<string | null>(null);
  const deliveryPending = useRef(false);
  const quickStatusPending = useRef(false);
  const [deliveryError, setDeliveryError] = useState<string | null>(null);
  const [changingStatus, setChangingStatus] = useState(false);
  const mutationBusy =
    assigningManual ||
    assigningAuto ||
    cancelling ||
    delivering ||
    sendingOtp ||
    changingStatus;
  function retireProposals() {
    setCancellationEpoch(value => value + 1);
    setOrderToAssign(null);
    setSelectedRiderId("");
    setOrderToCancel(null);
    setOrderToReview(null);
    setOrderToFail(null);
    setOrderToDeliver(null);
    setDeliveryOtp("");
    setDeliveryError(null);
    setOtpEmailNotice(null);
  }
  function reconcileProposals(rows: OperationalHttpOrder[]) {
    setOrderToAssign((p) =>
      p
        ? (rows.find((r) => r.id === p.id && !r.assignment_review) ?? null)
        : null,
    );
    setOrderToCancel((p) =>
      p && rows.some((r) => r.id === p.id && !r.assignment_review) ? p : null,
    );
    setOrderToReview((p) =>
      p
        ? (rows.find((r) => r.id === p.id && !!r.assignment_review) ?? null)
        : null,
    );
  }
  const read = useManagerOrderPage(
    {
      status: filterStatus,
      rider: ["ALL", "UNASSIGNED"].includes(filterRider) ? "" : filterRider,
      assignment: filterRider === "UNASSIGNED" ? "unassigned" : "ALL",
      search: searchTerm,
      limit: pageSize,
    },
    { retire: retireProposals, read: reconcileProposals, locked: mutationBusy },
  );
  const { orders, loading, error } = read;
  const snapshot = read.snapshot,
    total = snapshot?.total ?? 0,
    offset = snapshot?.offset ?? 0,
    size = snapshot?.limit ?? 20;
  const from = orders.length ? offset + 1 : 0,
    to = orders.length ? offset + orders.length : 0;
  const lastOffset = total ? Math.floor((total - 1) / size) * size : 0;

  useEffect(() => {
    fetchInitialData();
  }, []);

  const fetchInitialData = async () => {
    const ordersRequest = read.load();
    if (!getStoredTokens().accessToken) {
      setRidersLoading(false);
      await ordersRequest;
      return;
    }
    const request = ++requestSequence.current,
      task = capturePageTask();
    const current = () =>
      request === requestSequence.current && task.isCurrent();
    setRidersLoading(true);
    setRidersError(null);
    setVehiclesError(null);
    const ridersRequest = riderService
      .listRiders({ status_filter: "ACTIVO" })
      .then((ridersData) => {
        if (current()) setRiders(ridersData);
      })
      .catch((err: unknown) => {
        if (!current()) return;
        setRiders([]);
        setSelectedRiderId("");
        setRidersError(
          `No se pudieron cargar los repartidores.${catalogHttpStatus(err)} No se confirmó el catálogo activo; reintenta su consulta.`,
        );
      })
      .finally(() => {
        if (current()) setRidersLoading(false);
      });
    const vehiclesRequest = vehicleService
      .getAvailableCompanyVehicles()
      .then((vehiclesData) => {
        if (current()) setCompanyVehicles(vehiclesData);
      })
      .catch((err: unknown) => {
        if (!current()) return;
        setCompanyVehicles([]);
        setVehiclesError(
          `No se pudieron cargar los vehículos de empresa.${catalogHttpStatus(err)} No se confirmó su disponibilidad; reintenta la consulta.`,
        );
      });
    await Promise.allSettled([ordersRequest, ridersRequest, vehiclesRequest]);
  };

  const handleRefresh = async () => {
    await fetchInitialData();
  };

  function cancellationBlocks(orderId: string) {
    return read.blocked || cancellationGuard.isBlocked(orderId);
  }
  function captureMutationTask(orderId: string) {
    if (!pageAlive.current || pageGeneration !== getCredentialGeneration()) return null;
    try {
      const task = capturePageTask();
      if (task.generation !== pageGeneration || !task.isCurrent()) return null;
      cancellationGuard.assertAllowed(orderId);
      task.assertCurrent();
      return task;
    } catch {
      if (pageAlive.current && pageGeneration === getCredentialGeneration()) {
        cancellationGuard.refresh();
        showAlert("Revisa los recordatorios de cancelación y la cuenta antes de enviar nuevos comandos.");
      }
      return null;
    }
  }
  function retireDeniedData(failure: unknown) {
    requestSequence.current++;
    setRiders([]); setCompanyVehicles([]); setRidersLoading(false);
    setRidersError("El acceso requiere una consulta autorizada antes de usar el catálogo.");
    setVehiclesError("El acceso requiere una consulta autorizada antes de usar el catálogo.");
    read.invalidateDenied(failure);
  }
  const handleDeleteClick = (id: string, externalId: string) => {
    if (!canCancel || cancellationBlocks(id) || orders.find(order => order.id === id)?.assignment_review) return;
    if (!captureMutationTask(id)) return;
    setOrderToCancel({ id, externalId });
  };

  // --- Lógica de Asignación ---
  const canOfferAssignment = (order: OperationalHttpOrder) =>
    !cancellationBlocks(order.id) &&
    !order.assignment_review &&
    (canAssignOrder(orderView(order)) ||
      (order.status === "ASIGNADO" &&
        !!order.assigned_rider_id &&
        order.delivery?.status === "INICIADA"));

  const handleAssignClick = (order: OperationalHttpOrder) => {
    if (!canOfferAssignment(order)) return;
    setOrderToAssign(order);
    setSelectedRiderId(order.assigned_rider_id || "");
  };

  const performAutoAssign = async () => {
    if (
      !orderToAssign ||
      read.blocked ||
      orderToAssign.assignment_review ||
      !canAssignOrder(orderView(orderToAssign))
    )
      return;
    const task = captureMutationTask(orderToAssign.id);
    if (!task) return;
    setAssigningAuto(true);
    try {
      const result = await orderService.assignRiderAuto(orderToAssign.id);
      task.assertCurrent();
      toast.success(
        `${result.message}\nAsignado a: ${result.assigned_rider.name}`,
      );

      await fetchInitialData();
      task.assertCurrent();
      setOrderToAssign(null);
      setSelectedRiderId("");
    } catch (err: any) {
      if (!task.isCurrent()) return;
      showAlert(
        "Error en asignación automática: " +
          (err.response?.data?.detail || err.message),
      );
    } finally {
      if (task.isCurrent()) setAssigningAuto(false);
    }
  };

  const performManualAssign = async () => {
    if (
      !orderToAssign ||
      !selectedRiderId ||
      ridersLoading ||
      ridersError ||
      !canOfferAssignment(orderToAssign)
    )
      return;
    const task = captureMutationTask(orderToAssign.id);
    if (!task) return;
    setAssigningManual(true);
    try {
      await orderService.assignRider(orderToAssign.id, selectedRiderId);
      task.assertCurrent();
      toast.success("Orden asignada correctamente");

      await fetchInitialData();
      task.assertCurrent();
      setOrderToAssign(null);
      setSelectedRiderId("");
    } catch (err: any) {
      if (!task.isCurrent()) return;
      showAlert(
        "Error al asignar: " + (err.response?.data?.detail || err.message),
      );
    } finally {
      if (task.isCurrent()) setAssigningManual(false);
    }
  };

  // --- Lógica de Cambio de Estado Rápido ---
  const handleQuickStatusChange = async (
    orderId: string,
    nextStatus: OrderStatus,
  ) => {
    if (
      cancellationBlocks(orderId) ||
      orders.find((order) => order.id === orderId)?.assignment_review
    )
      return;
    if (!captureMutationTask(orderId)) return;
    if (nextStatus === "FALLIDO") {
      const order = orders.find((item) => item.id === orderId);
      if (!order || order.status !== "EN_RUTA") return;
      if (!order.delivery?.id) {
        showAlert(
          "La orden no tiene una entrega asociada. Revisa la asignación antes de registrar el fallo.",
        );
        return;
      }
      setOrderToFail(order);
      return;
    }
    if (nextStatus === "ENTREGADO") {
      const order = orders.find((item) => item.id === orderId);
      if (!order || order.status !== "EN_RUTA") return;
      setDeliveryOtp("");
      setDeliveryError(null);
      setOtpEmailNotice(null);
      setOrderToDeliver(order);
      return;
    }
    if (quickStatusPending.current) return;
    quickStatusPending.current = true;
    let task: ReturnType<typeof capturePrivateTask> | undefined;
    try {
      const captured = captureMutationTask(orderId);
      if (!captured) return;
      task = captured;
      if (
        !(await confirmAction(
          `¿Cambiar estado a ${nextStatus.replaceAll("_", " ")}?`,
        )) ||
        !task.isCurrent() ||
        !captureMutationTask(orderId)
      )
        return;
      setChangingStatus(true);
      await orderService.updateStatus(orderId, nextStatus);
      task.assertCurrent();
      await fetchInitialData();
      task.assertCurrent();
    } catch (err: any) {
      if (!task?.isCurrent()) return;
      showAlert(
        "Error al actualizar estado: " +
          (err.response?.data?.detail || err.message),
      );
    } finally {
      quickStatusPending.current = false;
      if (task?.isCurrent()) setChangingStatus(false);
    }
  };

  const sendOtpEmail = async () => {
    if (!orderToDeliver || deliveryPending.current || cancellationBlocks(orderToDeliver.id)) return;
    const captured = captureMutationTask(orderToDeliver.id);
    if (!captured) return;
    deliveryPending.current = true;
    setSendingOtp(true);
    setDeliveryError(null);
    setOtpEmailNotice(null);
    let task: ReturnType<typeof capturePrivateTask> | undefined;
    try {
      task = captured;
      const message = await orderService.sendDeliveryOtpEmail(
        orderToDeliver.id,
      );
      task.assertCurrent();
      setOtpEmailNotice(message);
      toast.info(message);
    } catch (err: unknown) {
      if (task?.isCurrent())
        setDeliveryError(loadFailure(err).replace(/^HTTP \d+: /, ""));
    } finally {
      deliveryPending.current = false;
      if (task?.isCurrent()) setSendingOtp(false);
    }
  };

  const confirmDelivery = async (checkOnly = false) => {
    if (!orderToDeliver || deliveryPending.current || cancellationBlocks(orderToDeliver.id)) return;
    const task = captureMutationTask(orderToDeliver.id);
    if (!task) return;
    deliveryPending.current = true;
    setDelivering(true);
    setDeliveryError(null);
    try {
      const confirmed = checkOnly
        ? await orderService.getById(orderToDeliver.id)
        : await orderService.updateStatus(
            orderToDeliver.id,
            "ENTREGADO",
            deliveryOtp,
          );
      task.assertCurrent();
      if (confirmed.status !== "ENTREGADO") {
        setDeliveryError(
          `Estado confirmado: ${confirmed.status.replaceAll("_", " ").toLowerCase()}. La orden todavía no consta como entregada.`,
        );
        return;
      }
      setDeliveryOtp("");
      setOrderToDeliver(null);
      toast.success("Entrega registrada correctamente.");
      await fetchInitialData();
    } catch (err: unknown) {
      if (task.isCurrent())
        setDeliveryError(loadFailure(err).replace(/^HTTP \d+: /, ""));
    } finally {
      deliveryPending.current = false;
      if (task.isCurrent()) setDelivering(false);
    }
  };

  function getRiderName(order: OperationalHttpOrder): string {
    if (order.assignment_review) return "Asignación por revisar";
    // Intentar primero con order.rider
    const rider = (order.assigned_rider ?? order.rider) as any;
    if (rider?.full_name) return rider.full_name;
    const fullName =
      `${rider?.first_name || ""} ${rider?.last_name || ""}`.trim();
    if (fullName) return fullName;

    // Si no hay datos en order.rider pero hay assigned_rider_id, buscar en el array riders
    if (order.assigned_rider_id && riders.length > 0) {
      const foundRider = riders.find((r) => r.id === order.assigned_rider_id);
      if (foundRider) {
        return (
          `${foundRider.first_name} ${foundRider.last_name}`.trim() ||
          "Repartidor asignado"
        );
      }
    }

    // Fallback final
    return order.assigned_rider_id ? "Repartidor asignado" : "Sin asignar";
  }

  function getRiderVehicle(order: OperationalHttpOrder): string {
    if (order.assignment_review) return "Vehículo sin confirmar";
    // Intentar primero con order.rider (vehículo propio)
    const rider = (order.assigned_rider ?? order.rider) as any;

    // Verificar si tiene vehículo propio
    const directVehicle = [rider?.vehicle_type, rider?.vehicle_plate]
      .filter(Boolean)
      .join(" ");
    if (directVehicle && rider?.vehicle_ownership_type !== "EMPRESA") {
      return `🏠 ${directVehicle}`;
    }

    // Si el rider tiene vehicle_ownership_type === 'EMPRESA' o no tiene vehículo propio,
    // buscar el vehículo de empresa asignado mediante assigned_vehicle_id
    const assignedVehicleId =
      rider?.assigned_vehicle_id || rider?.assignedVehicleId;
    if (assignedVehicleId && companyVehicles.length > 0) {
      const assignedVehicle = companyVehicles.find(
        (v) => v.id === assignedVehicleId,
      );
      if (assignedVehicle) {
        return `🏢 ${assignedVehicle.type} ${assignedVehicle.plate}`;
      }
    }

    // Fallback: buscar en lista de riders del estado
    if (order.assigned_rider_id && riders.length > 0) {
      const foundRider = riders.find((r) => r.id === order.assigned_rider_id);
      if (foundRider) {
        // Verificar si tiene vehículo propio
        const foundDirect = [foundRider.vehicle_type, foundRider.vehicle_plate]
          .filter(Boolean)
          .join(" ");
        if (foundDirect && foundRider.vehicle_ownership_type !== "EMPRESA") {
          return `🏠 ${foundDirect}`;
        }

        // Verificar si tiene vehículo de empresa asignado
        const foundAssignedId =
          foundRider.assigned_vehicle_id ||
          (foundRider as any).assignedVehicleId;
        if (foundAssignedId && companyVehicles.length > 0) {
          const assignedV = companyVehicles.find(
            (v) => v.id === foundAssignedId,
          );
          if (assignedV) {
            return `🏢 ${assignedV.type} ${assignedV.plate}`;
          }
        }
      }
    }

    return order.assigned_rider_id
      ? "Vehículo no especificado"
      : "Sin vehículo";
  }

  function getRiderBadgeClass(order: OperationalHttpOrder): string {
    if (order.assignment_review)
      return "bg-amber-50 text-amber-900 border-amber-200";
    if (!order.assigned_rider_id)
      return "bg-gray-100 text-gray-600 border-gray-200";

    // Intentar obtener is_online de order.rider
    const rider = (order.assigned_rider ?? order.rider) as any;
    if (rider?.is_online)
      return "bg-emerald-50 text-emerald-700 border-emerald-200";

    // Si no está en order.rider, buscar en el array riders
    if (riders.length > 0) {
      const foundRider = riders.find((r) => r.id === order.assigned_rider_id);
      if (foundRider?.is_online)
        return "bg-emerald-50 text-emerald-700 border-emerald-200";
    }

    return "bg-blue-50 text-blue-700 border-blue-200";
  }

  const getStatusColor = (status: OrderStatus) => {
    switch (status) {
      case "ENTREGADO":
        return "bg-green-100 text-green-800 border-green-200";
      case "PENDIENTE":
        return "bg-yellow-100 text-yellow-800 border-yellow-200";
      case "ASIGNADO":
        return "bg-blue-100 text-blue-800 border-blue-200";
      case "EN_RUTA":
        return "bg-purple-100 text-purple-800 border-purple-200";
      case "CANCELADO":
        return "bg-red-100 text-red-800 border-red-200 line-through opacity-75";
      case "FALLIDO":
        return "bg-orange-100 text-orange-800 border-orange-200";
      default:
        return "bg-gray-100 text-gray-800 border-gray-200";
    }
  };

  const getNextActions = (status: OrderStatus): OrderStatus[] => {
    switch (status) {
      case "PENDIENTE":
        return ["ASIGNADO"];
      case "ASIGNADO":
        return ["RECOLECTADO"];
      case "RECOLECTADO":
        return ["EN_RUTA"];
      case "EN_RUTA":
        return ["ENTREGADO", "FALLIDO"];
      default:
        return [];
    }
  };

  return (
    <div className="p-3 sm:p-6 bg-gray-50 min-h-screen">
      <div className="max-w-7xl mx-auto">
        <OrderCancellationWorkflow
          key={cancellationEpoch}
          owner={user?.id}
          canCancel={canCancel}
          proposal={orderToCancel}
          guard={cancellationGuard}
          onClose={() => setOrderToCancel(null)}
          onBusy={setCancelling}
          onRefresh={fetchInitialData}
          onDenied={retireDeniedData}
        />
        {/* Header */}
        <div className="flex min-w-0 flex-col xl:flex-row justify-between items-start xl:items-center gap-5 mb-6 rounded-2xl border border-blue-100 bg-gradient-to-br from-blue-50 via-white to-violet-50 p-4 sm:p-6 shadow-sm">
          <div className="min-w-0">
            <div className="mb-2 flex items-center gap-2 text-xs font-bold uppercase tracking-wider text-blue-700">
              <Package className="h-4 w-4 shrink-0" aria-hidden="true" />
              Operaciones · Pedidos
            </div>
            <h1 className="text-2xl font-bold text-gray-900">
              Gestión de Órdenes
            </h1>
            <p className="text-gray-500 mt-1">
              Administra, asigna y rastrea pedidos. Fechas de Caracas y precios
              registrados; cobros y ganancias se consultan por separado.
            </p>
          </div>
          <div
            role="group"
            aria-label="Acciones de órdenes"
            className="grid w-full min-w-0 grid-cols-1 min-[360px]:grid-cols-2 gap-2 sm:flex sm:flex-wrap xl:w-auto"
          >
            <Button
              variant="outline"
              onClick={handleRefresh}
              disabled={loading || read.exporting || read.dirty || mutationBusy}
              className="min-h-11 h-auto min-w-0 gap-2 whitespace-normal px-2 py-2"
            >
              <RefreshCw
                className={`w-4 h-4 shrink-0 ${loading ? "animate-spin" : ""}`}
              />
              <span className="min-w-0 break-words">Actualizar</span>
            </Button>

            <Button
              variant="outline"
              onClick={() => void read.exportRows("complete")}
              disabled={read.blocked || total === 0}
              className="min-h-11 h-auto min-w-0 gap-2 whitespace-normal px-2 py-2"
            >
              <Download className="w-4 h-4 shrink-0" />
              <span className="min-w-0 break-words">Exportar consulta</span>
            </Button>
            <Button
              variant="outline"
              className="min-h-11 h-auto min-w-0 gap-2 whitespace-normal px-2 py-2"
              disabled={read.blocked || orders.length === 0}
              onClick={() => void read.exportRows("page")}
            >
              <Download className="w-4 h-4 shrink-0" />
              <span className="min-w-0 break-words">Exportar página</span>
            </Button>
            <Button
              onClick={() => router.push("/manager/operations/orders/new")}
              className="min-h-11 h-auto min-w-0 gap-2 whitespace-normal px-2 py-2 bg-blue-600 hover:bg-blue-700 text-white shadow-md shadow-blue-200"
            >
              <Plus className="w-4 h-4 shrink-0" />
              <span className="min-w-0 break-words">Nueva Orden</span>
            </Button>
          </div>
        </div>

        {error && (
          <Alert
            variant="destructive"
            className="mb-6 bg-red-50 border-red-200"
          >
            <AlertCircle className="h-4 w-4" />
            <AlertDescription>
              Consulta de órdenes pendiente de revisión.{" "}
              {orders.length > 0
                ? "Se conserva la lectura anterior; exportación y cambios bloqueados."
                : "El catálogo no está disponible."}
            </AlertDescription>
            <Button
              variant="ghost"
              size="sm"
              onClick={fetchInitialData}
              className="ml-auto"
            >
              Reintentar
            </Button>
          </Alert>
        )}
        {(ridersError || vehiclesError) && (
          <Alert className="mb-6 border-amber-200 bg-amber-50 text-amber-900">
            <AlertCircle className="h-4 w-4" />
            <AlertDescription className="space-y-1">
              {ridersError && (
                <p>{ridersError} La asignación manual queda pendiente.</p>
              )}
              {vehiclesError && <p>{vehiclesError}</p>}
              <p>La consulta de órdenes continúa disponible.</p>
              <Button variant="outline" size="sm" onClick={fetchInitialData}>
                Reintentar catálogos
              </Button>
            </AlertDescription>
          </Alert>
        )}

        {orders.some((order) => order.assignment_review) && (
          <Alert className="mb-6 border-amber-200 bg-amber-50 text-amber-900">
            <AlertCircle className="h-4 w-4" />
            <AlertDescription>
              {orders.filter((order) => order.assignment_review).length}{" "}
              {orders.filter((order) => order.assignment_review).length === 1
                ? "orden requiere"
                : "órdenes requieren"}{" "}
              revisión de asignación. Sus datos siguen visibles; sus acciones
              quedan bloqueadas.
            </AlertDescription>
          </Alert>
        )}
        {/* Filtros */}
        <Card className="mb-6 shadow-sm">
          <CardContent className="p-4">
            <form
              className="flex min-w-0 flex-col xl:flex-row gap-4 items-center justify-between"
              onSubmit={(e) => {
                e.preventDefault();
                void read.apply();
              }}
            >
              <div className="relative w-full min-w-0 xl:flex-1">
                <Search className="absolute left-3 top-1/2 transform -translate-y-1/2 text-gray-400 w-5 h-5" />
                <input
                  type="text"
                  maxLength={200}
                  disabled={read.exporting || mutationBusy}
                  placeholder="Buscar por ID, cliente, dirección o rider..."
                  value={searchTerm}
                  onChange={(e) => setSearchTerm(e.target.value)}
                  aria-label="Buscar órdenes"
                  className="h-11 w-full min-w-0 pl-10 pr-4 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:border-blue-500 outline-none"
                />
              </div>
              <div
                role="group"
                aria-label="Filtros de órdenes"
                className="grid w-full min-w-0 grid-cols-1 gap-2 lg:grid-cols-2 xl:w-auto"
              >
                <select
                  value={filterStatus}
                  onChange={(e) => setFilterStatus(e.target.value)}
                  aria-label="Estado de la orden"
                  disabled={read.exporting || mutationBusy}
                  className="h-11 w-full min-w-0 px-3 py-2 border border-gray-300 rounded-lg bg-white focus:ring-2 focus:ring-blue-500 outline-none"
                >
                  <option value="ALL">Todos los estados</option>
                  <option value="PENDIENTE">Pendientes</option>
                  <option value="ASIGNADO">Asignados</option>
                  <option value="EN_RECOLECCION">En recolección</option>
                  <option value="RECOLECTADO">Recolectados</option>
                  <option value="EN_RUTA">En Ruta</option>
                  <option value="ENTREGADO">Entregados</option>
                  <option value="FALLIDO">Fallidos</option>
                  <option value="CANCELADO">Cancelados</option>
                </select>
                <select
                  value={filterRider}
                  onChange={(e) => setFilterRider(e.target.value)}
                  aria-label="Repartidor asignado"
                  disabled={read.exporting || mutationBusy}
                  className="h-11 w-full min-w-0 px-3 py-2 border border-gray-300 rounded-lg bg-white focus:ring-2 focus:ring-blue-500 outline-none"
                >
                  <option value="ALL">Todos los riders</option>
                  <option value="UNASSIGNED">Sin asignar</option>
                  {!["ALL", "UNASSIGNED"].includes(filterRider) &&
                    !riders.some((r) => r.id === filterRider) && (
                      <option value={filterRider}>
                        Repartidor consultado · {filterRider}
                      </option>
                    )}
                  {riders.map((rider) => (
                    <option key={rider.id} value={rider.id}>
                      {rider.first_name} {rider.last_name}
                    </option>
                  ))}
                </select>
              </div>
              <div className="flex w-full flex-wrap gap-2 xl:w-auto">
                <Button
                  type="submit"
                  disabled={loading || read.exporting || mutationBusy}
                  className="h-11 bg-blue-600 hover:bg-blue-700"
                >
                  Consultar filtros
                </Button>
                <Button
                  type="button"
                  variant="outline"
                  className="h-11"
                  disabled={loading || read.exporting || mutationBusy}
                  onClick={() => {
                    setSearchTerm("");
                    setFilterStatus("ALL");
                    setFilterRider("ALL");
                    void read.load({ limit: pageSize });
                  }}
                >
                  Limpiar filtros
                </Button>
              </div>
            </form>
          </CardContent>
        </Card>
        {read.dirty && (
          <Alert className="mb-6 border-amber-200 bg-amber-50">
            <AlertDescription>
              Filtros pendientes de consultar. Los resultados corresponden a la
              última consulta confirmada; consulta los filtros antes de exportar
              o realizar cambios.
            </AlertDescription>
          </Alert>
        )}

        {!loading && !error && (
          <section
            aria-label="Alcance de la consulta de órdenes"
            className="mb-6 rounded-2xl border border-blue-200 bg-gradient-to-br from-blue-50 via-white to-emerald-50 p-4 shadow-sm"
          >
            <p className="font-semibold text-slate-900">
              {total} {total === 1 ? "orden" : "órdenes"} en la consulta ·{" "}
              {orders.length} en esta página
            </p>
            <p className="mt-1 text-sm text-slate-600">
              Búsqueda y filtros consultan el servidor. Exportar página descarga
              las filas visibles; Exportar consulta obtiene todos los resultados
              filtrados en una nueva lectura, hasta 1.000 órdenes.
            </p>
            <p className="mt-1 text-xs text-slate-500">
              Precios registrados en USD y fechas de Caracas. Los históricos sin
              precio exacto se señalan para revisión. Los datos pueden cambiar
              entre consultas.
            </p>
            {read.lastExport && (
              <p
                role="status"
                className="mt-2 text-sm font-medium text-emerald-800"
              >
                {read.lastExport.scope === "complete"
                  ? "Consulta completa"
                  : "Página"}{" "}
                exportada: {read.lastExport.rows} órdenes de un total consultado
                de {read.lastExport.total}.
              </p>
            )}
          </section>
        )}
        {!loading && snapshot && total > 0 && (
          <nav
            aria-label="Páginas de órdenes"
            className="mb-6 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-200 bg-white p-4"
          >
            <p role="status" className="text-sm text-slate-700">
              Órdenes {from}–{to} de {total} ·{" "}
              {offset >= total
                ? "Página fuera de rango"
                : `Página ${Math.floor(offset / size) + 1} de ${Math.ceil(total / size)}`}
            </p>
            <div className="flex min-w-0 flex-wrap items-center gap-2">
              <label className="text-sm" htmlFor="order-page-size">
                Por página
              </label>
              <select
                id="order-page-size"
                className="h-11 rounded-lg border bg-white px-2"
                value={pageSize}
                disabled={read.blocked}
                onChange={(e) => {
                  const limit = Number(e.target.value);
                  setPageSize(limit);
                  void read.resize(limit);
                }}
              >
                <option value={20}>20</option>
                <option value={50}>50</option>
                <option value={100}>100</option>
              </select>
              <Button
                variant="outline"
                className="h-11"
                disabled={read.blocked || offset === 0}
                onClick={() => void read.go(0)}
              >
                Primera
              </Button>
              <Button
                variant="outline"
                className="h-11"
                disabled={read.blocked || offset === 0}
                onClick={() => void read.go(Math.max(0, offset - size))}
              >
                Anterior
              </Button>
              <Button
                variant="outline"
                className="h-11"
                disabled={read.blocked || offset + size >= total}
                onClick={() => void read.go(offset + size)}
              >
                Siguiente
              </Button>
              <Button
                variant="outline"
                className="h-11"
                disabled={read.blocked || offset === lastOffset}
                onClick={() => void read.go(lastOffset)}
              >
                Última
              </Button>
            </div>
          </nav>
        )}
        {/* Lista */}
        {loading ? (
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
            {Array.from({ length: 6 }).map((_, i) => (
              <OrderSkeleton key={i} />
            ))}
          </div>
        ) : error && orders.length === 0 ? (
          <Card>
            <CardContent className="py-12 text-center text-gray-600">
              El listado no está disponible. Reintenta la consulta indicada
              arriba.
            </CardContent>
          </Card>
        ) : orders.length === 0 ? (
          <Card>
            <CardContent className="py-16 text-center text-gray-500">
              <Package className="w-12 h-12 mx-auto mb-4 opacity-50" />
              <p>
                {total > 0
                  ? "La página ya no contiene órdenes. Usa Primera para consultar desde el inicio."
                  : "No se encontraron órdenes."}
              </p>
            </CardContent>
          </Card>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
            {orders.map((order) => {
              const nextActions: OrderStatus[] =
                cancellationBlocks(order.id) || order.assignment_review
                  ? []
                  : getNextActions(order.status);

              const hasRider = !!order.assigned_rider_id;
              const showAssignButton = canOfferAssignment(order);

              return (
                <Card
                  key={order.id}
                  role="article"
                  aria-label={`Orden ${order.external_id || order.id}`}
                  className={`group hover:shadow-lg transition-all duration-200 border border-gray-100 relative overflow-hidden ${order.status === "CANCELADO" ? "opacity-60 grayscale" : order.status === "FALLIDO" ? "opacity-75 border-orange-200 bg-orange-50/30" : ""}`}
                >
                  <div
                    className={`h-1.5 w-full ${
                      order.status === "ENTREGADO"
                        ? "bg-green-500"
                        : order.status === "CANCELADO"
                          ? "bg-red-500"
                          : order.status === "FALLIDO"
                            ? "bg-orange-500"
                            : order.status === "EN_RUTA"
                              ? "bg-purple-500"
                              : "bg-blue-500"
                    }`}
                  />

                  <CardHeader className="pb-3">
                    <div className="flex justify-between items-start mb-2">
                      <Badge
                        className={`${getStatusColor(order.status)} border font-semibold`}
                      >
                        {order.status}
                      </Badge>
                      <span className="text-xs text-gray-400 font-mono">
                        #{order.external_id || order.id}
                      </span>
                    </div>
                    <CardTitle
                      className="text-lg cursor-pointer group-hover:text-blue-600 transition-colors"
                      onClick={() =>
                        order.assignment_review
                          ? setOrderToReview(order)
                          : router.push(
                              `/manager/operations/orders/${order.id}`,
                            )
                      }
                    >
                      {order.customer_name || "Cliente General"}
                    </CardTitle>
                  </CardHeader>

                  <CardContent className="space-y-3">
                    <div className="flex items-start gap-2 text-sm text-gray-600">
                      <Clock className="w-4 h-4 mt-0.5 text-gray-400 shrink-0" />
                      <span>{catalogDate(order.created_at)}</span>
                    </div>
                    <div className="flex items-start gap-2 text-sm text-gray-600">
                      <MapPin className="w-4 h-4 mt-0.5 text-gray-400 shrink-0" />
                      <span className="line-clamp-2">
                        {order.delivery_address}
                      </span>
                    </div>

                    <div
                      className={`text-xs px-2 py-2 rounded border flex items-start gap-2 ${getRiderBadgeClass(order)}`}
                    >
                      <Truck className="w-3 h-3 mt-0.5 shrink-0" />
                      <div className="min-w-0">
                        <p className="font-semibold truncate">
                          {getRiderName(order)}
                        </p>
                        <p className="opacity-80 truncate">
                          {getRiderVehicle(order)}
                        </p>
                      </div>
                    </div>

                    {order.assignment_review && (
                      <div className="rounded-lg border border-amber-200 bg-amber-50 p-3 text-xs text-amber-900">
                        <p className="font-semibold">Revisión de asignación</p>
                        <p className="mt-1">{order.assignment_review}</p>
                        <p className="mt-1">
                          Consulta disponible · cambios bloqueados
                        </p>
                      </div>
                    )}
                    <div className="pt-3 border-t flex justify-between items-center">
                      <span className="text-xs text-gray-500">
                        Precio registrado
                      </span>
                      <OrderPriceAmount order={order} />
                    </div>

                    <div className="flex gap-2 pt-2 mt-2 flex-wrap">
                      <Button
                        variant="outline"
                        size="sm"
                        className="flex-1 text-xs"
                        onClick={() =>
                          order.assignment_review
                            ? setOrderToReview(order)
                            : router.push(
                                `/manager/operations/orders/${order.id}`,
                              )
                        }
                      >
                        <Eye className="w-3 h-3 mr-1" /> Ver
                      </Button>

                      {showAssignButton && (
                        <Dialog
                          open={orderToAssign?.id === order.id}
                          onOpenChange={(isOpen) => {
                            if (!isOpen) {
                              setOrderToAssign(null);
                              setSelectedRiderId("");
                            }
                          }}
                        >
                          <DialogTrigger asChild>
                            <Button
                              size="sm"
                              variant={hasRider ? "secondary" : "default"}
                              className="text-xs"
                              onClick={() => handleAssignClick(order)}
                            >
                              <Truck className="w-3 h-3 mr-1" />{" "}
                              {hasRider ? "Reasignar" : "Asignar"}
                            </Button>
                          </DialogTrigger>

                          <DialogContent className="sm:max-w-[425px]">
                            <DialogHeader>
                              <DialogTitle>
                                {hasRider ? "Reasignar" : "Asignar"} Orden #
                                {order.external_id || order.id}
                              </DialogTitle>
                              <DialogDescription>
                                {hasRider
                                  ? "Cambia el repartidor actual por otro disponible."
                                  : "Elige un repartidor disponible o usa la asignación automática."}
                              </DialogDescription>
                            </DialogHeader>

                            <div className="py-4 space-y-4">
                              {!hasRider && order.status === "PENDIENTE" && (
                                <div className="bg-indigo-50 p-3 rounded-lg border border-indigo-100">
                                  <Button
                                    onClick={performAutoAssign}
                                    disabled={assigningAuto}
                                    className="w-full bg-indigo-600 hover:bg-indigo-700 text-white"
                                  >
                                    {assigningAuto ? (
                                      <>
                                        <div className="animate-spin mr-2 h-4 w-4 border-2 border-white border-t-transparent rounded-full" />
                                        Buscando repartidor cercano...
                                      </>
                                    ) : (
                                      <>
                                        <Zap className="w-4 h-4 mr-2" />{" "}
                                        Asignación Automática (Más cercano)
                                      </>
                                    )}
                                  </Button>
                                </div>
                              )}

                              <div className="relative flex py-2 items-center">
                                <div className="flex-grow border-t border-gray-200"></div>
                                <span className="flex-shrink-0 mx-4 text-gray-400 text-xs uppercase">
                                  O selecciona manualmente
                                </span>
                                <div className="flex-grow border-t border-gray-200"></div>
                              </div>

                              <div className="space-y-2">
                                <Label htmlFor="rider-select-manual">
                                  Repartidor Disponible
                                </Label>
                                <Select
                                  value={selectedRiderId}
                                  onValueChange={(val) =>
                                    setSelectedRiderId(val)
                                  }
                                  disabled={ridersLoading || !!ridersError}
                                >
                                  <SelectTrigger
                                    id="rider-select-manual"
                                    className="w-full"
                                  >
                                    <SelectValue placeholder="Selecciona un repartidor..." />
                                  </SelectTrigger>
                                  <SelectContent>
                                    {riders.length === 0 ? (
                                      <div className="p-2 text-sm text-gray-500 text-center">
                                        {ridersLoading
                                          ? "Consultando repartidores…"
                                          : ridersError
                                            ? "Catálogo de repartidores no disponible"
                                            : "No hay repartidores activos disponibles"}
                                      </div>
                                    ) : (
                                      riders.map((r) => (
                                        <SelectItem key={r.id} value={r.id}>
                                          {r.first_name} {r.last_name} -{" "}
                                          {r.vehicle_type || "Vehículo"}
                                        </SelectItem>
                                      ))
                                    )}
                                  </SelectContent>
                                </Select>
                              </div>
                            </div>

                            <DialogFooter className="gap-2 sm:gap-0">
                              <Button
                                type="button"
                                variant="outline"
                                onClick={() => {
                                  setOrderToAssign(null);
                                  setSelectedRiderId("");
                                }}
                              >
                                Cancelar
                              </Button>
                              <Button
                                onClick={performManualAssign}
                                disabled={
                                  !selectedRiderId ||
                                  assigningManual ||
                                  ridersLoading ||
                                  !!ridersError ||
                                  riders.length === 0
                                }
                              >
                                {assigningManual ? "Asignando..." : "Confirmar"}
                              </Button>
                            </DialogFooter>
                          </DialogContent>
                        </Dialog>
                      )}

                      {nextActions.map((nextStatus) => (
                        <Button
                          key={nextStatus}
                          size="sm"
                          variant="outline"
                          className="text-green-600 border-green-200 hover:bg-green-50"
                          onClick={() =>
                            handleQuickStatusChange(order.id, nextStatus)
                          }
                        >
                          <CheckCircle className="w-3 h-3 mr-1" />{" "}
                          {nextStatus.replace("_", " ")}
                        </Button>
                      ))}

                      {canCancel && !cancellationBlocks(order.id) &&
                        !order.assignment_review &&
                        order.status !== "CANCELADO" &&
                        order.status !== "ENTREGADO" &&
                        order.status !== "FALLIDO" && (
                          <Button
                            variant="outline"
                            size="sm"
                            className="text-red-600 hover:bg-red-50 hover:text-red-700 border-red-200"
                             aria-label={`Cancelar orden ${reference(order.external_id)}`}
                            onClick={(e) => {
                              e.stopPropagation();
                              handleDeleteClick(order.id, order.external_id);
                            }}
                          >
                            <Trash2 className="w-3 h-3" />
                          </Button>
                        )}
                    </div>
                  </CardContent>
                </Card>
              );
            })}
          </div>
        )}
      </div>

      <DeliveryReadDialog
        title="Revisa la consulta de órdenes"
        message={read.message}
        close={read.closeMessage}
      />
      <Dialog
        open={!!orderToReview}
        onOpenChange={(open) => {
          if (!open) setOrderToReview(null);
        }}
      >
        <DialogContent className="max-w-2xl max-h-[85vh] overflow-y-auto">
          <DialogHeader>
            <DialogTitle>Revisión de asignación</DialogTitle>
            <DialogDescription>
              Datos registrados de la orden. Los vínculos no se modifican ni se
              elige automáticamente un repartidor.
            </DialogDescription>
          </DialogHeader>
          {orderToReview && (
            <div className="space-y-4 text-sm">
              <p className="font-semibold">
                {orderToReview.external_id || orderToReview.id} ·{" "}
                {orderToReview.customer_name || "Cliente no informado"}
              </p>
              <p>{orderToReview.delivery_address}</p>
              <dl className="space-y-3">
                {[
                  ["ID de la orden", orderToReview.id],
                  ["Estado registrado", orderToReview.status],
                  [
                    "Repartidor asignado en la orden",
                    orderToReview.assigned_rider_id,
                  ],
                  ["Alias rider_id de la orden", orderToReview.rider_id],
                  ["Relación assigned_rider", orderToReview.assigned_rider?.id],
                  ["Relación rider", orderToReview.rider?.id],
                  ["ID de la entrega", orderToReview.delivery?.id],
                  [
                    "Repartidor de la entrega",
                    orderToReview.delivery?.rider_id,
                  ],
                ].map(([label, value]) => (
                  <div
                    key={String(label)}
                    className="rounded-lg border bg-slate-50 p-3"
                  >
                    <dt className="text-xs text-slate-500">{label}</dt>
                    <dd className="mt-1 break-all font-mono">
                      {reference(value)}
                    </dd>
                  </div>
                ))}
              </dl>
              <p className="rounded-lg bg-amber-50 p-3 text-amber-900">
                Revisa la asignación antes de realizar cambios. El historial y
                los importes permanecen intactos.
              </p>
            </div>
          )}
          <DialogFooter>
            <Button variant="outline" onClick={() => setOrderToReview(null)}>
              Cerrar revisión
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
      <Dialog
        open={!!orderToDeliver}
        onOpenChange={(open) => {
          if (!open && !deliveryPending.current) {
            setOrderToDeliver(null);
            setDeliveryOtp("");
            setDeliveryError(null);
          }
        }}
      >
        <DialogContent className="w-[calc(100vw-2rem)] sm:w-full sm:max-w-md max-h-[90dvh] overflow-y-auto border-blue-100">
          <DialogHeader>
            <div className="mb-2 flex h-11 w-11 items-center justify-center rounded-xl bg-emerald-50 text-emerald-600">
              <CheckCircle className="h-6 w-6" />
            </div>
            <DialogTitle>Confirmar entrega</DialogTitle>
            <DialogDescription>
              Orden #
              {orderToDeliver?.external_id || orderToDeliver?.id.slice(0, 8)}.
              Confirma la recepción antes de marcarla como entregada.
            </DialogDescription>
          </DialogHeader>
          <div className="space-y-4 py-2">
            <div className="rounded-lg border border-blue-100 bg-blue-50/60 p-3 text-sm text-blue-900">
              Si la entrega requiere OTP, solicita el código al destinatario. El
              servidor verificará el código antes de completar la orden.
            </div>
            <div className="space-y-2">
              <Label htmlFor="delivery-otp">
                OTP de entrega (si corresponde)
              </Label>
              <Input
                id="delivery-otp"
                value={deliveryOtp}
                onChange={(event) => setDeliveryOtp(event.target.value)}
                autoComplete="one-time-code"
                maxLength={128}
                disabled={delivering || sendingOtp}
                aria-invalid={!!deliveryError}
                aria-describedby="delivery-otp-help"
              />
              <p id="delivery-otp-help" className="text-xs text-slate-500">
                Conserva los ceros iniciales. Si no se configuró OTP, puedes
                confirmar sin código.
              </p>
            </div>
            {(user?.role === "SUPERADMIN" || user?.role === "GERENTE") && (
              <div className="space-y-2 rounded-lg border border-blue-100 bg-blue-50/60 p-3">
                <p className="text-sm font-medium text-blue-950">
                  ¿El destinatario no tiene su código?
                </p>
                <p className="text-xs text-blue-900">
                  Para entregas configuradas con OTP, puedes enviarlo al correo
                  registrado del destinatario. Requiere correo saliente
                  configurado. No compartas el código antes de recibir el
                  pedido.
                </p>
                <Button
                  variant="outline"
                  className="w-full border-blue-200 text-blue-800"
                  disabled={sendingOtp || delivering || read.blocked}
                  onClick={() => void sendOtpEmail()}
                >
                  {sendingOtp ? "Enviando código..." : "Enviar OTP por correo"}
                </Button>
                {otpEmailNotice && (
                  <p role="status" className="text-xs text-blue-900">
                    {otpEmailNotice}
                  </p>
                )}
              </div>
            )}
            {deliveryError && (
              <Alert variant="destructive">
                <AlertDescription>{deliveryError}</AlertDescription>
              </Alert>
            )}
          </div>
          <DialogFooter className="gap-2">
            {deliveryError && (
              <Button
                variant="outline"
                disabled={delivering || sendingOtp}
                onClick={() => void confirmDelivery(true)}
              >
                Consultar estado
              </Button>
            )}
            <Button
              variant="outline"
              disabled={delivering || sendingOtp}
              onClick={() => {
                setOrderToDeliver(null);
                setDeliveryOtp("");
                setDeliveryError(null);
              }}
            >
              Volver
            </Button>
            <Button
              className="bg-emerald-600 hover:bg-emerald-700"
              disabled={delivering || sendingOtp || read.blocked}
              onClick={() => void confirmDelivery()}
            >
              {delivering ? "Confirmando..." : "Confirmar entrega"}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
      {orderToFail && !cancellationGuard.isBlocked(orderToFail.id) && (
        <OrderFailureDialog
          key={orderToFail.id}
          order={orderToFail}
          onClose={() => setOrderToFail(null)}
          onRefresh={fetchInitialData}
        />
      )}

    </div>
  );
}

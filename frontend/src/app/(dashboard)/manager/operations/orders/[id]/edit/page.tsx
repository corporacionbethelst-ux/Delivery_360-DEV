"use client";

import React, {
  useEffect,
  useMemo,
  useState,
  useRef,
  useCallback,
} from "react";
import { useParams, useRouter } from "next/navigation";
import {
  ArrowLeft,
  AlertCircle,
  DollarSign,
  Loader2,
  MapPin,
  Package,
  PlusCircle,
  Save,
  Trash2,
  UserRound,
} from "lucide-react";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardFooter,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import {
  exactMoneyLabel,
  priceOrder,
  ExactPriceLine,
} from "@/lib/order-pricing";
import {
  orderService,
  OrderItem,
  PriorityLevel,
  type Order,
  type OrderUpdateInput,
} from "@/services/order.service";

import { ManagerPageBoundary } from "@/components/layout/ManagerPageBoundary";
import { capturePrivateTask } from "@/lib/private-task";
import { getCredentialGeneration } from "@/lib/auth-session";
import { useAuthStore } from "@/stores/authStore";
import { orderQuoteId } from "@/lib/order-currency-quote";
import {
  beginOrderEdit,
  clearOrderEdit,
  pendingOrderEdit,
} from "@/lib/order-edit-session";
import { saveOrderEdit } from "@/services/order-edit.service";
import { toast } from "@/lib/feedback";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";

interface EditableOrderItem extends Record<string, unknown> {
  product_name: string;
  quantity: string;
  unit_price: string;
}

const EDITABLE_STATUSES = ["PENDIENTE", "ASIGNADO"];

const normalizeItems = (
  items?: (OrderItem | ExactPriceLine)[],
): EditableOrderItem[] => {
  if (!items || items.length === 0) {
    return [{ product_name: "", quantity: "1", unit_price: "0.00" }];
  }

  return items.map((item) => ({
    product_name: String(item.product_name ?? ""),
    quantity: String(item.quantity ?? ""),
    unit_price: String(item.unit_price ?? ""),
  }));
};

export default function EditOrderPage() {
  const params = useParams();
  const orderId = typeof params.id === "string" ? params.id : "";
  return (
    <ManagerPageBoundary
      scope={`order-edit:${orderId}`}
      roles={["SUPERADMIN", "GERENTE", "OPERADOR"]}
    >
      <PrivateEditOrder orderId={orderId} />
    </ManagerPageBoundary>
  );
}
function PrivateEditOrder({ orderId }: { orderId: string }) {
  const router = useRouter(),
    { user } = useAuthStore(),
    actorId = user?.id;
  const generation = getCredentialGeneration(),
    alive = useRef(false),
    busy = useRef(false),
    sequence = useRef(0);
  const [needsReview, setNeedsReview] = useState(false);
  const [loaded, setLoaded] = useState(false),
    [pending, setPending] = useState(false),
    [markerIssue, setMarkerIssue] = useState(false);
  const [review, setReview] = useState<Order | null>(null),
    [confirmation, setConfirmation] = useState<OrderUpdateInput | null>(null),
    [adopt, setAdopt] = useState(false);
  const [message, setMessage] = useState<{
    title: string;
    text: string;
  } | null>(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);

  const [priceLocked, setPriceLocked] = useState(false);
  const [lockedPricing, setLockedPricing] = useState<ReturnType<
    typeof priceOrder
  > | null>(null);
  const [revision, setRevision] = useState<number | null>(null);
  const [exactLoaded, setExactLoaded] = useState(false);
  const [currency, setCurrency] = useState<string | undefined>();
  const [externalId, setExternalId] = useState("");
  const [status, setStatus] = useState("");
  const [customerName, setCustomerName] = useState("");
  const [customerPhone, setCustomerPhone] = useState("");
  const [customerEmail, setCustomerEmail] = useState("");
  const [pickupAddress, setPickupAddress] = useState("");
  const [pickupName, setPickupName] = useState("");
  const [pickupPhone, setPickupPhone] = useState("");
  const [deliveryAddress, setDeliveryAddress] = useState("");
  const [deliveryReference, setDeliveryReference] = useState("");
  const [deliveryInstructions, setDeliveryInstructions] = useState("");
  const [deliveryFee, setDeliveryFee] = useState("0.00");
  const [priority, setPriority] = useState<PriorityLevel>("NORMAL");
  const [items, setItems] = useState<EditableOrderItem[]>([
    { product_name: "", quantity: "1", unit_price: "0.00" },
  ]);

  const preview = useMemo(() => {
    try {
      return priceOrder(items, deliveryFee);
    } catch {
      return null;
    }
  }, [items, deliveryFee]);
  const isEditable =
    loaded &&
    !needsReview &&
    !loading &&
    !saving &&
    !pending &&
    !markerIssue &&
    EDITABLE_STATUSES.includes(status) &&
    currency === "USD";

  const applyOrder = useCallback((order: Order) => {
    setExternalId(order.external_id || order.id.slice(0, 8));
    setStatus(order.status);
    setCurrency(order.currency ?? undefined);
    setCustomerName(order.customer_name || "");
    setCustomerPhone(order.customer_phone || "");
    setCustomerEmail(order.customer_email || "");
    setPickupAddress(order.pickup_address || "");
    setPickupName(order.pickup_name || "");
    setPickupPhone(order.pickup_phone || "");
    setDeliveryAddress(order.delivery_address || "");
    setDeliveryReference(order.delivery_reference || "");
    setDeliveryInstructions(order.delivery_instructions || "");
    setDeliveryFee(order.pricing?.delivery_fee ?? "");
    setRevision(order.pricing?.revision ?? null);
    setExactLoaded(!!order.pricing);
    setPriceLocked(order.collection_locked === true);
    setLockedPricing(order.pricing ?? null);
    setPriority(order.priority || "NORMAL");
    setItems(normalizeItems(order.pricing?.items ?? order.items));
    setLoaded(true);
    setNeedsReview(false);
  }, []);
  const retire = useCallback(() => {
    setLoaded(false);
    setNeedsReview(true);
    setAdopt(false);
    setExternalId("");
    setStatus("");
    setCurrency(undefined);
    setDeliveryFee("");
    setExactLoaded(false);
    setPriceLocked(false);
    setReview(null);
    setConfirmation(null);
    setCustomerName("");
    setCustomerPhone("");
    setCustomerEmail("");
    setPickupAddress("");
    setPickupName("");
    setPickupPhone("");
    setDeliveryAddress("");
    setDeliveryReference("");
    setDeliveryInstructions("");
    setItems([{ product_name: "", quantity: "1", unit_price: "0.00" }]);
    setLockedPricing(null);
    setRevision(null);
  }, []);
  const loadOrder = useCallback(
    async (initial = false) => {
      if (!actorId || busy.current || generation !== getCredentialGeneration())
        return;
      busy.current = true;
      const ticket = ++sequence.current;
      let task: ReturnType<typeof capturePrivateTask> | undefined;
      const current = () =>
        alive.current &&
        ticket === sequence.current &&
        generation === getCredentialGeneration() &&
        (!task || task.isCurrent());
      setLoading(true);
      setReview(null);
      setNeedsReview(true);
      try {
        task = capturePrivateTask();
        if (task.generation !== generation) return;
        orderQuoteId(orderId);
        const order = await orderService.getById(orderId);
        task.assertCurrent();
        if (!current()) return;
        if (order.id !== orderId)
          throw new Error("Identidad de orden por confirmar");
        setReview(order);
        if (initial) applyOrder(order);
        setMessage(null);
      } catch (error) {
        if (!current()) return;
        const failure = error as {
          status?: number;
          response?: { status?: number };
        };
        if (
          [401, 403].includes(failure?.status ?? failure?.response?.status ?? 0)
        )
          retire();
        setMessage({
          title: "Orden por confirmar",
          text: "No se pudo confirmar esta consulta de la orden. Un fallo no significa que la orden esté vacía. Consulta de nuevo; el borrador de esta sesión, cuando existe, se conserva y no se envía automáticamente.",
        });
      } finally {
        if (current()) {
          setLoading(false);
          busy.current = false;
        }
      }
    },
    [actorId, orderId, generation, applyOrder, retire],
  );
  useEffect(() => {
    const requests = sequence;
    alive.current = true;
    try {
      if (actorId) setPending(pendingOrderEdit(actorId, orderId));
    } catch {
      setMarkerIssue(true);
    }
    void loadOrder(true);
    return () => {
      alive.current = false;
      requests.current++;
      busy.current = false;
    };
  }, [actorId, orderId, loadOrder]);

  const addItem = () => {
    setItems((prev) => [
      ...prev,
      { product_name: "", quantity: "1", unit_price: "0.00" },
    ]);
  };

  const removeItem = (index: number) => {
    setItems((prev) =>
      prev.length === 1
        ? [{ product_name: "", quantity: "1", unit_price: "0.00" }]
        : prev.filter((_, i) => i !== index),
    );
  };

  const updateItem = (
    index: number,
    field: keyof EditableOrderItem,
    value: string,
  ) => {
    setItems((prev) => {
      const next = [...prev];
      next[index] = { ...next[index], [field]: value };
      return next;
    });
  };

  const prepareSave = (event: React.FormEvent) => {
    event.preventDefault();
    if (!actorId || busy.current || generation !== getCredentialGeneration())
      return;
    try {
      if (capturePrivateTask().generation !== generation) return;
    } catch {
      return;
    }
    if (
      !isEditable ||
      (!priceLocked &&
        (!preview || items.some((item) => !item.product_name.trim()))) ||
      !pickupAddress.trim() ||
      !deliveryAddress.trim()
    ) {
      setMessage({
        title: "Revisa el borrador",
        text: "Completa dirección de recogida, dirección de entrega y productos válidos antes de guardar.",
      });
      return;
    }
    setConfirmation({
      pickup_address: pickupAddress.trim(),
      pickup_contact: pickupName.trim(),
      pickup_phone: pickupPhone.trim(),
      delivery_address: deliveryAddress.trim(),
      delivery_reference: deliveryReference.trim(),
      delivery_instructions: deliveryInstructions.trim(),
      ...(!priceLocked && preview
        ? {
            items: preview.items.map((item) => ({
              ...item,
              product_name: String(item.product_name).trim(),
              quantity: item.quantity!,
              unit_price: item.unit_price!,
            })),
            currency: "USD",
            expected_pricing_revision: revision,
            subtotal: preview.subtotal,
            delivery_fee: preview.delivery_fee,
            total: preview.total,
          }
        : {}),
      priority,
    });
  };
  const confirmSave = async () => {
    const payload = confirmation;
    if (
      !actorId ||
      !payload ||
      busy.current ||
      !isEditable ||
      generation !== getCredentialGeneration()
    )
      return;
    let task: ReturnType<typeof capturePrivateTask>;
    try {
      task = capturePrivateTask();
      if (task.generation !== generation) return;
    } catch {
      return;
    }
    const ticket = ++sequence.current;
    const current = () =>
      alive.current &&
      ticket === sequence.current &&
      task.isCurrent() &&
      generation === getCredentialGeneration();
    busy.current = true;
    setSaving(true);
    setConfirmation(null);
    setReview(null);
    try {
      beginOrderEdit(actorId, orderId);
      setPending(true);
    } catch {
      if (current()) {
        setMarkerIssue(true);
        setMessage({
          title: "No se inició el guardado",
          text: "No se pudo conservar el aviso local o ya existe uno. No se inició un nuevo PATCH. Revisa el estado actual antes de continuar.",
        });
        setSaving(false);
        busy.current = false;
      }
      return;
    }
    try {
      const updated = await saveOrderEdit(orderId, payload);
      task.assertCurrent();
      if (!current()) return;
      try {
        clearOrderEdit(actorId, orderId);
      } catch {
        setMarkerIssue(true);
        setMessage({
          title: "Guardado confirmado; aviso por retirar",
          text: "El servidor confirmó los campos enviados, pero no se pudo retirar el aviso de esta pestaña. Consulta la versión actual antes de continuar.",
        });
        return;
      }
      setPending(false);
      toast.success("El servidor confirmó los campos enviados.");
      router.push(`/manager/operations/orders/${updated.id}`);
    } catch (error) {
      if (!current()) return;
      const failure = error as {
          status?: number;
          response?: { status?: number };
        },
        code = failure?.status ?? failure?.response?.status;
      if (code === 401 || code === 403) retire();
      setMessage({
        title:
          code === 412
            ? "Precio por revisar"
            : "Resultado del guardado por confirmar",
        text:
          code === 412
            ? "El precio cambió mientras editabas. Tu borrador sigue aquí; consulta la versión actual antes de decidir qué conservar. No se repite el PATCH."
            : "No se pudo confirmar el resultado. El aviso local bloquea nuevos envíos, incluso después de recargar. Consulta la versión actual; este aviso no prueba que el servidor rechazara ni cancelara la edición.",
      });
    } finally {
      if (current()) {
        setSaving(false);
        busy.current = false;
      }
    }
  };
  const adoptReview = () => {
    if (
      !actorId ||
      !review ||
      busy.current ||
      saving ||
      loading ||
      generation !== getCredentialGeneration()
    )
      return;
    try {
      if (capturePrivateTask().generation !== generation) return;
      clearOrderEdit(actorId, orderId);
      applyOrder(review);
      setPending(false);
      setMarkerIssue(false);
      setAdopt(false);
      setMessage(null);
    } catch {
      setAdopt(false);
      setMarkerIssue(true);
      setMessage({
        title: "Aviso local por revisar",
        text: "No se pudo retirar el aviso. El guardado permanece bloqueado; no se envió ninguna edición.",
      });
    }
  };
  const dialogs = (
    <>
      <Dialog
        open={!!message}
        onOpenChange={(open) => {
          if (!open) setMessage(null);
        }}
      >
        <DialogContent className="w-[calc(100vw-2rem)] max-h-[85dvh] overflow-y-auto rounded-xl sm:max-w-lg">
          <DialogHeader>
            <DialogTitle className="pr-6">{message?.title}</DialogTitle>
            <DialogDescription>{message?.text}</DialogDescription>
          </DialogHeader>
          <DialogFooter className="gap-2">
            <Button variant="outline" onClick={() => setMessage(null)}>
              Volver
            </Button>
            <Button
              disabled={loading || saving}
              onClick={() => void loadOrder(!loaded)}
            >
              Consultar estado actual
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
      <Dialog
        open={!!confirmation}
        onOpenChange={(open) => {
          if (!open) setConfirmation(null);
        }}
      >
        <DialogContent className="w-[calc(100vw-2rem)] max-h-[85dvh] overflow-y-auto rounded-xl sm:max-w-lg">
          <DialogHeader>
            <DialogTitle className="pr-6">
              Confirmar cambios de la orden
            </DialogTitle>
            <DialogDescription>
              Revisa los datos que se enviarán. Los campos opcionales vacíos se
              guardarán vacíos. La confirmación no evita cambios concurrentes de
              otros operadores.
            </DialogDescription>
          </DialogHeader>
          <dl className="space-y-3 break-words text-sm">
            <div>
              <dt className="font-semibold">Recogida</dt>
              <dd>{confirmation?.pickup_address}</dd>
            </div>
            <div>
              <dt className="font-semibold">Entrega</dt>
              <dd>{confirmation?.delivery_address}</dd>
            </div>
            <div>
              <dt className="font-semibold">Prioridad</dt>
              <dd>{confirmation?.priority}</dd>
            </div>
            <div>
              <dt className="font-semibold">Precio</dt>
              <dd>
                {priceLocked
                  ? "Protegido: no se envían productos ni importes."
                  : `${exactMoneyLabel(confirmation?.total as string | undefined)} · revisión cargada ${revision ?? "histórica sin revisión"}`}
              </dd>
            </div>
          </dl>
          <DialogFooter className="gap-2">
            <Button variant="outline" onClick={() => setConfirmation(null)}>
              Volver al borrador
            </Button>
            <Button
              onClick={() => void confirmSave()}
              disabled={saving || loading || pending || markerIssue}
            >
              Confirmar cambios
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
      <Dialog open={adopt} onOpenChange={setAdopt}>
        <DialogContent className="w-[calc(100vw-2rem)] max-h-[85dvh] overflow-y-auto rounded-xl sm:max-w-lg">
          <DialogHeader>
            <DialogTitle className="pr-6">
              Usar la versión consultada
            </DialogTitle>
            <DialogDescription>
              Se descartará el borrador visible y se cargará la versión obtenida
              por GET. Si hay un aviso local, se retirará solo de esta pestaña.
              Esta acción no cancela el PATCH anterior ni acredita que fallara;
              tampoco es un comprobante de esa edición.
            </DialogDescription>
          </DialogHeader>
          <DialogFooter className="gap-2">
            <Button variant="outline" onClick={() => setAdopt(false)}>
              Conservar borrador
            </Button>
            <Button
              disabled={!review || loading || saving}
              onClick={adoptReview}
            >
              Cargar versión y retirar aviso
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </>
  );

  if (!loaded)
    return (
      <div className="mx-auto max-w-5xl space-y-4 p-4 sm:p-6">
        {dialogs}
        <section className="rounded-2xl border border-blue-200 bg-gradient-to-br from-blue-50 via-white to-indigo-50 p-5">
          <h1 className="text-2xl font-bold">Editar Orden</h1>
          <p role="status" className="mt-3 text-sm text-slate-600">
            {loading
              ? "Consultando la orden…"
              : "Orden por confirmar. No hay una versión verificada para mostrar."}
          </p>
          <Button
            className="mt-4"
            disabled={loading || saving}
            onClick={() => void loadOrder(true)}
          >
            Consultar orden
          </Button>
        </section>
      </div>
    );

  return (
    <div
      aria-busy={loading || saving}
      className="min-w-0 bg-gray-50 min-h-screen p-4 sm:p-6"
    >
      {dialogs}
      <div className="max-w-5xl mx-auto space-y-6">
        <div className="flex min-w-0 items-start gap-4">
          <Button
            aria-label="Volver"
            variant="outline"
            size="icon"
            onClick={() => router.back()}
          >
            <ArrowLeft className="w-5 h-5" />
          </Button>
          <div className="min-w-0">
            <h1 className="min-w-0 break-words text-2xl font-bold text-gray-900">
              <Package className="w-6 h-6 text-blue-600" />
              Editar Orden #{externalId}
            </h1>
            <p className="text-sm text-gray-500">
              Revisa direcciones, productos y precio antes de confirmar. Los
              datos del cliente se conservan.
            </p>
          </div>
        </div>

        <section
          aria-label="Revisión de edición"
          className="min-w-0 rounded-2xl border border-sky-200 bg-gradient-to-br from-sky-50 via-white to-indigo-50 p-4 shadow-sm"
        >
          <h2 className="font-semibold text-sky-950">
            Borrador y versión consultada
          </h2>
          <p className="mt-2 text-sm text-slate-600">
            Consultar no reemplaza el borrador ni repite el guardado. El aviso
            local, cuando existe, pertenece a esta cuenta, orden y pestaña; no
            cancela cambios que ya se hayan procesado.
          </p>
          {(pending || markerIssue || needsReview) && (
            <p
              role="status"
              className="mt-3 rounded-xl border border-amber-200 bg-amber-50 p-3 text-sm text-amber-950"
            >
              Hay una edición o consulta por revisar. Nuevos guardados
              bloqueados hasta consultar y decidir qué versión conservar.
            </p>
          )}
          <div className="mt-3 flex flex-wrap gap-2">
            <Button
              type="button"
              variant="outline"
              disabled={loading || saving}
              onClick={() => void loadOrder(false)}
            >
              Consultar estado actual
            </Button>
            <Button
              type="button"
              variant="outline"
              disabled={!review || loading || saving}
              onClick={() => setAdopt(true)}
            >
              Revisar versión consultada
            </Button>
          </div>
          {review && (
            <div className="mt-3 break-words text-xs leading-5 text-slate-600">
              <p>
                Versión leída: {review.status} · revisión de precio{" "}
                {review.pricing?.revision ?? "sin confirmar"}.
              </p>
              <p>
                Recogida consultada: {review.pickup_address || "No informada"}
              </p>
              <p>
                Entrega consultada: {review.delivery_address || "No informada"}
              </p>
            </div>
          )}
        </section>

        {priceLocked && (
          <p
            role="note"
            className="rounded-xl border border-emerald-200 bg-gradient-to-r from-emerald-50 to-cyan-50 p-4 text-emerald-950"
          >
            Precio protegido por cobros pendientes o verificados. Puedes
            actualizar las direcciones y la prioridad; los productos e importes
            conservan su revisión.
          </p>
        )}
        {currency !== "USD" && (
          <p
            role="note"
            className="rounded-xl border border-amber-200 bg-amber-50 p-4 text-amber-950"
          >
            La moneda de esta orden requiere revisión antes de modificar
            importes. Los valores originales se conservan.
          </p>
        )}
        {currency === "USD" && !exactLoaded && (
          <p
            role="note"
            className="rounded-xl border border-blue-200 bg-blue-50 p-4 text-blue-950"
          >
            Precio histórico: revisa todos los productos y escribe el costo de
            envío para confirmar un nuevo precio en USD. No se convierten
            automáticamente los importes anteriores.
          </p>
        )}
        {!EDITABLE_STATUSES.includes(status) && (
          <Alert className="bg-yellow-50 border-yellow-200 text-yellow-800">
            <AlertCircle className="h-4 w-4" />
            <AlertTitle>Edición bloqueada</AlertTitle>
            <AlertDescription>
              La orden está en estado {status}. Ya no se pueden modificar
              productos ni direcciones.
            </AlertDescription>
          </Alert>
        )}

        <form
          onSubmit={prepareSave}
          className="grid grid-cols-1 lg:grid-cols-3 gap-6"
        >
          <div className="min-w-0 lg:col-span-2 space-y-6">
            <Card className="border-gray-200 bg-gray-50/60">
              <CardHeader>
                <CardTitle className="flex items-center gap-2 text-base">
                  <UserRound className="w-5 h-5 text-blue-600" /> Cliente
                  <span className="text-xs font-normal text-gray-500">
                    (bloqueado)
                  </span>
                </CardTitle>
              </CardHeader>
              <CardContent className="grid grid-cols-1 md:grid-cols-2 gap-4">
                <div className="space-y-2">
                  <Label htmlFor="edit-customerName">Nombre *</Label>
                  <Input
                    id="edit-customerName"
                    value={customerName}
                    readOnly
                    disabled
                    className="bg-gray-100 text-gray-500 cursor-not-allowed"
                  />
                </div>
                <div className="space-y-2">
                  <Label htmlFor="edit-customerPhone">Teléfono</Label>
                  <Input
                    id="edit-customerPhone"
                    value={customerPhone}
                    readOnly
                    disabled
                    className="bg-gray-100 text-gray-500 cursor-not-allowed"
                  />
                </div>
                <div className="space-y-2 md:col-span-2">
                  <Label htmlFor="edit-customerEmail">Email</Label>
                  <Input
                    id="edit-customerEmail"
                    type="email"
                    value={customerEmail}
                    readOnly
                    disabled
                    className="bg-gray-100 text-gray-500 cursor-not-allowed"
                  />
                </div>
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <CardTitle className="flex items-center gap-2 text-base">
                  <MapPin className="w-5 h-5 text-indigo-600" /> Direcciones
                </CardTitle>
              </CardHeader>
              <CardContent className="space-y-4">
                <div className="space-y-2">
                  <Label htmlFor="edit-pickupAddress">
                    Dirección de recogida *
                  </Label>
                  <Input
                    id="edit-pickupAddress"
                    value={pickupAddress}
                    onChange={(event) => setPickupAddress(event.target.value)}
                    disabled={!isEditable}
                  />
                </div>
                <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                  <div className="space-y-2">
                    <Label htmlFor="edit-pickupName">
                      Nombre del punto de recogida
                    </Label>
                    <Input
                      id="edit-pickupName"
                      value={pickupName}
                      onChange={(event) => setPickupName(event.target.value)}
                      disabled={!isEditable}
                    />
                  </div>
                  <div className="space-y-2">
                    <Label htmlFor="edit-pickupPhone">
                      Teléfono de recogida
                    </Label>
                    <Input
                      id="edit-pickupPhone"
                      value={pickupPhone}
                      onChange={(event) => setPickupPhone(event.target.value)}
                      disabled={!isEditable}
                    />
                  </div>
                </div>
                <div className="space-y-2">
                  <Label htmlFor="edit-deliveryAddress">
                    Dirección de entrega *
                  </Label>
                  <Input
                    id="edit-deliveryAddress"
                    value={deliveryAddress}
                    onChange={(event) => setDeliveryAddress(event.target.value)}
                    disabled={!isEditable}
                  />
                </div>
                <div className="space-y-2">
                  <Label htmlFor="edit-deliveryReference">
                    Referencia de entrega
                  </Label>
                  <Input
                    id="edit-deliveryReference"
                    value={deliveryReference}
                    onChange={(event) =>
                      setDeliveryReference(event.target.value)
                    }
                    disabled={!isEditable}
                  />
                </div>
                <div className="space-y-2">
                  <Label htmlFor="edit-deliveryInstructions">
                    Instrucciones
                  </Label>
                  <Textarea
                    id="edit-deliveryInstructions"
                    value={deliveryInstructions}
                    onChange={(event) =>
                      setDeliveryInstructions(event.target.value)
                    }
                    disabled={!isEditable}
                    rows={3}
                  />
                </div>
              </CardContent>
            </Card>

            <Card>
              <CardHeader className="flex flex-row items-center justify-between">
                <CardTitle className="flex items-center gap-2">
                  <Package className="w-5 h-5" /> Productos
                </CardTitle>
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  onClick={addItem}
                  disabled={!isEditable || priceLocked}
                >
                  <PlusCircle className="w-4 h-4 mr-2" /> Agregar
                </Button>
              </CardHeader>
              <CardContent className="space-y-3">
                {items.map((item, index) => (
                  <div
                    key={index}
                    className="grid grid-cols-1 md:grid-cols-[1fr_90px_140px_44px] gap-2 items-end p-3 bg-gray-50 rounded-lg border"
                  >
                    <div className="space-y-1">
                      <Label className="text-xs">Producto *</Label>
                      <Input
                        aria-label={`Producto ${index + 1}`}
                        value={item.product_name}
                        onChange={(event) =>
                          updateItem(index, "product_name", event.target.value)
                        }
                        disabled={!isEditable || priceLocked}
                      />
                    </div>
                    <div className="space-y-1">
                      <Label className="text-xs">Cant.</Label>
                      <Input
                        aria-label={`Cantidad ${index + 1}`}
                        type="number"
                        min="0.001"
                        step="0.001"
                        value={item.quantity}
                        onChange={(event) =>
                          updateItem(index, "quantity", event.target.value)
                        }
                        disabled={!isEditable || priceLocked}
                      />
                    </div>
                    <div className="space-y-1">
                      <Label className="text-xs">Precio</Label>
                      <Input
                        aria-label={`Precio unitario ${index + 1}`}
                        type="number"
                        min="0"
                        step="0.01"
                        value={item.unit_price}
                        onChange={(event) =>
                          updateItem(index, "unit_price", event.target.value)
                        }
                        disabled={!isEditable || priceLocked}
                      />
                    </div>
                    <Button
                      type="button"
                      variant="ghost"
                      size="icon"
                      aria-label={`Quitar producto ${index + 1}`}
                      onClick={() => removeItem(index)}
                      disabled={
                        !isEditable || priceLocked || items.length === 1
                      }
                    >
                      <Trash2 className="w-4 h-4 text-red-500" />
                    </Button>
                  </div>
                ))}
              </CardContent>
            </Card>
          </div>

          <div>
            <Card className="min-w-0 sticky top-6 shadow-lg border-blue-200 bg-white">
              <CardHeader className="bg-blue-50 border-b border-blue-100">
                <CardTitle className="text-lg text-blue-900">
                  Resumen Financiero
                </CardTitle>
              </CardHeader>
              <CardContent className="space-y-4">
                <div className="space-y-2">
                  <Label
                    htmlFor="edit-deliveryFee"
                    className="flex items-center gap-2"
                  >
                    <DollarSign className="w-4 h-4 text-gray-500" /> Costo de
                    envío
                  </Label>
                  <Input
                    id="edit-deliveryFee"
                    type="number"
                    min="0"
                    step="0.01"
                    value={deliveryFee}
                    onChange={(event) => setDeliveryFee(event.target.value)}
                    disabled={!isEditable || priceLocked}
                  />
                </div>
                <div className="space-y-2">
                  <Label htmlFor="edit-priority">Prioridad</Label>
                  <select
                    id="edit-priority"
                    value={priority}
                    onChange={(event) =>
                      setPriority(event.target.value as PriorityLevel)
                    }
                    disabled={!isEditable}
                    className="w-full h-10 rounded-md border border-input bg-background px-3 py-2 text-sm"
                  >
                    <option value="NORMAL">NORMAL</option>
                    <option value="ALTA">ALTA</option>
                    <option value="URGENTE">URGENTE</option>
                  </select>
                </div>
                <div className="bg-gray-50 border rounded-lg p-4 space-y-2">
                  <div className="flex justify-between text-sm">
                    <span>Subtotal</span>
                    <strong>
                      {exactMoneyLabel(
                        (priceLocked ? lockedPricing : preview)?.subtotal,
                      )}
                    </strong>
                  </div>
                  <div className="flex justify-between text-sm">
                    <span>Envío</span>
                    <strong>
                      {exactMoneyLabel(
                        (priceLocked ? lockedPricing : preview)?.delivery_fee,
                      )}
                    </strong>
                  </div>
                  <div className="flex justify-between text-lg font-bold border-t pt-2">
                    <span>Total</span>
                    <span className="break-all">
                      {exactMoneyLabel(
                        (priceLocked ? lockedPricing : preview)?.total,
                      )}
                    </span>
                  </div>
                </div>
              </CardContent>
              <CardFooter>
                <Button
                  type="submit"
                  className="w-full h-12 text-base font-bold bg-blue-600 hover:bg-blue-700"
                  disabled={!isEditable || saving || (!priceLocked && !preview)}
                >
                  {saving ? (
                    <Loader2 className="w-4 h-4 mr-2 animate-spin" />
                  ) : (
                    <Save className="w-4 h-4 mr-2" />
                  )}
                  Guardar Cambios
                </Button>
              </CardFooter>
            </Card>
          </div>
        </form>
      </div>
    </div>
  );
}

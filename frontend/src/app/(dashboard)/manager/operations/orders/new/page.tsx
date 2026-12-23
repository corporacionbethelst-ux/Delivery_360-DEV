"use client";

import { OrderCreationLocalCopy } from "@/components/orders/OrderCreationLocalCopy";
import { OrderCreationLookupFileExport } from "@/components/orders/OrderCreationLookupFiles";
import { OrderCreationReceiptExport } from "@/components/orders/OrderCreationReceiptExport";
import React, { useState, useMemo, useEffect } from "react";
import { useRouter } from "next/navigation";
import { OrderCreateInput, PriorityLevel } from "@/services/order.service";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardHeader,
  CardTitle,
  CardFooter,
} from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import {
  ArrowLeft,
  AlertCircle,
  Save,
  PlusCircle,
  Trash2,
  Loader2,
  Package,
  MapPin,
  UserRound,
  DollarSign,
} from "lucide-react";
import { exactMoneyLabel, priceOrder } from "@/lib/order-pricing";
import { ManagerPageBoundary } from "@/components/layout/ManagerPageBoundary";
import { useAuthStore } from "@/stores/authStore";
import { useOrderCreation } from "@/hooks/useOrderCreation";
import { OrderCreationReceiptLookup } from "@/components/orders/OrderCreationReceiptLookup";
import { DeliveryReadDialog } from "@/components/operations/DeliveryReadDialog";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogDescription,
  DialogFooter,
} from "@/components/ui/dialog";

interface OrderItemForm extends Record<string, unknown> {
  product_name: string;
  quantity: string;
  unit_price: string;
}

interface ValidationErrors {
  customerName?: string;
  deliveryAddress?: string;
  pickupAddress?: string;
  deliveryContact?: string;
  items?: string;
}

export default function NewOrderPage() {
  return (
    <ManagerPageBoundary
      scope="manager-order-create"
      roles={["GERENTE", "SUPERADMIN", "OPERADOR"]}
    >
      <NewOrderContainer />
    </ManagerPageBoundary>
  );
}
function NewOrderContainer() {
  const [revision, setRevision] = useState(0);
  return (
    <NewOrderForm
      key={revision}
      onReset={() => setRevision((value) => value + 1)}
    />
  );
}
function NewOrderForm({ onReset }: { onReset: () => void }) {
  const router = useRouter();
  const actionClass =
    "min-h-11 h-auto min-w-0 max-w-full whitespace-normal px-3 py-2";
  const user = useAuthStore().user!;
  const owner = user.id;
  const creation = useOrderCreation(owner);
  const [proposal, setProposal] = useState<OrderCreateInput | null>(null);
  const [closing, setClosing] = useState(false),
    [reviewed, setReviewed] = useState(false);
  const loading = creation.busy;

  // Control de validación visual
  const [touched, setTouched] = useState<Record<string, boolean>>({});
  const [validationErrors, setValidationErrors] = useState<ValidationErrors>(
    {},
  );

  // Datos del formulario
  const [customerName, setCustomerName] = useState("");
  const [customerPhone, setCustomerPhone] = useState("");
  const [customerEmail, setCustomerEmail] = useState("");

  const [pickupAddress, setPickupAddress] = useState("");
  const [pickupName, setPickupName] = useState("");
  const [deliveryAddress, setDeliveryAddress] = useState("");
  const [deliveryContact, setDeliveryContact] = useState("");
  const [deliveryReference, setDeliveryReference] = useState("");

  const [deliveryFee, setDeliveryFee] = useState("0.00");
  const [priority, setPriority] = useState<PriorityLevel>("NORMAL");
  const [notes, setNotes] = useState("");

  const [items, setItems] = useState<OrderItemForm[]>([
    { product_name: "", quantity: "1", unit_price: "0.00" },
  ]);

  const preview = useMemo(() => {
    try {
      return priceOrder(items, deliveryFee);
    } catch {
      return null;
    }
  }, [items, deliveryFee]);

  // Función pura de validación
  const validate = () => {
    const errors: ValidationErrors = {};

    if (!customerName.trim()) errors.customerName = "El nombre es obligatorio";
    if (!deliveryAddress.trim())
      errors.deliveryAddress = "La dirección de entrega es obligatoria";
    if (!pickupAddress.trim())
      errors.pickupAddress = "La dirección de recogida es obligatoria";
    if (!deliveryContact.trim())
      errors.deliveryContact = "El contacto es obligatorio";

    if (items.some((i) => !i.product_name.trim()) || !preview) {
      errors.items =
        "Revisa todos los productos, cantidades, precios y costo de envío.";
    }

    return errors;
  };

  // Efecto para recalcular errores cuando cambian los datos
  useEffect(() => {
    const errors = validate();
    setValidationErrors(errors);
  }, [
    customerName,
    deliveryAddress,
    pickupAddress,
    deliveryContact,
    items,
    deliveryFee,
  ]);

  // Verifica si hay errores en campos que el usuario ya tocó
  const hasVisibleErrors = Object.keys(validationErrors).some(
    (key) => touched[key],
  );
  const isFormValid = Object.keys(validationErrors).length === 0;

  // Manejador para marcar campo como tocado
  const handleBlur = (field: string) => {
    setTouched((prev) => ({ ...prev, [field]: true }));
  };

  // Manejadores de Items
  const addItem = () => {
    setTouched((prev) => ({ ...prev, items: true }));
    setItems((prev) => [
      ...prev,
      { product_name: "", quantity: "1", unit_price: "0.00" },
    ]);
  };

  const removeItem = (index: number) => {
    if (items.length === 1) {
      setItems([{ product_name: "", quantity: "1", unit_price: "0.00" }]);
      return;
    }
    setItems((prev) => prev.filter((_, i) => i !== index));
  };

  const updateItem = (
    index: number,
    field: keyof OrderItemForm,
    value: string,
  ) => {
    setTouched((prev) => ({ ...prev, items: true }));
    setItems((prev) => {
      const newItems = [...prev];
      newItems[index] = { ...newItems[index], [field]: value };
      return newItems;
    });
  };

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (creation.blocked || proposal) return;
    setTouched({
      customerName: true,
      deliveryAddress: true,
      pickupAddress: true,
      deliveryContact: true,
      items: true,
    });
    const errors = validate();
    if (Object.keys(errors).length > 0 || !preview) {
      creation.setMessage(
        "Revisa los campos obligatorios, las cantidades y los precios antes de preparar la orden.",
      );
      return;
    }
    const payload: OrderCreateInput = {
      customer_name: customerName.trim(),
      customer_phone: customerPhone.trim(),
      customer_email: customerEmail.trim() || undefined,
      pickup_address: pickupAddress.trim(),
      pickup_contact: pickupName.trim() || undefined,
      delivery_address: deliveryAddress.trim(),
      delivery_contact: deliveryContact.trim(),
      delivery_instructions: notes.trim() || undefined,
      delivery_reference: deliveryReference.trim() || undefined,
      currency: "USD",
      items: preview.items.map((item) => ({
        ...item,
        product_name: String(item.product_name).trim(),
        quantity: item.quantity!,
        unit_price: item.unit_price!,
      })),
      subtotal: preview.subtotal,
      delivery_fee: preview.delivery_fee,
      total: preview.total,
      declared_value: preview.total,
      priority: priority,
      sla_minutes: 60,
    };

    setProposal(payload);
  };

  // Helpers para clases condicionales
  const getInputClass = (fieldName: string) => {
    return touched[fieldName] &&
      validationErrors[fieldName as keyof ValidationErrors]
      ? "border-red-500 focus-visible:ring-red-500"
      : "";
  };

  const getErrorText = (fieldName: string) => {
    return touched[fieldName]
      ? validationErrors[fieldName as keyof ValidationErrors]
      : null;
  };

  const conservedIdentity = creation.pending.requestKey && !creation.pending.invalid && (
          <section aria-label="Identidad de creación conservada" className="space-y-2 rounded-2xl border border-blue-200 bg-gradient-to-br from-blue-50 via-white to-violet-50 p-4 shadow-sm">
            <Label htmlFor="order-conserved-creation-key">Clave de creación conservada</Label>
            <Input id="order-conserved-creation-key" readOnly value={creation.pending.requestKey} autoComplete="off" spellCheck={false} className="font-mono text-xs" />
            <p className="text-xs leading-relaxed text-slate-600">Conserva esta clave antes de cerrar la pestaña. Permite consultar la creación con tu cuenta original; no confirma que la orden se haya creado ni autoriza un reenvío.</p>
            {!creation.created && <OrderCreationLookupFileExport owner={owner} requestKey={creation.pending.requestKey} expectedRaw={creation.pending.raw} />}
            {!creation.created && <OrderCreationLocalCopy mode="save" owner={owner} requestKey={creation.pending.requestKey} expectedRaw={creation.pending.raw} />}
          </section>
        );

  return (
    <div className={`p-6 bg-gray-50 min-h-screen ${creation.created ? "pb-32" : ""}`}>
      <div className="max-w-4xl mx-auto space-y-6">
        {/* Header */}
        <div className="flex items-center gap-4 mb-6">
          <Button
            variant="outline"
            size="icon"
            onClick={() => router.back()}
            className="shrink-0 hover:bg-gray-200"
          >
            <ArrowLeft className="w-5 h-5" />
          </Button>
          <div>
            <h1 className="text-2xl font-bold text-gray-900 flex items-center gap-2">
              <Package className="w-6 h-6 text-blue-600" />
              Nueva Orden
            </h1>
            <p className="text-gray-500 text-sm">
              Registre un pedido manual en el sistema.
            </p>
          </div>
        </div>

        <OrderCreationReceiptLookup />
        {!creation.created && conservedIdentity}
        {creation.checking && (
          <p role="status">Verificando envíos anteriores en esta pestaña…</p>
        )}
        {creation.busy && (
          <p
            role="status"
            className="rounded-xl border border-blue-200 bg-blue-50 p-4 text-sm text-blue-900"
          >
            {creation.reading
              ? "Consultando comprobante, sin reenviar la orden…"
              : "Enviando solicitud de creación; espera el resultado…"}
          </p>
        )}
        {!creation.busy &&
          !creation.created &&
          (creation.pending.raw !== null || creation.pending.invalid) && (
            <section
              aria-label="Revisión de creación pendiente"
              className="rounded-2xl border border-amber-200 bg-gradient-to-br from-amber-50 via-white to-orange-50 p-5 space-y-3 shadow-sm"
            >
              <h2 className="font-semibold text-amber-950">
                Revisa el envío anterior antes de crear otra orden
              </h2>
              <p className="text-sm text-amber-900">
                Hay un recordatorio local pendiente o no verificable. La orden
                puede haberse creado. No se reenviará automáticamente.
              </p>
              <p className="text-sm text-slate-600">
                {creation.pending.requestKey
                  ? "Esta solicitud tiene una clave conservada. Consulta el comprobante de tu cuenta sin reenviar. Una ausencia no demuestra que la creación haya fallado."
                  : "Este recordatorio antiguo o no verificable no es un comprobante del servidor. Su código nunca se registró para recuperar este envío. Revisa con un responsable; una búsqueda no demuestra quién creó una orden."}
              </p>
              <div className="flex flex-wrap gap-2">
                {creation.pending.requestKey && !creation.pending.invalid && (
                  <Button
                    type="button"
                    className={actionClass}
                    disabled={creation.busy}
                    onClick={() => void creation.recover()}
                  >
                    Consultar comprobante
                  </Button>
                )}
                <Button
                  className={actionClass}
                  type="button"
                  onClick={() => router.push("/manager/operations/orders")}
                >
                  Revisar órdenes
                </Button>
                <Button
                  className={actionClass}
                  type="button"
                  variant="outline"
                  onClick={() => {
                    setReviewed(false);
                    setClosing(true);
                  }}
                >
                  Cerrar recordatorio tras revisar
                </Button>
              </div>
            </section>
          )}
        {creation.created && (
          <section
            aria-label="Creación confirmada de orden"
            className="rounded-2xl border border-emerald-200 bg-gradient-to-br from-emerald-50 via-white to-blue-50 p-5 space-y-3 shadow-sm"
          >
            <h2 className="font-semibold text-emerald-900">
              Creación comprobada · importes originales
            </h2>
            <p className="break-all text-sm">ID: {creation.created.order_id}</p>
            <p className="font-semibold">
              Precio original:{" "}
              {exactMoneyLabel(creation.created.pricing?.total)}
            </p>
            <p className="text-sm text-slate-600">
              El comprobante acredita la creación original, no un cobro ni el
              estado actual. La orden puede haber cambiado después; abre su
              detalle para consultar el estado vigente. Conservamos la clave en
              esta pestaña hasta que prepares otra orden.
            </p>
            <div className="flex flex-wrap gap-2">
              <Button
                className={actionClass}
                type="button"
                onClick={() =>
                  router.push(
                    user.role === "OPERADOR"
                      ? `/operator/orders/${encodeURIComponent(creation.created!.order_id)}`
                      : `/manager/operations/orders/${encodeURIComponent(creation.created!.order_id)}`,
                  )
                }
              >
                Ver orden creada
              </Button>
              <Button
                type="button"
                variant="outline"
                className={actionClass}
                onClick={() => {
                  if (creation.forget()) onReset();
                }}
              >
                Preparar otra orden
              </Button>
            </div>
            <OrderCreationReceiptExport receipt={creation.created} expected={{ actorId: owner, requestKey: creation.created.request_key, orderId: creation.created.order_id }} />
            <OrderCreationLocalCopy mode="remove" owner={owner} receipt={creation.created} />
            {conservedIdentity}
          </section>
        )}
        <form
          hidden={!!creation.created}
          onSubmit={handleSubmit}
          className="space-y-6"
          noValidate
          aria-label="Crear nueva orden"
        >
          <fieldset
            disabled={creation.blocked || proposal !== null}
            className="min-w-0 border-0 p-0"
          >
            <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
              {/* Columna Izquierda: Formularios */}
              <div className="lg:col-span-2 space-y-6">
                {/* Cliente */}
                <Card
                  className={
                    touched.customerName && validationErrors.customerName
                      ? "border-red-300 shadow-red-100"
                      : ""
                  }
                >
                  <CardHeader>
                    <CardTitle className="flex items-center gap-2 text-base">
                      <UserRound className="w-5 h-5 text-blue-600" /> Cliente
                    </CardTitle>
                  </CardHeader>
                  <CardContent className="space-y-4">
                    <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                      <div className="space-y-2">
                        <Label htmlFor="name">Nombre Completo *</Label>
                        <Input
                          id="name"
                          value={customerName}
                          onChange={(e) => setCustomerName(e.target.value)}
                          onBlur={() => handleBlur("customerName")}
                          className={getInputClass("customerName")}
                          placeholder="Ej: Juan Pérez"
                        />
                        {getErrorText("customerName") && (
                          <p className="text-xs text-red-500">
                            {getErrorText("customerName")}
                          </p>
                        )}
                      </div>
                      <div className="space-y-2">
                        <Label htmlFor="phone">Teléfono</Label>
                        <Input
                          id="phone"
                          value={customerPhone}
                          onChange={(e) => setCustomerPhone(e.target.value)}
                          placeholder="+58 412..."
                        />
                      </div>
                    </div>
                    <div className="space-y-2">
                      <Label htmlFor="email">Email</Label>
                      <Input
                        id="email"
                        type="email"
                        value={customerEmail}
                        onChange={(e) => setCustomerEmail(e.target.value)}
                        placeholder="cliente@email.com"
                      />
                    </div>
                    <div className="space-y-2">
                      <Label htmlFor="deliveryContact">
                        Quién recibe el pedido *
                      </Label>
                      <Input
                        id="deliveryContact"
                        value={deliveryContact}
                        onChange={(e) => setDeliveryContact(e.target.value)}
                        onBlur={() => handleBlur("deliveryContact")}
                        className={getInputClass("deliveryContact")}
                        placeholder="Nombre y teléfono"
                      />
                      {getErrorText("deliveryContact") && (
                        <p className="text-xs text-red-500">
                          {getErrorText("deliveryContact")}
                        </p>
                      )}
                    </div>
                  </CardContent>
                </Card>

                {/* Ubicaciones */}
                <Card>
                  <CardHeader>
                    <CardTitle className="flex items-center gap-2 text-base">
                      <MapPin className="w-5 h-5 text-indigo-600" /> Ubicaciones
                    </CardTitle>
                  </CardHeader>
                  <CardContent className="space-y-4">
                    <div
                      className={`space-y-2 p-4 rounded-lg border ${touched.pickupAddress && validationErrors.pickupAddress ? "bg-red-50 border-red-200" : "bg-orange-50 border-orange-100"}`}
                    >
                      <Label className="text-orange-900 font-semibold">
                        Dirección de Recogida *
                      </Label>
                      <Input
                        value={pickupAddress}
                        onChange={(e) => setPickupAddress(e.target.value)}
                        onBlur={() => handleBlur("pickupAddress")}
                        placeholder="Calle, Número, Local"
                        className={
                          touched.pickupAddress &&
                          validationErrors.pickupAddress
                            ? "border-red-500"
                            : ""
                        }
                      />
                      {getErrorText("pickupAddress") && (
                        <p className="text-xs text-red-500">
                          {getErrorText("pickupAddress")}
                        </p>
                      )}
                      <Input
                        value={pickupName}
                        onChange={(e) => setPickupName(e.target.value)}
                        placeholder="Nombre del establecimiento (Opcional)"
                        className="mt-2 bg-white"
                      />
                    </div>
                    <div
                      className={`space-y-2 p-4 rounded-lg border ${touched.deliveryAddress && validationErrors.deliveryAddress ? "bg-red-50 border-red-200" : "bg-blue-50 border-blue-100"}`}
                    >
                      <Label className="text-blue-900 font-semibold">
                        Dirección de Entrega *
                      </Label>
                      <Input
                        value={deliveryAddress}
                        onChange={(e) => setDeliveryAddress(e.target.value)}
                        onBlur={() => handleBlur("deliveryAddress")}
                        placeholder="Calle, Número, Apartamento"
                        className={
                          touched.deliveryAddress &&
                          validationErrors.deliveryAddress
                            ? "border-red-500"
                            : ""
                        }
                      />
                      {getErrorText("deliveryAddress") && (
                        <p className="text-xs text-red-500">
                          {getErrorText("deliveryAddress")}
                        </p>
                      )}
                      <Textarea
                        value={deliveryReference}
                        onChange={(e) => setDeliveryReference(e.target.value)}
                        placeholder="Referencias: Portón blanco, timbre 2B, etc."
                        className="mt-2 bg-white"
                        rows={2}
                      />
                    </div>
                  </CardContent>
                </Card>

                {/* Productos */}
                <Card
                  className={
                    touched.items && validationErrors.items
                      ? "border-red-300"
                      : ""
                  }
                >
                  <CardHeader className="flex flex-row items-center justify-between">
                    <CardTitle className="flex items-center gap-2 text-base">
                      <Package className="w-5 h-5 text-green-600" /> Productos
                    </CardTitle>
                    <Button
                      type="button"
                      variant="outline"
                      size="sm"
                      onClick={addItem}
                      className="text-xs h-8 hover:bg-green-50 hover:text-green-700 hover:border-green-200"
                    >
                      <PlusCircle className="w-3 h-3 mr-1" /> Agregar
                    </Button>
                  </CardHeader>
                  <CardContent className="space-y-3">
                    {items.map((item, index) => (
                      <div
                        key={index}
                        className="flex flex-col md:flex-row gap-2 items-end p-3 bg-gray-50 rounded-lg border border-gray-200 hover:border-blue-300 transition-colors"
                      >
                        <div className="flex-1 w-full space-y-1">
                          <Label className="text-xs text-gray-500">
                            Producto *
                          </Label>
                          <Input
                            value={item.product_name}
                            onChange={(e) =>
                              updateItem(index, "product_name", e.target.value)
                            }
                            placeholder="Nombre del producto"
                            className="bg-white"
                          />
                        </div>
                        <div className="w-full md:w-20 space-y-1">
                          <Label className="text-xs text-gray-500">Cant.</Label>
                          <Input
                            type="number"
                            min="0.001"
                            step="0.001"
                            value={item.quantity}
                            onChange={(e) =>
                              updateItem(index, "quantity", e.target.value)
                            }
                            className="bg-white text-center"
                          />
                        </div>
                        <div className="w-full md:w-28 space-y-1">
                          <Label className="text-xs text-gray-500">
                            Precio · USD
                          </Label>
                          <Input
                            type="number"
                            min="0"
                            step="0.01"
                            value={item.unit_price}
                            onChange={(e) =>
                              updateItem(index, "unit_price", e.target.value)
                            }
                            className="bg-white text-right"
                          />
                        </div>
                        <Button
                          type="button"
                          variant="ghost"
                          size="icon"
                          onClick={() => removeItem(index)}
                          className="text-red-500 hover:text-red-700 hover:bg-red-50 shrink-0 mb-[1px]"
                          disabled={items.length === 1}
                          title="Eliminar producto"
                        >
                          <Trash2 className="w-4 h-4" />
                        </Button>
                      </div>
                    ))}
                    {getErrorText("items") && (
                      <p className="text-sm text-red-500 font-medium mt-2 flex items-center gap-1">
                        <AlertCircle className="w-4 h-4" />{" "}
                        {getErrorText("items")}
                      </p>
                    )}
                  </CardContent>
                </Card>
              </div>

              {/* Columna Derecha: Resumen */}
              <div className="space-y-6">
                <Card className="shadow-lg border-blue-200 bg-white lg:sticky lg:top-6">
                  <CardHeader className="bg-blue-50 border-b border-blue-100">
                    <CardTitle className="text-lg text-blue-900">
                      Resumen Financiero · USD
                    </CardTitle>
                  </CardHeader>
                  <CardContent className="space-y-4 pt-4">
                    <p className="text-xs text-blue-800">
                      Precios en USD · redondeo por producto a dos decimales.
                    </p>
                    <div className="space-y-2">
                      <Label htmlFor="deliveryFee">Costo de Envío · USD</Label>
                      <div className="relative">
                        <DollarSign className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-gray-500" />
                        <Input
                          id="deliveryFee"
                          type="number"
                          min="0"
                          step="0.01"
                          value={deliveryFee}
                          onChange={(e) => setDeliveryFee(e.target.value)}
                          className="pl-8 font-medium"
                        />
                      </div>
                    </div>

                    <div className="pt-4 border-t space-y-2 bg-gray-50 p-3 rounded-md">
                      <div className="flex justify-between text-sm text-gray-600">
                        <span>Subtotal Productos</span>
                        <span className="font-medium">
                          {exactMoneyLabel(preview?.subtotal)}
                        </span>
                      </div>
                      <div className="flex justify-between text-sm text-gray-600">
                        <span>Envío</span>
                        <span className="font-medium">
                          {exactMoneyLabel(preview?.delivery_fee)}
                        </span>
                      </div>
                      <div className="flex justify-between text-xl font-bold text-gray-900 pt-2 border-t mt-2">
                        <span>Total a Pagar</span>
                        <span className="text-blue-700">
                          {exactMoneyLabel(preview?.total)}
                        </span>
                      </div>
                    </div>

                    <div className="space-y-2 pt-4 border-t">
                      <Label>Prioridad del Pedido</Label>
                      <div className="grid grid-cols-3 gap-2">
                        {(["NORMAL", "ALTA", "URGENTE"] as PriorityLevel[]).map(
                          (p) => (
                            <button
                              key={p}
                              type="button"
                              onClick={() => setPriority(p)}
                              className={`text-xs py-2 px-1 rounded border transition-all duration-200 font-medium ${
                                priority === p
                                  ? "bg-blue-600 text-white border-blue-600 shadow-md transform scale-105"
                                  : "bg-white text-gray-600 border-gray-200 hover:bg-gray-50 hover:border-gray-300"
                              }`}
                            >
                              {p === "NORMAL" && "📋 "}
                              {p === "ALTA" && "⚡ "}
                              {p === "URGENTE" && "🔥 "}
                              {p}
                            </button>
                          ),
                        )}
                      </div>
                    </div>

                    <div className="space-y-2">
                      <Label htmlFor="notes">Notas Internas</Label>
                      <Textarea
                        id="notes"
                        value={notes}
                        onChange={(e) => setNotes(e.target.value)}
                        placeholder="Instrucciones para el repartidor..."
                        rows={3}
                        className="text-xs resize-none"
                      />
                    </div>
                  </CardContent>
                  <CardFooter>
                    <Button
                      type="submit"
                      disabled={
                        creation.blocked || proposal !== null || !isFormValid
                      }
                      className="w-full h-12 text-base font-bold bg-blue-600 hover:bg-blue-700 shadow-md disabled:opacity-50 disabled:cursor-not-allowed transition-all"
                    >
                      {loading ? (
                        <>
                          <Loader2 className="mr-2 h-5 w-5 animate-spin" />{" "}
                          Procesando...
                        </>
                      ) : (
                        <>
                          <Save className="mr-2 h-5 w-5" /> Crear Orden
                        </>
                      )}
                    </Button>
                  </CardFooter>
                  {!isFormValid && !loading && (
                    <div className="px-4 pb-4 text-xs text-center text-gray-500">
                      Complete los campos obligatorios para habilitar el
                      guardado.
                    </div>
                  )}
                </Card>
              </div>
            </div>
          </fieldset>
        </form>
        <DeliveryReadDialog
          title="Revisa la creación de la orden"
          message={creation.message}
          close={() => creation.setMessage(null)}
        />
        <Dialog
          open={!!proposal}
          onOpenChange={(open) => {
            if (!open) setProposal(null);
          }}
        >
          <DialogContent className="max-h-[90dvh] w-[calc(100vw-2rem)] overflow-y-auto sm:max-w-lg">
            <DialogHeader>
              <DialogTitle>Confirmar nueva orden</DialogTitle>
              <DialogDescription>
                Revisa los datos antes del envío. Se solicitará crear una orden
                con el precio indicado en USD.
              </DialogDescription>
            </DialogHeader>
            {proposal && (
              <div className="space-y-3 rounded-xl border border-blue-100 bg-blue-50 p-4 text-sm break-words">
                <p>
                  <strong>Cliente:</strong> {proposal.customer_name}
                </p>
                <p>
                  <strong>Recogida:</strong> {proposal.pickup_address}
                </p>
                <p>
                  <strong>Destino:</strong> {proposal.delivery_address}
                </p>
                <p>
                  <strong>Contacto:</strong> {proposal.delivery_contact}
                </p>
                <ul className="space-y-1">
                  {proposal.items.map((item, index) => (
                    <li key={index}>
                      {item.product_name} · {String(item.quantity)} ×{" "}
                      {exactMoneyLabel(String(item.unit_price))}
                    </li>
                  ))}
                </ul>
                <p>
                  <strong>Envío:</strong>{" "}
                  {exactMoneyLabel(String(proposal.delivery_fee))}
                </p>
                <p className="text-lg font-bold text-blue-900">
                  Total: {exactMoneyLabel(String(proposal.total))}
                </p>
                <p className="text-xs text-slate-600">
                  Si la respuesta se pierde, revisa el resultado antes de
                  preparar otro envío. Una búsqueda en el catálogo no equivale a
                  un comprobante de creación.
                </p>
              </div>
            )}
            <DialogFooter>
              <Button variant="outline" onClick={() => setProposal(null)}>
                Volver al formulario
              </Button>
              <Button
                className={actionClass}
                disabled={creation.blocked}
                onClick={() => {
                  if (proposal) {
                    const payload = proposal;
                    setProposal(null);
                    void creation.create(payload);
                  }
                }}
              >
                Confirmar y crear orden
              </Button>
            </DialogFooter>
          </DialogContent>
        </Dialog>
        <Dialog
          open={closing}
          onOpenChange={(open) => {
            setClosing(open);
            if (!open) setReviewed(false);
          }}
        >
          <DialogContent className="max-h-[90dvh] w-[calc(100vw-2rem)] overflow-y-auto sm:max-w-lg">
            <DialogHeader>
              <DialogTitle>Cerrar recordatorio local</DialogTitle>
              <DialogDescription>
                Esto vacía el formulario y retira solo el recordatorio de esta
                pestaña. No cancela una orden ni confirma que el envío anterior
                haya fallado. Un nuevo envío podría crear otra orden.
              </DialogDescription>
            </DialogHeader>
            <label className="flex items-start gap-3 text-sm">
              <input
                className="mt-1 h-5 w-5 shrink-0"
                type="checkbox"
                checked={reviewed}
                onChange={(event) => setReviewed(event.target.checked)}
              />
              He revisado el resultado con un responsable y entiendo que cerrar
              el recordatorio no comprueba ni cancela la creación.
            </label>
            <DialogFooter>
              <Button variant="outline" onClick={() => setClosing(false)}>
                Conservar recordatorio
              </Button>
              <Button
                className={actionClass}
                disabled={!reviewed || creation.busy || creation.checking}
                onClick={() => {
                  if (reviewed && creation.forget()) onReset();
                }}
              >
                Cerrar recordatorio y vaciar formulario
              </Button>
            </DialogFooter>
          </DialogContent>
        </Dialog>
      </div>
    </div>
  );
}

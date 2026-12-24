"use client";

import Link from "next/link";
import React, { useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import {
  Card,
  CardContent,
  CardHeader,
  CardDescription,
  CardFooter,
} from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import {
  ArrowLeft,
  Save,
  Loader2,
  CheckCircle,
  Truck,
  ShieldCheck,
  StickyNote,
  ScanLine,
} from "lucide-react";
import { Textarea } from "@/components/ui/textarea";
import {
  vehicleService,
  type VehicleCreateInput,
} from "@/services/vehicle.service";
import { toast } from "@/lib/feedback";
import { cn } from "@/lib/utils";
import {
  OperationsHeader,
  SectionHeading,
  operationStyles,
} from "@/components/operations/OperationsUI";

import { ManagerPageBoundary } from "@/components/layout/ManagerPageBoundary";
import { capturePrivateTask } from "@/lib/private-task";
import { isVehiclePlateConflict } from "@/lib/vehicle-revision";
import {
  prepareVehicleCreate,
  readVehicleCreateAcknowledgement,
  type VehicleCreateDraft,
} from "@/lib/vehicle-create-outcome";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";

export default function NewVehiclePage() {
  return (
    <ManagerPageBoundary scope="vehicle-create">
      <VehicleCreator />
    </ManagerPageBoundary>
  );
}

function VehicleCreator() {
  const router = useRouter();
  const sending = useRef(false);
  const alive = useRef(false);
  const [uncertain, setUncertain] = useState(false);
  const [denied, setDenied] = useState(false);
  const [errorOpen, setErrorOpen] = useState(false);
  useEffect(() => {
    alive.current = true;
    return () => {
      alive.current = false;
    };
  }, []);
  const [loading, setLoading] = useState(false);
  const [success, setSuccess] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [formData, setFormData] = useState<VehicleCreateDraft>({
    plate: "",
    type: "",
    model: "",
    color: "",
    year: new Date().getFullYear().toString(),
    insurance_expiry: "",
    notes: "",
  });

  const blocked = loading || uncertain || success || denied;
  const handleChange = (field: keyof VehicleCreateDraft, value: string) => {
    if (sending.current || blocked) return;
    setFormData((prev) => ({ ...prev, [field]: value }));
    if (error) setError(null);
  };
  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (sending.current || blocked) return;
    let payload: VehicleCreateInput;
    try {
      payload = prepareVehicleCreate(formData);
    } catch (failure) {
      const message =
        failure instanceof Error
          ? failure.message
          : "Revisa los datos del vehículo.";
      setError(message);
      setErrorOpen(true);
      return;
    }
    sending.current = true;
    setLoading(true);
    setError(null);
    let task: ReturnType<typeof capturePrivateTask> | undefined;
    let mayRetry = false;
    try {
      task = capturePrivateTask();
      const response = await vehicleService.create(payload);
      task.assertCurrent();
      if (!alive.current) return;
      readVehicleCreateAcknowledgement(response, payload);
      setSuccess(true);
      toast.success("Vehículo registrado exitosamente");
    } catch (failure: unknown) {
      if (!alive.current || (task && !task.isCurrent())) return;
      const status =
        failure && typeof failure === "object" && "status" in failure
          ? failure.status
          : undefined;
      const plateConflict = status === 409 && isVehiclePlateConflict(failure);
      const rejected = plateConflict || status === 400 || status === 422;
      mayRetry = rejected;
      if (status === 401 || status === 403) {
        setDenied(true);
        setFormData({
          plate: "",
          type: "",
          model: "",
          color: "",
          year: "",
          notes: "",
          insurance_expiry: "",
        });
      }
      if (!rejected) setUncertain(true);
      setError(
        status === 401 || status === 403
          ? "Tu acceso no permite continuar. Los datos del formulario se retiraron."
          : plateConflict
            ? "La placa ya está registrada. Revisa el catálogo antes de usar otra."
            : rejected
              ? "Revisa los campos obligatorios, sus formatos y longitudes."
              : "No se pudo confirmar el registro. Revisa el catálogo antes de preparar otra acción.",
      );
      setErrorOpen(true);
    } finally {
      // Keep the immediate barrier after success or uncertainty, even before React commits.
      if (mayRetry) sending.current = false;
      if (alive.current) setLoading(false);
    }
  };
  const feedback = (
    <Dialog open={errorOpen} onOpenChange={setErrorOpen}>
      <DialogContent className="flex max-h-[90dvh] w-[calc(100vw-2rem)] flex-col overflow-hidden rounded-2xl border-amber-200 sm:max-w-[460px]">
        <DialogHeader className="shrink-0">
          <div className="mb-2 flex h-12 w-12 items-center justify-center rounded-2xl bg-amber-50 text-amber-700">
            <ShieldCheck aria-hidden="true" className="h-6 w-6" />
          </div>
          <DialogTitle>
            {uncertain
              ? "Revisar resultado del registro"
              : "Revisar datos del vehículo"}
          </DialogTitle>
          <DialogDescription>{error}</DialogDescription>
        </DialogHeader>
        {uncertain && !denied && (
          <div className="min-h-0 overflow-y-auto rounded-xl border border-blue-100 bg-gradient-to-br from-blue-50 to-cyan-50 p-4 text-sm leading-relaxed text-blue-950">
            El envío no se repetirá desde este formulario. Busca la placa{" "}
            <strong className="break-all">{formData.plate}</strong> en el
            catálogo. Encontrarla no confirma que este envío la haya creado. La
            revisión es manual; salir descarta este borrador.
          </div>
        )}
        <DialogFooter className="shrink-0 flex-col gap-2 sm:flex-col sm:space-x-0">
          {uncertain && !denied && (
            <Button
              className="w-full"
              onClick={() => router.push("/manager/fleet/vehicles")}
            >
              Ir al catálogo
            </Button>
          )}
          <Button
            className="w-full"
            variant="outline"
            onClick={() => setErrorOpen(false)}
          >
            Entendido
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
  if (denied)
    return (
      <div className="p-6">
        <p role="status">El acceso al registro de vehículos fue retirado.</p>
        <Button onClick={() => router.replace("/login")}>Revisar acceso</Button>
        {feedback}
      </div>
    );

  if (success) {
    return (
      <div className="p-6 max-w-2xl mx-auto flex items-center justify-center min-h-[60vh]">
        <Link href="/manager/fleet/vehicles/registration" className={operationStyles.link}>Usar registro con comprobante recuperable</Link>
      <Card className="bg-green-50 border-green-200 shadow-lg w-full">
          <CardContent className="py-12 flex flex-col items-center text-center">
            <div className="w-20 h-20 bg-green-100 rounded-full flex items-center justify-center mb-4">
              <CheckCircle className="w-10 h-10 text-green-600" />
            </div>
            <h2 className="text-2xl font-bold text-green-800">
              ¡Vehículo Registrado!
            </h2>
            <p className="text-green-700 mt-2 max-w-md">
              El servidor confirmó los datos enviados. Puedes volver al catálogo
              cuando termines de revisar.
            </p>
            <Button
              className="mt-6"
              onClick={() => router.push("/manager/fleet/vehicles")}
            >
              Volver al catálogo
            </Button>
          </CardContent>
        </Card>
      </div>
    );
  }

  return (
    <div className={cn(operationStyles.page, "max-w-3xl")}>
      <OperationsHeader
        icon={Truck}
        eyebrow="Flota · Registro"
        title="Registrar Nuevo Vehículo"
        description="Ingresa los datos para añadirlo a la flota operativa"
        actions={
          <Button
            type="button"
            variant="outline"
            className={operationStyles.button}
            onClick={() => router.back()}
            disabled={loading}
          >
            <ArrowLeft aria-hidden="true" className="h-4 w-4" />
            Volver
          </Button>
        }
      />

      {feedback}
      {uncertain && (
        <div
          className="rounded-2xl border border-amber-200 bg-amber-50 p-5 text-amber-950"
          role="status"
        >
          <h2 className="font-semibold">Registro sin confirmar</h2>
          <p className="mt-2 text-sm">
            El borrador continúa bloqueado para evitar otro envío. Revisa el
            catálogo manualmente; salir descarta los datos del formulario.
          </p>
          <Button
            className="mt-3"
            variant="outline"
            onClick={() => setErrorOpen(true)}
          >
            Revisar resultado
          </Button>
        </div>
      )}
      <Card className={`${operationStyles.panel} overflow-hidden`}>
        <CardHeader className="border-b border-blue-100 bg-blue-50/60">
          <SectionHeading icon={ScanLine} title="Información del Vehículo" />
          <CardDescription className="text-slate-500">
            Los campos marcados con * son obligatorios.
          </CardDescription>
        </CardHeader>

        <form onSubmit={handleSubmit}>
          <CardContent className="p-6 space-y-6">
            {/* Sección 1: Identificación Básica */}
            <div className="grid grid-cols-1 gap-5 md:grid-cols-2">
              <div className="space-y-2">
                <Label
                  htmlFor="plate"
                  className="text-sm font-medium text-slate-700"
                >
                  Placa / Patente *
                </Label>
                <Input
                  id="plate"
                  value={formData.plate}
                  onChange={(e) =>
                    handleChange(
                      "plate",
                      e.target.value.toUpperCase().replace(/\s/g, ""),
                    )
                  }
                  placeholder="ABC-123"
                  className={`${operationStyles.field} uppercase font-mono tracking-wide`}
                  disabled={blocked}
                />
              </div>
              <div className="space-y-2">
                <Label
                  htmlFor="type"
                  className="text-sm font-medium text-slate-700"
                >
                  Tipo de Vehículo *
                </Label>
                <Select
                  value={formData.type}
                  onValueChange={(val) => handleChange("type", val)}
                  disabled={blocked}
                >
                  <SelectTrigger id="type" className={operationStyles.field}>
                    <SelectValue placeholder="Seleccionar tipo" />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value="MOTO">🏍️ Motocicleta</SelectItem>
                    <SelectItem value="BICICLETA">🚲 Bicicleta</SelectItem>
                    <SelectItem value="AUTO">🚗 Automóvil</SelectItem>
                    <SelectItem value="FURGONETA">🚚 Furgoneta</SelectItem>
                  </SelectContent>
                </Select>
              </div>
              <div className="space-y-2">
                <Label
                  htmlFor="model"
                  className="text-sm font-medium text-slate-700"
                >
                  Modelo *
                </Label>
                <Input
                  id="model"
                  value={formData.model}
                  onChange={(e) => handleChange("model", e.target.value)}
                  placeholder="Ej: Yamaha MT-03"
                  disabled={blocked}
                  className={operationStyles.field}
                />
              </div>
              <div className="space-y-2">
                <Label
                  htmlFor="color"
                  className="text-sm font-medium text-slate-700"
                >
                  Color *
                </Label>
                <Input
                  id="color"
                  value={formData.color}
                  onChange={(e) => handleChange("color", e.target.value)}
                  placeholder="Ej: Azul Noche"
                  disabled={blocked}
                  className={operationStyles.field}
                />
              </div>
              <div className="space-y-2">
                <Label
                  htmlFor="year"
                  className="text-sm font-medium text-slate-700"
                >
                  Año *
                </Label>
                <Input
                  id="year"
                  type="number"
                  value={formData.year}
                  onChange={(e) => handleChange("year", e.target.value)}
                  min="1900"
                  max={new Date().getFullYear() + 1}
                  disabled={blocked}
                  className={operationStyles.field}
                />
              </div>
              <div className="space-y-3 rounded-xl border border-amber-200 bg-amber-50/60 p-4 md:col-span-2">
                <SectionHeading
                  icon={ShieldCheck}
                  title="Seguro del vehículo"
                  tone="amber"
                  description="Registra la fecha de vencimiento cuando esté disponible."
                />
                <Label
                  htmlFor="insurance"
                  className="text-sm font-medium text-slate-700"
                >
                  Vencimiento del Seguro
                </Label>
                <Input
                  id="insurance"
                  type="date"
                  value={formData.insurance_expiry}
                  onChange={(e) =>
                    handleChange("insurance_expiry", e.target.value)
                  }
                  disabled={blocked}
                  className={`${operationStyles.field} [&::-webkit-calendar-picker-indicator]:opacity-70 [&::-webkit-calendar-picker-indicator]:hover:opacity-100`}
                />
              </div>
            </div>

            {/* Separador */}
            <div className="relative py-2">
              <div className="absolute inset-0 flex items-center">
                <span className="w-full border-t border-slate-200" />
              </div>
            </div>

            {/* Sección 2: Notas */}
            <div className="space-y-3 rounded-xl border border-violet-200 bg-violet-50/50 p-4">
              <SectionHeading
                icon={StickyNote}
                title="Observaciones"
                tone="violet"
              />
              <Label
                htmlFor="notes"
                className="text-sm font-medium text-slate-700"
              >
                Notas Adicionales
              </Label>
              <Textarea
                id="notes"
                value={formData.notes}
                onChange={(e) => handleChange("notes", e.target.value)}
                placeholder="Detalles adicionales sobre el vehículo, accesorios especiales, etc..."
                rows={3}
                disabled={blocked}
                className={`${operationStyles.field} resize-none`}
              />
            </div>
          </CardContent>

          <CardFooter className="flex flex-wrap justify-end gap-3 border-t border-slate-100 bg-slate-50 p-5">
            <Button
              type="button"
              variant="outline"
              onClick={() => router.back()}
              disabled={blocked}
              className={operationStyles.button}
            >
              Cancelar
            </Button>
            <Button
              type="submit"
              disabled={blocked}
              className={operationStyles.primaryButton}
            >
              {loading ? (
                <>
                  <Loader2 className="w-4 h-4 mr-2 animate-spin motion-reduce:animate-none" />{" "}
                  Guardando...
                </>
              ) : (
                <>
                  <Save className="w-4 h-4 mr-2" /> Guardar Vehículo
                </>
              )}
            </Button>
          </CardFooter>
        </form>
      </Card>
    </div>
  );
}

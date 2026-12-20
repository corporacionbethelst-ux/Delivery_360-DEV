"use client";
import { useEffect, useRef, useState, useSyncExternalStore } from "react";
import { useRouter } from "next/navigation";
import { Plus, Loader2, CheckCircle, ShieldAlert } from "lucide-react";
import { useAuthStore } from "@/stores/authStore";
import {
  getCredentialGeneration,
  onCredentialsChanged,
} from "@/lib/auth-session";
import { capturePrivateTask } from "@/lib/private-task";
import { zoneService } from "@/services/zone.service";
import { toast } from "@/lib/feedback";
import {
  emptyZoneCreateDraft,
  prepareZoneCreate,
  readZoneCreateAcknowledgement,
  ZONE_COLOR_OPTIONS,
  type ZoneCreateDraft,
  type ZoneCreateMetadata,
  type ZoneCreationRecord,
} from "@/lib/zone-create-outcome";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Switch } from "@/components/ui/switch";
import { operationStyles } from "@/components/operations/OperationsUI";

export type ZoneCreatePhase =
  | "editing"
  | "sending"
  | "uncertain"
  | "confirmed"
  | "denied";
interface Props {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onPhaseChange: (phase: ZoneCreatePhase) => void;
  onRefresh: () => Promise<boolean>;
}
export function ZoneCreateDialog(props: Props) {
  const { user, isAuthenticated } = useAuthStore();
  const generation = useSyncExternalStore(
    onCredentialsChanged,
    getCredentialGeneration,
    () => 0,
  );
  if (
    !isAuthenticated ||
    !user ||
    !["SUPERADMIN", "GERENTE"].includes(user.role)
  )
    return null;
  return (
    <Creator
      key={JSON.stringify([user.id, user.role, generation])}
      {...props}
    />
  );
}
function Creator({ open, onOpenChange, onPhaseChange, onRefresh }: Props) {
  const router = useRouter();
  const alive = useRef(false),
    phaseRef = useRef<ZoneCreatePhase>("editing"),
    refreshLock = useRef(false);
  const [phase, setPhase] = useState<ZoneCreatePhase>("editing");
  const [draft, setDraft] = useState(emptyZoneCreateDraft);
  const [submitted, setSubmitted] = useState<ZoneCreateMetadata | null>(null);
  const [result, setResult] = useState<ZoneCreationRecord | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [refreshing, setRefreshing] = useState(false),
    [readNotice, setReadNotice] = useState<string | null>(null);
  const body = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (body.current) body.current.scrollTop = 0;
  }, [phase, error, readNotice]);
  const notify = useRef(onPhaseChange);
  notify.current = onPhaseChange;
  useEffect(() => {
    alive.current = true;
    notify.current("editing");
    return () => {
      alive.current = false;
    };
  }, []);
  const transition = (value: ZoneCreatePhase) => {
    phaseRef.current = value;
    setPhase(value);
    notify.current(value);
  };
  const change = <K extends keyof ZoneCreateDraft>(
    key: K,
    value: ZoneCreateDraft[K],
  ) => {
    if (phaseRef.current !== "editing") return;
    setDraft((previous) => ({ ...previous, [key]: value }));
    setError(null);
  };
  const submit = async () => {
    if (phaseRef.current !== "editing") return;
    let payload: ZoneCreateMetadata;
    try {
      payload = prepareZoneCreate(draft);
    } catch (failure) {
      setError(
        failure instanceof Error
          ? failure.message
          : "Revisa los datos de la zona.",
      );
      return;
    }
    transition("sending");
    setError(null);
    setReadNotice(null);
    setSubmitted(payload);
    setDraft((previous) => ({
      ...previous,
      name: payload.name,
      code: payload.code,
      color: payload.color_hex,
    }));
    let task: ReturnType<typeof capturePrivateTask> | undefined;
    try {
      task = capturePrivateTask();
      const response = await zoneService.create(payload);
      task.assertCurrent();
      if (!alive.current) return;
      const record = readZoneCreateAcknowledgement(response, payload);
      setResult(record);
      transition("confirmed");
      toast.success("Zona registrada correctamente.");
    } catch (failure: unknown) {
      if (!alive.current || (task && !task.isCurrent())) return;
      const status =
        failure && typeof failure === "object" && "status" in failure
          ? failure.status
          : undefined;
      if (status === 401 || status === 403) {
        setDraft(emptyZoneCreateDraft());
        setSubmitted(null);
        setResult(null);
        transition("denied");
        setError(
          "Tu acceso no permite continuar. Los datos del formulario se retiraron.",
        );
      } else if (status === 400 || status === 422) {
        transition("editing");
        setError(
          "Revisa nombre, código, tiempo y color. El código puede estar registrado; compruébalo en el catálogo.",
        );
      } else {
        transition("uncertain");
        setError(
          "No se pudo confirmar el registro. Revisa el catálogo antes de preparar otra acción.",
        );
      }
    }
  };
  const refresh = async () => {
    if (refreshLock.current || phaseRef.current !== "confirmed") return;
    refreshLock.current = true;
    setRefreshing(true);
    setReadNotice(null);
    let task: ReturnType<typeof capturePrivateTask> | undefined;
    try {
      task = capturePrivateTask();
      const ok = await onRefresh();
      task.assertCurrent();
      if (alive.current)
        setReadNotice(
          ok
            ? "Catálogo actualizado. El estado consultado puede haber cambiado después del registro."
            : "No se pudo actualizar el catálogo. El registro continúa confirmado; puedes volver a consultar sin repetirlo.",
        );
    } catch {
      if (alive.current && (!task || task.isCurrent()))
        setReadNotice(
          "No se pudo actualizar el catálogo. El registro continúa confirmado; puedes volver a consultar sin repetirlo.",
        );
    } finally {
      refreshLock.current = false;
      if (alive.current) setRefreshing(false);
    }
  };
  const blocked = phase !== "editing";
  return (
    <Dialog
      open={open}
      onOpenChange={(value) => {
        if (phaseRef.current !== "sending" && !refreshLock.current)
          onOpenChange(value);
      }}
    >
      <DialogContent className="flex max-h-[90dvh] w-[calc(100vw-2rem)] flex-col overflow-hidden rounded-2xl border-violet-200 transition-none sm:max-w-[500px]">
        <DialogHeader className="shrink-0">
          <div
            className={`mb-2 flex h-11 w-11 items-center justify-center rounded-2xl ${phase === "confirmed" ? "bg-emerald-50 text-emerald-700" : phase === "uncertain" || phase === "denied" ? "bg-amber-50 text-amber-700" : "bg-violet-50 text-violet-700"}`}
          >
            {phase === "confirmed" ? (
              <CheckCircle aria-hidden="true" />
            ) : phase === "uncertain" || phase === "denied" ? (
              <ShieldAlert aria-hidden="true" />
            ) : (
              <Plus aria-hidden="true" />
            )}
          </div>
          <DialogTitle>
            {phase === "confirmed"
              ? "Zona registrada"
              : phase === "uncertain"
                ? "Revisar resultado del registro"
                : phase === "denied"
                  ? "Revisar acceso"
                  : "Crear Nueva Zona"}
          </DialogTitle>
          <DialogDescription>
            {phase === "confirmed"
              ? "El servidor confirmó los datos enviados. La actualización del catálogo es una consulta independiente."
              : "Define los parámetros básicos para una nueva área de reparto."}
          </DialogDescription>
        </DialogHeader>
        <div ref={body} className="min-h-0 space-y-4 overflow-y-auto py-1">
          {error && (
            <p
              role="alert"
              className="rounded-xl border border-amber-200 bg-amber-50 p-3 text-sm text-amber-950"
            >
              {error}
            </p>
          )}
          {readNotice && (
            <p
              role="status"
              className="rounded-xl border border-blue-100 bg-blue-50 p-3 text-sm text-blue-950"
            >
              {readNotice}
            </p>
          )}
          {phase === "uncertain" && (
            <div className="rounded-xl border border-blue-100 bg-gradient-to-br from-blue-50 to-cyan-50 p-4 text-sm leading-relaxed text-blue-950">
              No se repetirá el registro desde este formulario. Busca el código{" "}
              <strong className="break-all">{submitted?.code}</strong> en el
              catálogo. Cierra este diálogo y pulsa Actualizar; la búsqueda
              local abarca hasta 100 zonas cargadas. Encontrarlo no confirma
              quién lo creó; no encontrarlo en una consulta tampoco prueba que
              el registro fallara. Salir de la página descarta el borrador y su
              bloqueo.
            </div>
          )}
          {phase === "confirmed" && result && (
            <div className="rounded-xl border border-emerald-200 bg-gradient-to-br from-emerald-50 to-cyan-50 p-4 text-emerald-950">
              <p className="break-words font-semibold">{result.name}</p>
              <p className="break-all font-mono text-sm">
                Código: {result.code}
              </p>
              <p className="mt-2 text-sm">
                Tiempo estimado: {result.estimated_time_min} minutos
              </p>
            </div>
          )}
          {(phase === "editing" || phase === "sending") && (
            <>
              <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                <div className="space-y-2">
                  <Label htmlFor="zone-create-name">Nombre *</Label>
                  <Input
                    id="zone-create-name"
                    value={draft.name}
                    disabled={blocked}
                    onChange={(e) => change("name", e.target.value)}
                    placeholder="Ej: Este Urbano"
                    maxLength={100}
                    className={operationStyles.field}
                  />
                </div>
                <div className="space-y-2">
                  <Label htmlFor="zone-create-code">Código *</Label>
                  <Input
                    id="zone-create-code"
                    value={draft.code}
                    disabled={blocked}
                    onChange={(e) =>
                      change("code", e.target.value.toUpperCase())
                    }
                    placeholder="EJ: EST"
                    maxLength={20}
                    className={`${operationStyles.field} uppercase font-mono`}
                  />
                </div>
              </div>
              <div className="space-y-2 rounded-xl border border-blue-100 bg-blue-50/60 p-3">
                <Label htmlFor="zone-create-minutes">
                  Tiempo estimado (minutos)
                </Label>
                <Input
                  id="zone-create-minutes"
                  type="number"
                  min={1}
                  max={240}
                  step={1}
                  value={draft.estimatedMinutes}
                  disabled={blocked}
                  onChange={(e) => change("estimatedMinutes", e.target.value)}
                  className={operationStyles.field}
                />
              </div>
              <div className="flex items-center justify-between rounded-xl border border-violet-100 bg-violet-50/60 p-3">
                <div>
                  <Label htmlFor="zone-create-priority">Zona Prioritaria</Label>
                  <p className="text-xs text-slate-600">
                    Asignación preferente de riders.
                  </p>
                </div>
                <Switch
                  id="zone-create-priority"
                  checked={draft.priority}
                  disabled={blocked}
                  onCheckedChange={(value) => change("priority", value)}
                />
              </div>
              <div className="space-y-2">
                <p
                  id="zone-create-color-label"
                  className="text-sm font-semibold"
                >
                  Color Identificativo
                </p>
                <div
                  role="group"
                  aria-labelledby="zone-create-color-label"
                  className="flex flex-wrap gap-2"
                >
                  {ZONE_COLOR_OPTIONS.map((color) => (
                    <button
                      key={color.hex}
                      type="button"
                      aria-label={`Color ${color.label}`}
                      aria-pressed={draft.color === color.hex}
                      disabled={blocked}
                      onClick={() => change("color", color.hex)}
                      className={`h-8 w-8 rounded-full ${color.className} focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-violet-700 focus-visible:ring-offset-2 ${draft.color === color.hex ? "ring-2 ring-gray-900 ring-offset-2" : "hover:scale-105"}`}
                    />
                  ))}
                </div>
              </div>
            </>
          )}
          {phase !== "denied" && (
            <p className="rounded-xl bg-emerald-50 p-3 text-sm text-emerald-900">
              Después de crear la zona, configura sus tarifas USD desde su
              ficha. No se asignan importes ni moneda automáticamente.
            </p>
          )}
        </div>
        <DialogFooter
          data-zone-create-actions
          className="shrink-0 flex-col gap-2 sm:flex-col sm:space-x-0"
        >
          {phase === "confirmed" && result ? (
            <>
              <Button
                disabled={refreshing}
                className="w-full"
                onClick={() =>
                  router.push(
                    `/manager/fleet/zones/${encodeURIComponent(result.id)}`,
                  )
                }
              >
                Ver ficha de la zona
              </Button>
              <Button
                disabled={refreshing}
                className="w-full"
                variant="outline"
                onClick={refresh}
              >
                {refreshing ? "Consultando catálogo..." : "Actualizar catálogo"}
              </Button>
              <Button
                disabled={refreshing}
                className="w-full"
                variant="outline"
                onClick={() => {
                  if (phaseRef.current !== "confirmed" || refreshLock.current)
                    return;
                  setDraft(emptyZoneCreateDraft());
                  setSubmitted(null);
                  setResult(null);
                  setError(null);
                  setReadNotice(null);
                  transition("editing");
                }}
              >
                Preparar otra zona
              </Button>
            </>
          ) : phase === "uncertain" ? (
            <Button className="w-full" onClick={() => onOpenChange(false)}>
              Revisar catálogo manualmente
            </Button>
          ) : phase !== "denied" ? (
            <Button className="w-full" disabled={blocked} onClick={submit}>
              {phase === "sending" ? (
                <>
                  <Loader2
                    aria-hidden="true"
                    className="mr-2 h-4 w-4 animate-spin motion-reduce:animate-none"
                  />
                  Guardando...
                </>
              ) : (
                "Crear Zona"
              )}
            </Button>
          ) : null}
          <Button
            variant="outline"
            className="w-full"
            disabled={phase === "sending" || refreshing}
            onClick={() => onOpenChange(false)}
          >
            {phase === "editing" || phase === "sending"
              ? "Cancelar"
              : "Entendido"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

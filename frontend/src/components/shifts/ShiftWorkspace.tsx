"use client";
import {
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
  useSyncExternalStore,
} from "react";
import Link from "next/link";
import { ShiftCreationNotice, useShiftCreationNotice } from "@/components/shifts/ShiftCreationNotice";
import {
  CalendarClock,
  RefreshCw,
  Plus,
  ArrowLeft,
  ShieldCheck,
} from "lucide-react";
import { useAuthStore } from "@/stores/authStore";
import {
  getCredentialGeneration,
  onCredentialsChanged,
} from "@/lib/auth-session";
import { capturePrivateTask } from "@/lib/private-task";
import { shiftWorkflow } from "@/services/shift-workflow.service";
import { riderService } from "@/services/rider.service";
import {
  SHIFT_STATES,
  shiftDate,
  shiftPlan,
  shiftActions,
  readShiftIntent,
  rawShiftIntent,
  saveShiftIntent,
  clearShiftIntent,
  type ShiftRecord,
  type ShiftState,
  type ShiftPlan,
  type ShiftIntent,
  type ShiftAction,
} from "@/lib/shift-workflow";
import { toast } from "@/lib/feedback";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Badge } from "@/components/ui/badge";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogDescription,
  DialogFooter,
} from "@/components/ui/dialog";

type Scope = {
  generation: number;
  revision: number;
  userId: string;
  role: string;
};
const ROLES = ["SUPERADMIN", "GERENTE", "OPERADOR"];
const LABELS: Record<ShiftAction, string> = {
  start: "Iniciar turno",
  end: "Finalizar turno",
  cancel: "Cancelar turno",
};
const denied = (e: unknown) => {
  const v = e as { status?: number; response?: { status?: number } } | null;
  return [401, 403].includes(v?.status ?? v?.response?.status ?? 0);
};
function useGuard(scope: Scope) {
  const alive = useRef(false);
  useEffect(() => {
    alive.current = true;
    return () => {
      alive.current = false;
    };
  }, []);
  return useCallback(() => {
    const s = useAuthStore.getState();
    try {
      return (
        alive.current &&
        s.isAuthenticated &&
        s.user?.is_active === true &&
        s.user.id === scope.userId &&
        s.user.role === scope.role &&
        s.sessionRevision === scope.revision &&
        capturePrivateTask().generation === scope.generation
      );
    } catch {
      return false;
    }
  }, [scope]);
}
function useRead<T>(
  current: () => boolean,
  reader: () => Promise<T>,
  key: string,
) {
  const [state, set] = useState<{
    key: string;
    data: T | null;
    loading: boolean;
    error: string | null;
    denied: boolean;
  }>({ key, data: null, loading: true, error: null, denied: false });
  const active = useRef(key);
  active.current = key;
  const sequence = useRef(0);
  const fail = useCallback(
    (error: unknown) => {
      if (current() && active.current === key)
        set((s) => ({
          ...s,
          key,
          data: denied(error) ? null : s.data,
          loading: false,
          denied: denied(error) || s.denied,
          error: denied(error)
            ? "Acceso no confirmado. Consulta tu sesión y permisos."
            : "No se pudo completar la consulta. Se conserva la última lectura disponible.",
        }));
    },
    [current, key],
  );
  const load = useCallback(async () => {
    if (!current()) return null;
    const request = ++sequence.current;
    set((s) => ({
      key,
      data: s.key === key ? s.data : null,
      loading: true,
      error: null,
      denied: s.key === key && s.denied,
    }));
    try {
      const value = await reader();
      if (!current() || active.current !== key || request !== sequence.current)
        return null;
      set({ key, data: value, loading: false, error: null, denied: false });
      return value;
    } catch (e) {
      if (request === sequence.current) fail(e);
      return null;
    }
  }, [current, reader, key, fail]);
  useEffect(() => {
    void load();
  }, [load]);
  const accept = useCallback(
    (value: T) => {
      if (current() && active.current === key)
        set({ key, data: value, loading: false, error: null, denied: false });
    },
    [current, key],
  );
  return {
    ...(state.key === key
      ? state
      : { data: null, loading: true, error: null, denied: false }),
    load,
    accept,
    fail,
  };
}
function PanelDialog({
  title,
  text,
  close,
  confirm,
  label = "Consultar de nuevo",
  busy = false,
}: {
  title: string;
  text: string;
  close: () => void;
  confirm?: () => void;
  label?: string;
  busy?: boolean;
}) {
  return (
    <Dialog
      open
      onOpenChange={(open) => {
        if (!open && !busy) close();
      }}
    >
      <DialogContent className="z-[1000000000] max-h-[90dvh] w-[calc(100vw-2rem)] overflow-y-auto sm:max-w-lg">
        <DialogHeader>
          <DialogTitle>{title}</DialogTitle>
          <DialogDescription className="whitespace-pre-line break-words">
            {text}
          </DialogDescription>
        </DialogHeader>
        <DialogFooter className="gap-2">
          <Button variant="outline" className="h-auto min-h-11 whitespace-normal" disabled={busy} onClick={close}>
            Cerrar
          </Button>
          {confirm && (
            <Button className="h-auto min-h-11 whitespace-normal" disabled={busy} onClick={confirm}>
              {label}
            </Button>
          )}
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
function Header({
  title,
  children,
}: {
  title: string;
  children?: React.ReactNode;
}) {
  return (
    <header className="rounded-2xl border border-violet-100 bg-gradient-to-br from-violet-50 via-indigo-50 to-sky-50 p-5 shadow-sm sm:p-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="flex min-w-0 items-start gap-3">
          <span className="rounded-2xl bg-violet-600 p-3 text-white">
            <CalendarClock aria-hidden="true" className="h-6 w-6" />
          </span>
          <div>
            <p className="text-xs font-medium uppercase tracking-wide text-violet-700">
              Coordinación de personal
            </p>
            <h1 className="break-words text-2xl font-semibold text-slate-900">
              {title}
            </h1>
          </div>
        </div>
        {children}
      </div>
      <p className="mt-4 text-sm text-slate-600">
        Horarios y asistencia informados por el servidor. Fechas en Venezuela,
        America/Caracas (UTC−04:00).
      </p>
    </header>
  );
}
function Back() {
  return (
    <Link
      className="inline-flex min-h-10 items-center gap-2 text-sm font-medium text-indigo-700"
      href="/operator/shifts"
    >
      <ArrowLeft aria-hidden="true" className="h-4 w-4" />
      Volver a turnos
    </Link>
  );
}
function Status({ value }: { value: ShiftState }) {
  return (
    <Badge
      variant="outline"
      className={
        value === "ACTIVO"
          ? "border-emerald-200 bg-emerald-50 text-emerald-800"
          : value === "CANCELADO"
            ? "border-rose-200 bg-rose-50 text-rose-800"
            : "border-indigo-200 bg-indigo-50 text-indigo-800"
      }
    >
      {value}
    </Badge>
  );
}
function RecordView({ row }: { row: ShiftRecord }) {
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-3">
        <h2 className="break-words text-lg font-semibold">
          {row.rider_name || "Repartidor sin nombre informado"}
        </h2>
        <Status value={row.status} />
      </div>
      <p className="break-all text-xs text-slate-500">Turno: {row.id}</p>
      <p className="break-all text-xs text-slate-600">
        Repartidor: {row.rider_id}
      </p>
      <dl className="grid gap-3 sm:grid-cols-2">
        {[
          ["Inicio programado", row.start_time],
          ["Fin informado", row.end_time],
          ["Entrada registrada", row.check_in_at],
          ["Salida registrada", row.check_out_at],
        ].map(([label, value]) => (
          <div
            key={label}
            className="min-w-0 rounded-xl border border-slate-100 bg-slate-50 p-3"
          >
            <dt className="text-xs text-slate-500">{label}</dt>
            <dd className="mt-1 break-words text-sm font-medium">
              {shiftDate(value)}
            </dd>
          </div>
        ))}
      </dl>
      {row.zone && (
        <p className="break-words text-sm">Zona del perfil: {row.zone}</p>
      )}
      {row.notes && (
        <p className="whitespace-pre-wrap break-words rounded-xl bg-violet-50 p-3 text-sm text-violet-900">
          {row.notes}
        </p>
      )}
      <p className="text-xs text-slate-500">
        El fin informado puede ser el horario previsto o la salida registrada.
        La asistencia se muestra por separado.
      </p>
    </div>
  );
}
export default function ScopedShifts({
  mode,
  id,
}: {
  mode: "list" | "new" | "detail";
  id?: string;
}) {
  const generation = useSyncExternalStore(
    onCredentialsChanged,
    getCredentialGeneration,
    () => 0,
  );
  const { user, isAuthenticated, sessionRevision } = useAuthStore();
  const scope = useMemo(
    () => ({
      generation,
      revision: sessionRevision,
      userId: user?.id || "",
      role: user?.role || "",
    }),
    [generation, sessionRevision, user?.id, user?.role],
  );
  if (!isAuthenticated || !user?.is_active)
    return <p className="p-6">Inicia sesión para consultar turnos.</p>;
  if (!ROLES.includes(user.role))
    return <p className="p-6">Este flujo requiere acceso de operaciones.</p>;
  const key = JSON.stringify([scope, mode, id]);
  return mode === "list" ? (
    <ShiftCatalog key={key} scope={scope} />
  ) : mode === "new" ? (
    <NewShift key={key} scope={scope} />
  ) : (
    <ShiftDetail key={key} scope={scope} id={id || ""} />
  );
}
function ShiftCatalog({ scope }: { scope: Scope }) {
  const current = useGuard(scope),
    [offset, setOffset] = useState(0),
    [status, setStatus] = useState<ShiftState | "ALL">("ALL"),
    [search, setSearch] = useState(""),
    [modal, setModal] = useState(false);
  const reader = useCallback(
    () =>
      shiftWorkflow.page({ offset, ...(status === "ALL" ? {} : { status }) }),
    [offset, status],
  );
  const read = useRead(current, reader, `${offset}:${status}`);
  const creation = useShiftCreationNotice(current, scope.userId);
  const deniedRead = useRef(read.denied); deniedRead.current = read.denied;
  const allowed = () => current() && !deniedRead.current;
  useEffect(() => {
    if (read.error) setModal(true);
  }, [read.error]);
  const rows =
    read.data?.filter((r) =>
      [r.id, r.rider_id, r.rider_name]
        .filter(Boolean)
        .join(" ")
        .toLocaleLowerCase("es")
        .includes(search.trim().toLocaleLowerCase("es")),
    ) ?? [];
  return (
    <div className="mx-auto max-w-[1400px] space-y-5 p-4 md:p-6">
      <Header title="Gestión de turnos">
        <div className="flex flex-wrap gap-2">
          <Button
            variant="outline"
            disabled={read.loading}
            onClick={() => { creation.refresh(); void read.load(); }}
          >
            <RefreshCw aria-hidden="true" className="mr-2 h-4 w-4" />
            Actualizar
          </Button>
          <Link
            href="/operator/shifts/new"
            aria-disabled={read.denied}
            tabIndex={read.denied ? -1 : undefined}
            onClick={(e) => {
              if (!allowed()) e.preventDefault();
            }}
            className="inline-flex min-h-10 items-center rounded-md bg-violet-600 px-4 text-sm font-medium text-white"
          >
            <Plus aria-hidden="true" className="mr-2 h-4 w-4" />
            Nuevo turno
          </Link>
        </div>
      </Header>
      {!read.denied && <ShiftCreationNotice snapshot={creation.snapshot} refresh={creation.refresh} allowed={allowed}/>}
      <section
        aria-label="Filtros de turnos"
        className="flex flex-wrap gap-3 rounded-2xl border bg-white p-4"
      >
        <Input
          className="min-w-0 flex-[1_1_16rem]"
          aria-label="Buscar en esta página"
          placeholder="Repartidor o identificador en esta página"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
        />
        <select
          aria-label="Estado del turno"
          className="min-h-10 min-w-0 flex-[1_1_12rem] rounded-md border bg-white px-3 text-sm"
          value={status}
          onChange={(e) => {
            if (current()) {
              setStatus(e.target.value as ShiftState | "ALL");
              setOffset(0);
            }
          }}
        >
          <option value="ALL">Todos los estados</option>
          {SHIFT_STATES.map((s) => (
            <option key={s}>{s}</option>
          ))}
        </select>
      </section>
      <p
        role="status"
        className="rounded-xl bg-indigo-50 p-3 text-sm text-indigo-900"
      >
        {read.denied
          ? "Los turnos están ocultos hasta verificar el acceso."
          : read.loading
            ? "Consultando turnos…"
            : read.error
              ? "Consulta pendiente de recuperación."
              : "Consulta completa de esta página."}{" "}
        Página {offset / 50 + 1}; hasta 50 registros. La búsqueda afecta solo a
        esta página.
      </p>
      <section
        aria-label="Turnos consultados"
        className="grid min-w-0 gap-4 lg:grid-cols-2"
      >
        {rows.map((row) => (
          <article
            aria-label={`Turno ${row.id}`}
            key={row.id}
            className="min-w-0 rounded-2xl border bg-white p-4 shadow-sm"
          >
            <RecordView row={row} />
            <Link
              href={`/operator/shifts/${encodeURIComponent(row.id)}`}
              onClick={(e) => {
                if (!allowed()) e.preventDefault();
              }}
              className="mt-4 inline-flex min-h-10 items-center font-medium text-indigo-700"
            >
              Ver turno {row.id.slice(0, 8)}
            </Link>
          </article>
        ))}
      </section>
      {!rows.length && !read.loading && (
        <p className="rounded-xl border bg-white p-4 text-sm text-slate-600">
          {read.error
            ? "No hay una consulta disponible para mostrar."
            : read.data?.length
              ? "No hay coincidencias en esta página."
              : "Esta página no contiene turnos."}
        </p>
      )}
      <nav
        aria-label="Páginas de turnos"
        className="flex flex-wrap items-center gap-3"
      >
        <Button
          variant="outline"
          disabled={read.loading || offset === 0}
          onClick={() => {
            if (current()) setOffset((n) => Math.max(0, n - 50));
          }}
        >
          Anterior
        </Button>
        <span className="text-sm">Página {offset / 50 + 1}</span>
        <Button
          variant="outline"
          disabled={read.loading || !!read.error || read.data?.length !== 50}
          onClick={() => {
            if (current()) setOffset((n) => n + 50);
          }}
        >
          Siguiente
        </Button>
      </nav>
      {modal && read.error && (
        <PanelDialog
          title="No se pudieron consultar los turnos"
          text={read.error}
          close={() => setModal(false)}
          confirm={() => {
            setModal(false);
            void read.load();
          }}
        />
      )}
    </div>
  );
}
function NewShift({ scope }: { scope: Scope }) {
  const current = useGuard(scope),
    reader = useCallback(() => riderService.getAll(), []),
    riders = useRead(current, reader, "riders");
  const [rider, setRider] = useState(""),
    [start, setStart] = useState(""),
    [end, setEnd] = useState(""),
    [notes, setNotes] = useState("");
  const [intent, setIntent] = useState<{
    ready: boolean;
    raw: string | null;
    value: ShiftIntent | null;
    blocked: boolean;
  }>({ ready: false, raw: null, value: null, blocked: false });
  const [review, setReview] = useState<ShiftPlan | null>(null),
    [message, setMessage] = useState<string | null>(null),
    [discard, setDiscard] = useState(false),
    [sending, setSending] = useState(false),
    [confirmed, setConfirmed] = useState<ShiftRecord | null>(null),
    [matches, setMatches] = useState<{
      raw: string;
      rows: ShiftRecord[];
    } | null>(null),
    [receipt, setReceipt] = useState<{
      raw: string;
      row: ShiftRecord;
      stale: boolean;
    } | null>(null);
  const locked = useRef(false);
  const recovering = useRef(false);
  const inspect = useCallback(() => {
    if (!current()) return;
    try {
      const s = readShiftIntent(scope.userId);
      setReceipt((previous) => (previous?.raw === s.raw ? previous : null));
      setMatches((previous) => (previous?.raw === s.raw ? previous : null));
      setIntent({
        ready: true,
        raw: s.raw,
        value: s.intent,
        blocked: s.raw !== null,
      });
    } catch {
      let raw = null;
      try {
        raw = rawShiftIntent(scope.userId);
      } catch {}
      setIntent({ ready: true, raw, value: null, blocked: true });
    }
  }, [current, scope.userId]);
  useEffect(inspect, [inspect]);
  useEffect(() => {
    if (riders.error) setMessage(riders.error);
  }, [riders.error]);
  async function send() {
    if (!current() || !review || locked.current || intent.blocked || confirmed)
      return;
    locked.current = true;
    let sent = false;
    try {
      if (
        JSON.stringify(shiftPlan(rider, start, end, notes)) !==
        JSON.stringify(review)
      )
        throw Error("El formulario cambió. Revisa de nuevo antes de enviar.");
      if (!riders.data?.some((r) => r.id === review.rider_id))
        throw Error("Consulta de nuevo el catálogo de repartidores.");
      const key = Array.from(crypto.getRandomValues(new Uint8Array(16)), (v) =>
        v.toString(16).padStart(2, "0"),
      ).join("");
      const pending: ShiftIntent = {
        version: 1,
        owner: scope.userId,
        key,
        rider_id: review.rider_id,
        start_time: review.start_time,
        end_time: review.end_time,
      };
      const raw = saveShiftIntent(pending);
      setIntent({ ready: true, raw, value: pending, blocked: true });
      setSending(true);
      setReview(null);
      sent = true;
      const row = await shiftWorkflow.schedule(review, key);
      if (!current()) return;
      setConfirmed(row);
      try {
        clearShiftIntent(scope.userId, raw);
      } catch {}
      toast.success("Turno recibido y verificado.");
    } catch (e) {
      if (!current()) return;
      if (denied(e)) riders.fail(e);
      setMessage(
        sent
          ? "No se pudo confirmar la creación. La solicitud no se volverá a enviar automáticamente. Revisa los turnos del repartidor antes de iniciar otra solicitud."
          : e instanceof Error &&
              [
                "El formulario cambió. Revisa de nuevo antes de enviar.",
                "Consulta de nuevo el catálogo de repartidores.",
              ].includes(e.message)
            ? e.message
            : "No se pudo preparar un envío recuperable. Revisa primero cualquier solicitud pendiente.",
      );
      inspect();
    } finally {
      locked.current = false;
      if (current()) setSending(false);
    }
  }
  function stillPending(raw: string) {
    if (!current()) return false;
    try {
      const stored = rawShiftIntent(scope.userId);
      if (stored === raw) return true;
      if (stored === null) {
        // Losing a marker during a read does not prove the earlier POST failed.
        setIntent({ ready: true, raw: null, value: null, blocked: true });
        setReceipt(null);
        setMatches(null);
        return false;
      }
    } catch {}
    inspect();
    return false;
  }
  async function recoverReceipt() {
    if (
      !current() ||
      !intent.value ||
      !intent.raw ||
      sending ||
      recovering.current ||
      riders.denied
    )
      return;
    const raw = intent.raw;
    recovering.current = true;
    setSending(true);
    try {
      const row = await shiftWorkflow.receipt(intent.value.key, scope.userId);
      if (!current()) return;
      if (!stillPending(raw)) return;
      setReceipt({ raw, row, stale: false });
      toast.info("Resultado del envío consultado.");
    } catch (e) {
      if (!current()) return;
      if (!stillPending(raw)) return;
      if (denied(e)) {
        setReceipt(null);
        setMatches(null);
        riders.fail(e);
      } else {
        setReceipt((previous) =>
          previous?.raw === raw ? { ...previous, stale: true } : null,
        );
      }
      setMessage(
        "No se pudo verificar el comprobante. Puede tratarse de un recordatorio antiguo o de un resultado aún no disponible. Esto no demuestra que el turno no exista: consulta de nuevo o revisa el catálogo. El envío sigue bloqueado.",
      );
    } finally {
      recovering.current = false;
      if (current()) setSending(false);
    }
  }
  async function recover() {
    if (
      !current() ||
      !intent.value ||
      !intent.raw ||
      sending ||
      recovering.current ||
      riders.denied
    )
      return;
    const raw = intent.raw;
    recovering.current = true;
    setSending(true);
    try {
      const rows = await shiftWorkflow.page({
        rider_id: intent.value.rider_id,
      });
      if (current()) {
        if (!stillPending(raw)) return;
        setMatches({
          raw,
          rows: rows.filter(
            (r) =>
              r.start_time === intent.value!.start_time &&
              r.end_time === intent.value!.end_time,
          ),
        });
      }
    } catch (e) {
      if (current()) {
        if (!stillPending(raw)) return;
        setMatches(null);
        if (denied(e)) riders.fail(e);
        setMessage(
          "No se pudo consultar la solicitud pendiente. El envío sigue bloqueado.",
        );
      }
    } finally {
      recovering.current = false;
      if (current()) setSending(false);
    }
  }
  const unavailable =
    !intent.ready ||
    intent.blocked ||
    !!confirmed ||
    sending ||
    riders.loading ||
    !riders.data ||
    riders.denied;
  return (
    <div className="mx-auto max-w-4xl space-y-5 p-4 md:p-6">
      <Back />
      <Header title="Programar nuevo turno" />
      {confirmed ? (
        <section
          aria-label="Turno confirmado"
          className="space-y-4 rounded-2xl border border-emerald-200 bg-white p-5"
        >
          <h2 className="text-lg font-semibold text-emerald-800">
            Turno confirmado por el servidor
          </h2>
          <RecordView row={confirmed} />
          <Link
            href={`/operator/shifts/${encodeURIComponent(confirmed.id)}`}
            className="inline-flex min-h-10 items-center text-indigo-700"
          >
            Abrir turno confirmado
          </Link>
        </section>
      ) : intent.blocked ? (
        <section
          aria-label="Solicitud pendiente de revisión"
          className="space-y-4 rounded-2xl border border-amber-200 bg-amber-50 p-5"
        >
          <h2 className="text-lg font-semibold text-amber-950">
            Solicitud pendiente de revisión
          </h2>
          <p className="text-sm text-amber-900">
            No se enviará otra programación automáticamente. Una respuesta
            perdida puede corresponder a un turno ya creado. Consulta primero el
            resultado del envío. Si el recordatorio es antiguo, revisa también
            el catálogo antes de preparar otra solicitud. Las coincidencias por
            horario no demuestran por sí solas el resultado de este envío.
          </p>
          {!intent.value && (
            <p className="rounded-xl bg-amber-100 p-3 text-sm text-amber-950">
              El recordatorio no está disponible o no es verificable. Revisa el
              catálogo y confirma el cierre del recordatorio antes de preparar
              otra solicitud.
            </p>
          )}
          {intent.value && !riders.denied && (
            <p className="break-all text-sm">
              Repartidor: {intent.value.rider_id}. Horario:{" "}
              {shiftDate(intent.value.start_time)} —{" "}
              {shiftDate(intent.value.end_time)}
            </p>
          )}
          <div className="flex flex-wrap gap-3">
            {intent.value && (
              <>
                <Button
                  className="h-auto min-h-10 max-w-full whitespace-normal text-left"
                  disabled={sending || riders.denied}
                  onClick={() => void recoverReceipt()}
                >
                  Consultar resultado del envío
                </Button>
                <Button
                  variant="outline"
                  className="h-auto min-h-10 max-w-full whitespace-normal text-left"
                  disabled={sending || riders.denied}
                  onClick={() => void recover()}
                >
                  Consultar posibles coincidencias
                </Button>
              </>
            )}
            {riders.denied && (
              <Button
                disabled={sending || riders.loading}
                onClick={() => void riders.load()}
              >
                Revalidar acceso
              </Button>
            )}
            <Link
              href="/operator/shifts"
              className="inline-flex min-h-10 items-center text-indigo-700"
            >
              Revisar catálogo de turnos
            </Link>
            <Button
              variant="outline"
              className="h-auto min-h-10 max-w-full whitespace-normal text-left"
              disabled={sending}
              onClick={() => {
                if (current()) setDiscard(true);
              }}
            >
              Cerrar recordatorio tras revisar
            </Button>
          </div>
          {receipt && receipt.raw === intent.raw && !riders.denied && (
            <section
              aria-label="Resultado de la solicitud"
              className="space-y-3 rounded-xl border border-emerald-300 bg-white p-4 shadow-sm"
            >
              <h3 className="flex items-center gap-2 font-semibold text-emerald-900">
                <ShieldCheck aria-hidden="true" className="h-5 w-5 shrink-0" />
                Turno identificado por el servidor
              </h3>
              <p className="text-sm text-slate-700">
                El servidor vincula este envío con el turno indicado. Se muestra
                el último estado consultado; su horario o estado pueden haber
                cambiado después de la programación original.
              </p>
              {receipt.stale && (
                <p
                  role="status"
                  className="rounded-lg bg-amber-100 p-3 text-sm text-amber-950"
                >
                  No se pudo actualizar la última consulta. Este resultado
                  verificado se conserva para revisión.
                </p>
              )}
              <RecordView row={receipt.row} />
              <Link
                className="inline-flex min-h-10 items-center whitespace-normal break-words text-sm font-medium text-indigo-700 underline"
                href={`/operator/shifts/${encodeURIComponent(receipt.row.id)}`}
              >
                Revisar turno del comprobante
              </Link>
            </section>
          )}
          {matches && matches.raw === intent.raw && !riders.denied && (
            <div className="space-y-2">
              <p className="text-sm">
                {matches.rows.length}{" "}
                {matches.rows.length === 1 ? "coincidencia" : "coincidencias"}{" "}
                entre hasta 50 turnos consultados. Su ausencia no demuestra que
                la creación no se haya completado.
              </p>
              {matches.rows.map((row) => (
                <Link
                  className="block break-all text-sm text-indigo-700 underline"
                  key={row.id}
                  href={`/operator/shifts/${encodeURIComponent(row.id)}`}
                >
                  Revisar coincidencia {row.id}
                </Link>
              ))}
            </div>
          )}
        </section>
      ) : (
        <form
          aria-label="Programación de turno"
          className="space-y-5 rounded-2xl border bg-white p-5 shadow-sm"
          onSubmit={(e) => {
            e.preventDefault();
            if (!current() || unavailable) return;
            try {
              const plan = shiftPlan(rider, start, end, notes);
              if (!riders.data?.some((r) => r.id === plan.rider_id))
                throw Error("Selecciona un repartidor del catálogo.");
              setReview(plan);
            } catch (e) {
              setMessage(e instanceof Error ? e.message : "Revisa el horario.");
            }
          }}
        >
          <label className="block space-y-2 text-sm font-medium">
            Repartidor
            <select
              aria-label="Repartidor del turno"
              required
              disabled={unavailable}
              value={rider}
              onChange={(e) => setRider(e.target.value)}
              className="block min-h-11 w-full min-w-0 rounded-lg border bg-white px-3"
            >
              <option value="">Selecciona un repartidor</option>
              {riders.data?.map((r) => (
                <option key={r.id} value={r.id}>
                  {[r.first_name, r.last_name]
                    .filter((v) => typeof v === "string")
                    .join(" ")
                    .trim() || r.id}{" "}
                  · {r.status || "Estado no informado"}
                </option>
              ))}
            </select>
          </label>
          <div className="grid min-w-0 gap-4 sm:grid-cols-2">
            <label className="block min-w-0 space-y-2 text-sm font-medium">
              Inicio en Venezuela
              <Input
                className="block min-w-0 max-w-full"
                aria-label="Inicio en Venezuela"
                type="datetime-local"
                required
                disabled={unavailable}
                value={start}
                onChange={(e) => setStart(e.target.value)}
              />
            </label>
            <label className="block min-w-0 space-y-2 text-sm font-medium">
              Fin en Venezuela
              <Input
                className="block min-w-0 max-w-full"
                aria-label="Fin en Venezuela"
                type="datetime-local"
                required
                disabled={unavailable}
                value={end}
                onChange={(e) => setEnd(e.target.value)}
              />
            </label>
          </div>
          <p className="text-xs text-slate-600">
            Ambas horas se interpretan en Venezuela (UTC−04:00), aunque tu
            dispositivo use otra zona. Duración mayor que cero y de hasta 24
            horas.
          </p>
          <label className="block space-y-2 text-sm font-medium">
            Notas opcionales
            <textarea
              aria-label="Notas del turno"
              maxLength={500}
              disabled={unavailable}
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
              className="block min-h-24 w-full rounded-lg border p-3"
            />
          </label>
          <p className="flex gap-2 rounded-xl bg-indigo-50 p-3 text-xs text-indigo-900">
            <ShieldCheck aria-hidden="true" className="h-4 w-4 shrink-0" />
            Programar no registra entrada, salida, ubicación ni ganancias. La
            zona mostrada después procede del perfil del repartidor.
          </p>
          <div className="flex flex-wrap gap-3">
            <Button disabled={unavailable} type="submit">
              Revisar programación
            </Button>
            <Button
              type="button"
              variant="outline"
              disabled={riders.loading}
              onClick={() => void riders.load()}
            >
              Consultar repartidores
            </Button>
          </div>
          {!riders.loading && riders.data?.length === 0 && (
            <p className="text-sm">El catálogo no contiene repartidores.</p>
          )}
        </form>
      )}
      {review && (
        <PanelDialog
          title="Confirmar programación"
          text={`Repartidor: ${review.rider_id}\nInicio: ${shiftDate(review.start_time)}\nFin: ${shiftDate(review.end_time)}\nNotas: ${review.notes || "Sin notas"}\nSolo se enviará esta programación una vez desde esta confirmación.`}
          close={() => setReview(null)}
          confirm={() => void send()}
          label="Enviar programación"
          busy={sending}
        />
      )}
      {message && (
        <PanelDialog
          title="Revisa la programación"
          text={message}
          close={() => setMessage(null)}
        />
      )}
      {discard && (
        <PanelDialog
          title="Cerrar recordatorio de solicitud"
          text="Confirma que revisaste el catálogo y los posibles turnos. Cerrar este recordatorio no demuestra que la creación fallara, no elimina turnos ni autoriza repetir automáticamente la solicitud."
          close={() => setDiscard(false)}
          confirm={() => {
            if (!current() || sending || recovering.current) return;
            try {
              clearShiftIntent(scope.userId, intent.raw);
              setMatches(null);
              setReceipt(null);
              setDiscard(false);
              inspect();
            } catch {
              setDiscard(false);
              setMessage(
                "No se pudo cerrar el recordatorio. Consulta de nuevo antes de enviar.",
              );
              inspect();
            }
          }}
          label="Ya revisé; cerrar recordatorio"
        />
      )}
    </div>
  );
}
function ShiftDetail({ scope, id }: { scope: Scope; id: string }) {
  const current = useGuard(scope),
    reader = useCallback(() => shiftWorkflow.one(id), [id]),
    read = useRead(current, reader, id);
  const [confirmation, setConfirmation] = useState<{
      row: ShiftRecord;
      action: ShiftAction;
    } | null>(null),
    [message, setMessage] = useState<string | null>(null),
    [busy, setBusy] = useState(false),
    [uncertain, setUncertain] = useState(false);
  const lock = useRef(false);
  useEffect(() => {
    if (read.error) setMessage(read.error);
  }, [read.error]);
  async function refresh() {
    const row = await read.load();
    if (row && current()) {
      setUncertain(false);
      toast.info("Estado actual consultado; no se reenvió ninguna acción.");
    }
  }
  async function change() {
    if (!current() || !confirmation || lock.current) return;
    lock.current = true;
    setBusy(true);
    const { row, action } = confirmation;
    setConfirmation(null);
    try {
      const fresh = await read.load();
      if (!fresh || !current()) {
        if (current()) setUncertain(true);
        return;
      }
      if (
        fresh.id !== row.id ||
        fresh.rider_id !== row.rider_id ||
        fresh.status !== row.status ||
        fresh.start_time !== row.start_time ||
        fresh.check_in_at !== row.check_in_at ||
        fresh.check_out_at !== row.check_out_at
      ) {
        setMessage(
          "El turno cambió. Revisa el estado consultado y confirma otra vez.",
        );
        return;
      }
      const result = await shiftWorkflow.change(fresh, action);
      if (!current()) return;
      read.accept(result);
      setUncertain(false);
      toast.success("Cambio de turno confirmado por el servidor.");
    } catch (e) {
      if (current()) {
        read.fail(e);
        setUncertain(true);
        setMessage(
          "No se pudo confirmar el cambio de turno. Consulta el estado actual antes de realizar otra acción; no se reenviará el cambio.",
        );
      }
    } finally {
      lock.current = false;
      if (current()) setBusy(false);
    }
  }
  return (
    <div className="mx-auto max-w-4xl space-y-5 p-4 md:p-6">
      <Back />
      <Header title="Detalle de turno">
        <Button
          variant="outline"
          disabled={read.loading || busy}
          onClick={() => void refresh()}
        >
          Consultar estado actual
        </Button>
      </Header>
      {uncertain && (
        <p
          role="status"
          className="rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-900"
        >
          Resultado pendiente de revisión. Las acciones permanecen bloqueadas
          hasta consultar el estado actual.
        </p>
      )}
      {read.data ? (
        <section
          aria-label="Turno consultado"
          className="space-y-5 rounded-2xl border bg-white p-5 shadow-sm"
        >
          <RecordView row={read.data} />
          <div className="flex flex-wrap gap-3 border-t pt-4">
            {shiftActions(read.data).map((action) => (
              <Button
                key={action}
                variant={action === "cancel" ? "outline" : "default"}
                disabled={busy || read.loading || uncertain || read.denied}
                onClick={() => {
                  if (current() && read.data)
                    setConfirmation({ row: read.data, action });
                }}
              >
                {LABELS[action]}
              </Button>
            ))}
            {!shiftActions(read.data).length && (
              <p className="text-sm text-slate-600">
                Este estado no ofrece cambios desde el panel.
              </p>
            )}
          </div>
          <p className="text-xs text-slate-500">
            Estas acciones administrativas registran estado y asistencia según
            las reglas del servidor; no acreditan presencia física ni pagos.
          </p>
        </section>
      ) : (
        <p role="status" className="rounded-xl border bg-white p-4 text-sm">
          {read.loading
            ? "Consultando turno…"
            : read.error
              ? "No hay una lectura autorizada disponible del turno."
              : "Turno no disponible."}
        </p>
      )}
      {confirmation && (
        <PanelDialog
          title="Confirmar cambio de turno"
          text={`${LABELS[confirmation.action]}\nTurno: ${confirmation.row.id}\nRepartidor: ${confirmation.row.rider_id}\nEstado consultado: ${confirmation.row.status}\nSe consultará de nuevo antes de enviar. El servidor decide qué transición permite.`}
          close={() => setConfirmation(null)}
          confirm={() => void change()}
          label="Confirmar cambio"
          busy={busy}
        />
      )}
      {message && (
        <PanelDialog
          title="Revisa el estado del turno"
          text={message}
          close={() => setMessage(null)}
          confirm={() => {
            setMessage(null);
            void refresh();
          }}
          busy={busy || read.loading}
        />
      )}
    </div>
  );
}

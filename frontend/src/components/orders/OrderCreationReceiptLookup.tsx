"use client";
import { useEffect, useRef, useState, useSyncExternalStore } from "react";
import { useRouter } from "next/navigation";
import { FileCheck2, Loader2, Search } from "lucide-react";
import { useAuthStore } from "@/stores/authStore";
import { getCredentialGeneration, onCredentialsChanged } from "@/lib/auth-session";
import { capturePrivateTask } from "@/lib/private-task";
import { exactMoneyLabel } from "@/lib/order-pricing";
import { orderCreationService, type OrderCreationReceipt } from "@/services/order-creation.service";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription, DialogFooter } from "@/components/ui/dialog";

import { OrderCreationLocalCopy } from "@/components/orders/OrderCreationLocalCopy";
import { OrderCreationLookupFileInput } from "@/components/orders/OrderCreationLookupFiles";
import { OrderCreationReceiptExport } from "@/components/orders/OrderCreationReceiptExport";

const uuid = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
/** Manual, actor-owned GET only. It never changes a pending creation reminder. */
export function OrderCreationReceiptLookup() {
  const router = useRouter();
  const { user, isAuthenticated } = useAuthStore();
  const generation = useSyncExternalStore(onCredentialsChanged, getCredentialGeneration, () => 0);
  const identity = JSON.stringify([user?.id, user?.role, isAuthenticated, generation]);
  const latest = useRef(identity), openedFor = useRef(identity), sequence = useRef(0);
  const lock = useRef(false), alive = useRef(false);
  latest.current = identity;
  const [open, setOpen] = useState(false), [key, setKey] = useState("");
  const [receipt, setReceipt] = useState<OrderCreationReceipt | null>(null);
  const [error, setError] = useState<string | null>(null), [pending, setPending] = useState(false);
  const permitted = isAuthenticated && !!user && ["GERENTE", "SUPERADMIN", "OPERADOR"].includes(user.role);
  useEffect(() => { alive.current = true; return () => { alive.current = false; }; }, []);
  useEffect(() => {
    sequence.current++; lock.current = false;
    setPending(false); setReceipt(null); setError(null); setKey(""); setOpen(false);
  }, [identity]);
  const reset = () => {
    sequence.current++; lock.current = false;
    setPending(false); setReceipt(null); setError(null); setKey("");
  };
  const authorizedNow = () => {
    const current = useAuthStore.getState();
    return permitted && current.isAuthenticated && current.user?.id === user?.id &&
      current.user?.role === user?.role && generation === getCredentialGeneration();
  };
  const changeOpen = (value: boolean) => {
    reset(); openedFor.current = identity;
    setOpen(value && authorizedNow());
  };
  const lookup = async () => {
    if (!authorizedNow() || lock.current) return;
    const requestKey = key.trim().toLowerCase();
    setReceipt(null); setError(null);
    if (!uuid.test(requestKey)) { setError("Introduce la clave UUID completa de creación."); return; }
    const actor = identity, owner = user!.id, ticket = ++sequence.current;
    lock.current = true; setPending(true);
    const current = () => alive.current && latest.current === actor && sequence.current === ticket;
    let task: ReturnType<typeof capturePrivateTask> | undefined;
    try {
      task = capturePrivateTask();
      const value = await orderCreationService.receipt(owner, requestKey);
      task.assertCurrent();
      if (current()) setReceipt(value);
    } catch (failure: unknown) {
      if (!current() || (task && !task.isCurrent())) return;
      const status = failure && typeof failure === "object" && "status" in failure ? failure.status : undefined;
      setError(status === 404
        ? "No hay un comprobante disponible para esta clave y tu cuenta. Esto no demuestra que una creación anterior haya fallado o terminado."
        : status === 401 || status === 403
          ? "El acceso no permite consultar esta creación. Revisa tu sesión y permisos."
          : "No se pudo verificar el comprobante. Conserva la clave y consulta de nuevo cuando corresponda.");
    } finally {
      if (current()) { lock.current = false; setPending(false); }
    }
  };
  const visit = () => {
    if (!receipt || !authorizedNow()) return;
    try {
      capturePrivateTask().assertCurrent();
      router.push(user!.role === "OPERADOR"
        ? `/operator/orders/${encodeURIComponent(receipt.order_id)}`
        : `/manager/operations/orders/${encodeURIComponent(receipt.order_id)}`);
    } catch { reset(); setOpen(false); }
  };
  if (!permitted) return null;
  return <>
    <Button type="button" variant="outline" onClick={() => changeOpen(true)}
      className="h-auto min-h-11 max-w-full whitespace-normal border-blue-200 bg-white text-blue-900 hover:bg-blue-50">
      <FileCheck2 aria-hidden="true" className="mr-2 h-4 w-4 shrink-0" />Buscar creación por clave
    </Button>
    <Dialog open={open && openedFor.current === identity} onOpenChange={changeOpen}>
      <DialogContent className="flex max-h-[90dvh] w-[calc(100vw-2rem)] flex-col overflow-hidden rounded-2xl border-blue-200 sm:max-w-[540px]">
        <DialogHeader className="shrink-0">
          <div className="mb-2 flex h-10 w-10 items-center justify-center rounded-2xl bg-gradient-to-br from-blue-100 to-violet-100 text-blue-800"><FileCheck2 aria-hidden="true" /></div>
          <DialogTitle>Consultar creación de orden</DialogTitle>
          <DialogDescription>Consulta una clave conservada con su cuenta original. No crea órdenes, reenvía solicitudes ni cierra recordatorios pendientes.</DialogDescription>
        </DialogHeader>
        <div className="min-h-0 space-y-4 overflow-y-auto py-1">
          <label htmlFor="order-creation-receipt-key" className="text-sm font-semibold text-slate-900">Clave de creación a consultar</label>
          <Input id="order-creation-receipt-key" value={key} disabled={pending}
            onChange={e => { setKey(e.target.value); setReceipt(null); setError(null); }}
            autoComplete="off" autoCapitalize="none" spellCheck={false} className="font-mono text-xs" />
          {pending && <p role="status" className="flex items-center gap-2 text-sm text-blue-900"><Loader2 aria-hidden="true" className="h-4 w-4 animate-spin motion-reduce:animate-none" />Consultando creación…</p>}
          {error && <p role="alert" className="rounded-xl border border-amber-200 bg-amber-50 p-3 text-sm text-amber-950">{error}</p>}
          {receipt && <section role="status" aria-label="Creación original verificada" className="space-y-3 rounded-xl border border-emerald-200 bg-gradient-to-br from-emerald-50 to-cyan-50 p-4 text-sm text-emerald-950">
            <h3 className="font-semibold">Creación comprobada · precio original USD</h3>
            <dl className="rounded-lg bg-white/80 p-3 font-semibold"><dt>Total original</dt><dd>{exactMoneyLabel(receipt.pricing.total)}</dd></dl>
            <p>No confirma un cobro ni el precio o estado actual. La orden puede haber cambiado después.</p>
            <p className="break-all">Orden: <span className="font-mono text-xs">{receipt.order_id}</span></p>
            <p className="break-all">Clave: <span className="font-mono text-xs">{receipt.request_key}</span></p>
            <dl className="space-y-2">
              <div><dt>Subtotal original</dt><dd>{exactMoneyLabel(receipt.pricing.subtotal)}</dd></div>
              <div><dt>Envío original</dt><dd>{exactMoneyLabel(receipt.pricing.delivery_fee)}</dd></div>
            </dl>
            <p>Revisión de precio original: 1</p>
            <p>Fecha en Caracas: {new Intl.DateTimeFormat("es-VE", { timeZone: "America/Caracas", dateStyle: "short", timeStyle: "medium" }).format(new Date(receipt.created_at))}</p>
          </section>}
          {receipt && <p className="text-xs leading-relaxed text-slate-600">Copia operativa sin firma digital. Conserva el archivo de forma privada y verifica su clave en línea con tu cuenta original.</p>}
        </div>
        <DialogFooter className="shrink-0 flex-col gap-2 sm:flex-col sm:space-x-0">
          {!receipt && <OrderCreationLookupFileInput owner={user!.id} scope={JSON.stringify([identity, key])} disabled={pending} onKey={value => {
            if (!authorizedNow() || lock.current) return false;
            sequence.current++; setKey(value); setReceipt(null); setError(null); return true;
          }} />}
          {receipt && <OrderCreationReceiptExport compact receipt={receipt} expected={{ actorId: user!.id, requestKey: receipt.request_key, orderId: receipt.order_id }} />}
          {receipt && <Button type="button" variant="outline" onClick={visit} className="h-auto min-h-10 w-full whitespace-normal">Ver estado actual de la orden</Button>}
          {!receipt && <OrderCreationLocalCopy compact mode="load" owner={user!.id} scope={JSON.stringify([identity, key])} disabled={pending} onKey={value => {
            if (!authorizedNow() || lock.current) return false;
            sequence.current++; setKey(value); setReceipt(null); setError(null); return true;
          }} />}
          {receipt && <OrderCreationLocalCopy compact mode="remove" owner={user!.id} receipt={receipt} />}
          <Button type="button" disabled={pending} onClick={() => void lookup()} className="w-full bg-blue-700 hover:bg-blue-800"><Search aria-hidden="true" className="mr-2 h-4 w-4" />Consultar creación</Button>
          <Button type="button" variant="outline" onClick={() => changeOpen(false)} className="w-full">Cerrar consulta</Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  </>;
}

"use client";
import { useEffect, useState, type FormEvent } from "react";
import { CheckCircle, ShieldCheck, X } from "lucide-react";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogDescription,
} from "@/components/ui/dialog";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

interface Props {
  open: boolean;
  busy: boolean;
  reviewRequired: boolean;
  reference: string;
  customer: string;
  destination: string;
  error: string | null;
  close: () => void;
  review: () => void;
  confirm: (code: string) => void;
}
/** The code is entered by the rider, never fetched, persisted or generated here. */
export function RiderDeliveryConfirmation(props: Props) {
  const [code, setCode] = useState("");
  useEffect(() => {
    if (!props.open || props.error) setCode("");
  }, [props.open, props.error]);
  const submit = (event: FormEvent) => {
    event.preventDefault();
    if (props.busy || props.reviewRequired) return;
    const entered = code;
    setCode("");
    props.confirm(entered);
  };
  return (
    <Dialog
      open={props.open}
      onOpenChange={(open) => {
        if (!open && !props.busy) props.close();
      }}
    >
      <DialogContent
        className="z-[1000000000] min-w-0 [&>button]:hidden w-[calc(100vw-2rem)] max-h-[90dvh] overflow-y-auto rounded-2xl border-blue-100 p-5 sm:max-w-md sm:p-6"
        onEscapeKeyDown={(event) => {
          if (props.busy) event.preventDefault();
        }}
        onInteractOutside={(event) => {
          if (props.busy) event.preventDefault();
        }}
      >
        <form onSubmit={submit} className="grid min-w-0 gap-4">
          <DialogHeader className="min-w-0 pr-6">
            <button
              type="button"
              aria-label="Cerrar confirmación"
              className="absolute right-4 top-4 rounded-lg p-2 text-slate-500 hover:bg-slate-100"
              disabled={props.busy}
              onClick={props.close}
            >
              <X aria-hidden="true" className="h-4 w-4" />
            </button>
            <div className="mb-2 flex h-11 w-11 items-center justify-center rounded-xl bg-emerald-50 text-emerald-700">
              <CheckCircle aria-hidden="true" className="h-6 w-6" />
            </div>
            <DialogTitle>Confirmar entrega</DialogTitle>
            <DialogDescription>
              Confirma la recepción del pedido antes de cerrar esta entrega.
            </DialogDescription>
          </DialogHeader>
          <div className="min-w-0 space-y-2 rounded-xl border border-blue-100 bg-gradient-to-br from-blue-50 to-cyan-50 p-3 text-sm text-blue-950">
            <p className="break-words [overflow-wrap:anywhere] font-semibold">
              Orden #{props.reference}
            </p>
            <p className="break-words [overflow-wrap:anywhere]">
              <strong>Cliente:</strong> {props.customer}
            </p>
            <p className="break-words [overflow-wrap:anywhere]">
              <strong>Destino:</strong> {props.destination}
            </p>
          </div>
          <div className="space-y-2">
            <Label htmlFor="rider-delivery-otp">
              Código OTP de entrega (si corresponde)
            </Label>
            <Input
              id="rider-delivery-otp"
              type="text"
              autoComplete="one-time-code"
              maxLength={128}
              value={code}
              disabled={props.busy || props.reviewRequired}
              onChange={(event) => setCode(event.target.value)}
              aria-describedby="rider-delivery-otp-help"
              aria-invalid={!!props.error}
            />
            <p
              id="rider-delivery-otp-help"
              className="text-xs leading-relaxed text-slate-600"
            >
              Solicita el código al destinatario y conserva los ceros iniciales.
              Si no lo recibió, pide a un responsable que revise su envío. Si no
              se configuró OTP, puedes confirmar sin código.
            </p>
          </div>
          <p className="flex items-start gap-2 rounded-xl bg-emerald-50 p-3 text-xs leading-relaxed text-emerald-950">
            <ShieldCheck aria-hidden="true" className="h-4 w-4 shrink-0" />
            Confirma únicamente después de entregar el pedido al destinatario.
          </p>
          {props.error && (
            <p
              role="alert"
              className="rounded-xl border border-red-200 bg-red-50 p-3 text-sm text-red-900"
            >
              {props.error}
            </p>
          )}
          <div className="grid gap-2">
            {props.reviewRequired ? (
              <Button
                className="h-auto min-h-11 whitespace-normal"
                disabled={props.busy}
                type="button"
                onClick={props.review}
              >
                Consultar estado actual
              </Button>
            ) : (
              <Button
                className="h-auto min-h-11 whitespace-normal bg-emerald-600 hover:bg-emerald-700"
                disabled={props.busy}
                type="submit"
              >
                {props.busy ? "Confirmando…" : "Confirmar entrega"}
              </Button>
            )}
            <Button
              variant="outline"
              className="h-auto min-h-11 whitespace-normal"
              disabled={props.busy}
              type="button"
              onClick={props.close}
            >
              Volver sin confirmar
            </Button>
          </div>
        </form>
      </DialogContent>
    </Dialog>
  );
}

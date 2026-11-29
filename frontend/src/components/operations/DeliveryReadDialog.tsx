"use client";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogDescription,
  DialogFooter,
} from "@/components/ui/dialog";
import { Button } from "@/components/ui/button";
export function DeliveryReadDialog({
  message,
  close,
  title = "Revisa la consulta de entregas",
}: {
  message: string | null;
  close: () => void;
  title?: string;
}) {
  return (
    <Dialog
      open={!!message}
      onOpenChange={(open) => {
        if (!open) close();
      }}
    >
      <DialogContent className="max-h-[90dvh] w-[calc(100vw-2rem)] overflow-y-auto sm:max-w-lg">
        <DialogHeader>
          <DialogTitle>{title}</DialogTitle>
          <DialogDescription asChild>
            <p role="alert" className="break-words">
              {message}
            </p>
          </DialogDescription>
        </DialogHeader>
        <DialogFooter>
          <Button onClick={close}>Cerrar</Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

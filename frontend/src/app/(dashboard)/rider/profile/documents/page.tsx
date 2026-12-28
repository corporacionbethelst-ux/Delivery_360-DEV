'use client';
import { useCallback, useEffect, useRef, useState } from 'react';
import Link from 'next/link';
import { ArrowLeft, FileCheck2, RefreshCw, Upload } from 'lucide-react';
import { ManagerPageBoundary } from '@/components/layout/ManagerPageBoundary';
import { useAuthStore } from '@/stores/authStore';
import { getCredentialGeneration } from '@/lib/auth-session';
import { capturePrivateTask } from '@/lib/private-task';
import { toast } from '@/lib/feedback';
import { DOCUMENT_ACCEPT, validateDocumentSelection } from '@/lib/document-upload';
import { DocumentDownloadButton } from '@/components/DocumentDownloadButton';
import { Button } from '@/components/ui/button';
import { Badge } from '@/components/ui/badge';
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription, DialogFooter } from '@/components/ui/dialog';
import { selfDocuments, DOCUMENT_LABELS, pendingDocument, beginDocument, clearPendingDocument, type SelfDocument, type SelfDocumentType } from '@/services/self-documents.service';
const ROLES = ['REPARTIDOR'];
type Message = {
    title: string;
    text: string;
};
function statusOf(error: unknown): unknown {
  return error && typeof error === 'object'
    ? 'status' in error ? error.status
      : 'response' in error ? (error.response as {status?:number})?.status : undefined
    : undefined;
}
const date = (value: string | null) => value ? new Intl.DateTimeFormat('es-VE', { timeZone: 'America/Caracas', dateStyle: 'short', timeStyle: 'short' }).format(new Date(value)) + ' (Caracas)' : 'Fecha sin confirmar';
export default function RiderDocumentsPage() { return <ManagerPageBoundary scope="self-private-documents" roles={ROLES}><PrivateDocuments /></ManagerPageBoundary>; }
function PrivateDocuments() {
    const { user } = useAuthStore();
    const owner = user!.id;
    const generation = useRef(getCredentialGeneration()), alive = useRef(false), busyRef = useRef(false);
    const [docs, setDocs] = useState<SelfDocument[] | null>(null), [busy, setBusy] = useState(true), [stale, setStale] = useState(true), [denied, setDenied] = useState(false);
    const [pending, setPending] = useState<SelfDocumentType | null>(null), [markerIssue, setMarkerIssue] = useState(false);
    const [selection, setSelection] = useState<{
        type: SelfDocumentType;
        file: File;
    } | null>(null), [message, setMessage] = useState<Message | null>(null), [discard, setDiscard] = useState(false);
    const [receipt, setReceipt] = useState(false);
    const task = useCallback(() => { const t = capturePrivateTask(); if (t.generation !== generation.current)
        throw new Error('Sesión retirada'); return t; }, []);
    const failure = useCallback((error: unknown, confirmed = false) => {
        const status = statusOf(error);
        if (status === 401 || status === 403) {
            setDocs(null);
            setDenied(true);
            setSelection(null);
        }
        setStale(true);
        setMessage({ title: confirmed ? 'Envío confirmado; lectura por revisar' : 'Documentación por confirmar', text: confirmed ? 'El servidor confirmó la recepción. No se pudo consultar el estado actual. La aprobación y el acceso requieren revisión del responsable.' : 'No se pudo confirmar la consulta. Esto no significa que no tengas documentos. Consulta de nuevo; no se repite ninguna subida.' });
    }, []);
    const refresh = useCallback(async () => {
        if (busyRef.current)
            return;
        busyRef.current = true;
        setBusy(true);
        let t: ReturnType<typeof task> | undefined;
        try {
            t = task();
            const result = await selfDocuments.read();
            t.assertCurrent();
            if (!alive.current)
                return;
            setDocs(result);
            setStale(false);
            setDenied(false);
            setMessage(null);
        }
        catch (error) {
            if (alive.current && (!t || t.isCurrent()))
                failure(error);
        }
        finally {
            busyRef.current = false;
            if (alive.current && (!t || t.isCurrent()))
                setBusy(false);
        }
    }, [task, failure]);
    useEffect(() => { alive.current = true; try {
        setPending(pendingDocument(owner));
    }
    catch {
        setMarkerIssue(true);
    } void refresh(); return () => { alive.current = false; }; }, [owner, refresh]);
    const choose = (type: SelfDocumentType, file?: File) => {
        if (!file || busyRef.current || stale || denied || pending || markerIssue)
            return;
        try {
            task().assertCurrent();
            validateDocumentSelection(file);
            setSelection({ type, file });
        }
        catch {
            setMessage({ title: 'Revisa el archivo', text: 'Selecciona un PDF, PNG o JPEG no vacío, de hasta 10 MiB, con extensión y tipo compatibles.' });
        }
    };
    const submit = async () => {
        const selected = selection;
        if (!selected || busyRef.current || stale || pending || markerIssue)
            return;
        busyRef.current = true;
        setBusy(true);
        setReceipt(false);
        let t: ReturnType<typeof task> | undefined, started = false, confirmed = false;
        try {
            t = task();
            validateDocumentSelection(selected.file);
            beginDocument(owner, selected.type);
            setPending(selected.type);
            started = true;
            setSelection(null);
            await selfDocuments.submit(selected.type, selected.file);
            t.assertCurrent();
            if (!alive.current)
                return;
            confirmed = true;
            setReceipt(true);
            try {
                clearPendingDocument(owner);
                setPending(null);
            }
            catch {
                setMarkerIssue(true);
            }
            toast.success('El servidor confirmó el envío. Pendiente de revisión.');
            const result = await selfDocuments.read();
            t.assertCurrent();
            if (!alive.current)
                return;
            setDocs(result);
            setStale(false);
            setDenied(false);
        }
        catch (error) {
            if (alive.current && (!t || t.isCurrent())) {
                if (statusOf(error) === 401 || statusOf(error) === 403) {
                    setDocs(null);setDenied(true);setSelection(null);
                }
                if (confirmed)
                    failure(error, true);
                else {
                    setStale(true);
                    setSelection(null);
                    setMessage({ title: started ? 'Resultado del envío por confirmar' : 'No se inició el envío', text: started ? 'No llegó un comprobante válido. El archivo puede haberse recibido. Se conserva un aviso local; consulta el estado antes de decidir un nuevo envío. La consulta no repetirá la subida.' : 'No se pudo conservar el aviso local previo al envío. Revisa el almacenamiento y consulta de nuevo antes de seleccionar un archivo.' });
                    if (!started)
                        setMarkerIssue(true);
                }
            }
        }
        finally {
            busyRef.current = false;
            if (alive.current && (!t || t.isCurrent()))
                setBusy(false);
        }
    };
    const clearMarker = () => { if (busyRef.current || stale || denied || !docs)
        return; try {
        task().assertCurrent();
        clearPendingDocument(owner);
        setPending(null);
        setMarkerIssue(false);
        setDiscard(false);
        toast.success('Aviso local retirado; no se envió ningún archivo.');
    }
    catch {
        setDiscard(false);
        setMarkerIssue(true);
    } };
    return <main className="min-w-0 bg-slate-50 p-4 sm:p-6"><div className="mx-auto max-w-4xl space-y-5">
    <header className="rounded-2xl border border-teal-200 bg-gradient-to-br from-teal-50 via-white to-sky-50 p-5 shadow-sm">
      <Link href="/rider/profile" className="inline-flex items-center gap-2 text-sm text-teal-800"><ArrowLeft aria-hidden="true" className="h-4 w-4"/>Volver al perfil</Link>
      <h1 className="mt-4 flex items-start gap-2 text-2xl font-bold text-slate-950"><FileCheck2 aria-hidden="true" className="mt-1 h-6 w-6 shrink-0 text-teal-700"/>Mis Documentos</h1>
      <p className="mt-3 text-sm leading-6 text-slate-600">Consulta tus registros y envía archivos para revisión. Una subida no equivale a aprobación ni habilita automáticamente la cuenta.</p>
      <Button variant="outline" className="mt-4 w-full gap-2 sm:w-auto" disabled={busy} onClick={() => void refresh()}><RefreshCw aria-hidden="true" className={`h-4 w-4 ${busy ? 'animate-spin' : ''}`}/>Consultar documentos</Button>
    </header>
    {busy && <p role="status" className="text-sm text-slate-600">Consultando o procesando la solicitud…</p>}
    {receipt && <p className="rounded-xl border border-teal-200 bg-teal-50 p-3 text-sm text-teal-900">Se recibió un comprobante válido del envío. Revisa por separado el estado actual y la aprobación.</p>}
    {denied && <p role="status" className="rounded-xl border border-rose-200 bg-rose-50 p-3 text-sm text-rose-900">La lectura actual no está autorizada. Contacta al responsable para revisar la habilitación de tu cuenta.</p>}
    {stale && !busy && <p role="status" className="rounded-xl border border-amber-200 bg-amber-50 p-3 text-sm text-amber-950">Documentación por confirmar. Los cambios quedan pausados hasta consultar el estado actual.</p>}
    {(pending || markerIssue) && <section aria-label="Aviso local de envío" className="rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-950"><p>{pending ? `Hay un envío por revisar de ${DOCUMENT_LABELS[pending]}.` : 'El aviso local necesita revisión.'} Este aviso pertenece a esta cuenta y pestaña; no contiene archivos ni es un comprobante del servidor.</p><Button className="mt-3 whitespace-normal" variant="outline" disabled={busy || stale || denied || !docs} onClick={() => setDiscard(true)}>Revisar retirada del aviso</Button></section>}
    {docs && <section aria-label="Documentación consultada" className="space-y-4">
      {docs.length === 0 && <p className="rounded-xl border border-dashed bg-white p-4 text-sm text-slate-600">No hay documentos registrados en la consulta confirmada.</p>}
      {(Object.keys(DOCUMENT_LABELS) as SelfDocumentType[]).map(type => {
                const rows = docs.filter(d => d.type === type), eligible = rows.length === 0 || rows.length === 1 && rows[0].status === 'RECHAZADO';
                return <section key={type} aria-label={DOCUMENT_LABELS[type]} className="min-w-0 rounded-2xl border border-slate-200 bg-white p-4 shadow-sm sm:p-5">
        <h2 className="font-semibold text-slate-950">{DOCUMENT_LABELS[type]}</h2>
        {rows.length > 1 && <p className="mt-2 text-sm text-amber-900">Existen registros duplicados de este tipo. Se conservan todos; requieren revisión del responsable antes de subir otro archivo.</p>}
        {rows.map(doc => <article key={doc.id} aria-label={`Documento ${doc.id}`} className="mt-3 min-w-0 rounded-xl border border-teal-100 bg-teal-50/40 p-3">
          <Badge variant="outline">{doc.status === 'APROBADO' ? 'Aprobado' : doc.status === 'RECHAZADO' ? 'Rechazado' : 'Pendiente de revisión'}</Badge>
          <p className="mt-2 break-all text-xs text-slate-500">Registro {doc.id}</p><p className="mt-2 text-xs text-slate-600">Creación: {date(doc.created_at)} · Actualización: {date(doc.updated_at)}</p>
          {doc.rejection_reason && <p className="mt-2 break-words rounded-lg bg-rose-50 p-2 text-sm text-rose-900">Motivo registrado: {doc.rejection_reason}</p>}
          <div className="mt-3">{doc.has_file && !stale && !denied ? <DocumentDownloadButton documentId={doc.id} revision={doc.revision} onFailure={text => { if (alive.current && getCredentialGeneration() === generation.current) { setDocs(null);setStale(true);setMessage({title:'Descarga por confirmar',text}); } }} className="text-sm font-medium text-teal-800 underline"/> : <p className="text-xs text-slate-600">{doc.has_file ? 'Descarga pausada hasta confirmar la consulta.' : 'Archivo no informado en el registro; requiere revisión.'}</p>}</div>
        </article>)}
        {eligible && <label className="mt-4 block text-sm font-medium text-slate-700"><span className="flex items-center gap-2"><Upload aria-hidden="true" className="h-4 w-4"/>Seleccionar {DOCUMENT_LABELS[type]}</span><input aria-label={`Archivo para ${DOCUMENT_LABELS[type]}`} type="file" accept={DOCUMENT_ACCEPT} disabled={busy || stale || denied || !!pending || markerIssue} className="mt-2 block w-full min-w-0 rounded-lg border bg-white p-2 text-xs file:mr-2 file:rounded-md file:border-0 file:bg-teal-50 file:p-2 file:text-teal-900" onChange={e => { choose(type, e.currentTarget.files?.[0]); e.currentTarget.value = ''; }}/></label>}
      </section>;
            })}
    </section>}
    <Dialog open={!!selection} onOpenChange={open => { if (!open && !busy)
        setSelection(null); }}><DialogContent className="max-h-[85dvh] w-[calc(100vw-2rem)] overflow-y-auto rounded-xl sm:max-w-md"><DialogHeader><DialogTitle>Confirmar envío de documento</DialogTitle><DialogDescription>El servidor verificará el archivo. No se reemplazan documentos aprobados o pendientes. La aprobación requiere revisión del responsable.</DialogDescription></DialogHeader><p className="break-all text-sm">{selection && DOCUMENT_LABELS[selection.type]} · {selection?.file.name} · {selection?.file.size} bytes</p><DialogFooter className="gap-2"><Button variant="outline" disabled={busy} onClick={() => setSelection(null)}>Volver</Button><Button disabled={busy} onClick={() => void submit()}>Confirmar envío</Button></DialogFooter></DialogContent></Dialog>
    <Dialog open={!!message} onOpenChange={open => { if (!open)
        setMessage(null); }}><DialogContent className="max-h-[85dvh] w-[calc(100vw-2rem)] overflow-y-auto rounded-xl sm:max-w-md"><DialogHeader><DialogTitle>{message?.title}</DialogTitle><DialogDescription>{message?.text}</DialogDescription></DialogHeader><DialogFooter className="gap-2"><Button variant="outline" onClick={() => setMessage(null)}>Volver</Button><Button disabled={busy} onClick={() => void refresh()}>Consultar de nuevo</Button></DialogFooter></DialogContent></Dialog>
    <Dialog open={discard} onOpenChange={setDiscard}><DialogContent className="max-h-[85dvh] w-[calc(100vw-2rem)] overflow-y-auto rounded-xl sm:max-w-md"><DialogHeader><DialogTitle>Retirar aviso local</DialogTitle><DialogDescription>Ya consultaste la documentación. Retirar este aviso no demuestra que el envío anterior fallara, no cancela operaciones y no envía archivos. Revisa con el responsable cualquier duda antes de seleccionar otro archivo.</DialogDescription></DialogHeader><DialogFooter className="gap-2"><Button variant="outline" onClick={() => setDiscard(false)}>Conservar aviso</Button><Button disabled={busy || stale || denied || !docs} onClick={clearMarker}>Retirar solo el aviso</Button></DialogFooter></DialogContent></Dialog>
  </div></main>;
}

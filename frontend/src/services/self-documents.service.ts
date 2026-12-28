import { api } from '@/lib/api';
import { capturePrivateTask } from '@/lib/private-task';
import { validateDocumentSelection } from '@/lib/document-upload';
import { requireDocumentRevision } from '@/lib/document-revision';
export const DOCUMENT_LABELS = {
    LICENCIA: 'Licencia de conducción', DOCUMENTO_IDENTIDAD: 'Documento de identidad',
    REGISTRO_VEHICULO: 'Registro del vehículo', SEGURO: 'Seguro del vehículo',
} as const;
export type SelfDocumentType = keyof typeof DOCUMENT_LABELS;
export interface SelfDocument {
    id: string;
    type: SelfDocumentType;
    status: 'PENDIENTE' | 'APROBADO' | 'RECHAZADO';
    revision: string;
    has_file: boolean;
    rejection_reason: string | null;
    created_at: string | null;
    updated_at: string | null;
}
const invalid = (): never => { throw new Error('Documentación por confirmar'); };
const object = (value: unknown): Record<string, unknown> => value && typeof value === 'object' && !Array.isArray(value) ? value as Record<string, unknown> : invalid();
const uuid = (value: unknown): string => typeof value === 'string' && /^[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}$/i.test(value) ? value : invalid();
const kind = (value: unknown): SelfDocumentType => typeof value === 'string' && Object.hasOwn(DOCUMENT_LABELS, value) ? value as SelfDocumentType : invalid();
const nullableText = (value: unknown): string | null => value === null ? null : typeof value === 'string' ? value : invalid();
function clock(value: unknown): string | null {
    if (value === null)
        return null;
    if (typeof value !== 'string')
        return invalid();
    const m = /^(\d{4}-\d{2}-\d{2})T(\d{2}):(\d{2}):(\d{2})(?:\.\d{1,6})?(Z|[+-]\d{2}:\d{2})?$/.exec(value);
    const day = m ? Date.parse(`${m[1]}T00:00:00Z`) : NaN, normalized = m?.[5] ? value : `${value}Z`;
    if (!m || +m[2] > 23 || +m[3] > 59 || +m[4] > 59 || !Number.isFinite(day) || new Date(day).toISOString().slice(0, 10) !== m[1] || !Number.isFinite(Date.parse(normalized)))
        return invalid();
    return normalized;
}
export function readSelfDocuments(value: unknown): SelfDocument[] {
    if (!Array.isArray(value))
        return invalid();
    const ids = new Set<string>();
    return value.map(raw => {
        const row = object(raw), id = uuid(row.id), type = kind(row.type);
        if (ids.has(id) || !['PENDIENTE', 'APROBADO', 'RECHAZADO'].includes(row.status as string))
            return invalid();
        ids.add(id);
        const file = nullableText(row.file_url);
        return { id, type, status: row.status as SelfDocument['status'], revision: requireDocumentRevision(row.revision), has_file: !!file, rejection_reason: nullableText(row.rejection_reason), created_at: clock(row.created_at), updated_at: clock(row.updated_at) };
    });
}
export const selfDocuments = {
    async read(): Promise<SelfDocument[]> {
        const task = capturePrivateTask(), raw = await api.get<unknown>('/riders/me/documents');
        task.assertCurrent();
        return readSelfDocuments(raw);
    },
    async submit(type: SelfDocumentType, file: File): Promise<{
        id: string;
        type: SelfDocumentType;
        revision: string;
    }> {
        kind(type);
        validateDocumentSelection(file);
        const task = capturePrivateTask();
        const body = new FormData();
        body.append('type', type);
        body.append('file', file);
        const raw = await api.post<unknown>('/riders/me/documents/upload', body, { headers: { 'Content-Type': 'multipart/form-data' } });
        task.assertCurrent();
        const row = object(raw);
        if (row.type !== type || row.status !== 'PENDIENTE')
            return invalid();
        return { id: uuid(row.id), type, revision: requireDocumentRevision(row.revision) };
    },
};
/** Minimal per-account tab reminder; never a server receipt or upload queue. */
const key = (owner: string) => `delivery360:self-document-pending:v1:${uuid(owner)}`;
export function pendingDocument(owner: string): SelfDocumentType | null {
    const raw = sessionStorage.getItem(key(owner));
    if (raw === null)
        return null;
    const marker = object(JSON.parse(raw));
    if (marker.version !== 1)
        return invalid();
    return kind(marker.type);
}
export function beginDocument(owner: string, type: SelfDocumentType): void {
    if (sessionStorage.getItem(key(owner)) !== null)
        return invalid();
    const raw = JSON.stringify({ version: 1, type: kind(type) });
    sessionStorage.setItem(key(owner), raw);
    if (sessionStorage.getItem(key(owner)) !== raw)
        return invalid();
}
export function clearPendingDocument(owner: string): void { sessionStorage.removeItem(key(owner)); }

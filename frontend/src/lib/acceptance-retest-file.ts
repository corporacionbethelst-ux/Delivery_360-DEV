import { ACCEPTANCE_FILE_LIMIT, parseAcceptanceJson } from '@/lib/acceptance-file';
import { readLocalEvidence } from '@/lib/local-evidence-file';
import { compareAcceptanceRetest } from '@/lib/acceptance-retest';

async function observedHash(raw: string, size: number, guard: () => void) {
  guard();
  // The bounded fatal UTF-8 decoder preserves BOMs; the JSON parser rejects an exterior BOM.
  // Accepted UTF-8 text re-encodes to the exact original bytes, including JSON whitespace.
  const bytes = new TextEncoder().encode(raw);
  if (bytes.byteLength !== size || !globalThis.crypto?.subtle) throw Error('No se pudo identificar el archivo local.');
  const digest = await globalThis.crypto.subtle.digest('SHA-256', bytes);
  guard();
  return 'sha256:' + Array.from(new Uint8Array(digest), b => b.toString(16).padStart(2, '0')).join('');
}

export async function readAcceptanceRetest(before: File, after: File, beforeRevision: string, afterRevision: string, guard: () => void) {
  guard();
  if (![beforeRevision, afterRevision].every(v => /^[a-f0-9]{40}$/.test(v))
      || [before, after].some(f => !f || !Number.isSafeInteger(f.size) || f.size < 1 || f.size > ACCEPTANCE_FILE_LIMIT))
    throw Error('Selecciona dos originales acotados y sus revisiones completas.');
  const values = await Promise.all([before, after].map(async file => {
    const raw = await readLocalEvidence(file, guard);
    const value = parseAcceptanceJson(raw);
    const sha256 = await observedHash(raw, file.size, guard);
    return { value, sha256 };
  }));
  guard();
  const result = compareAcceptanceRetest(values[0].value, values[1].value, beforeRevision, afterRevision, values[0].sha256, values[1].sha256);
  guard(); return result;
}

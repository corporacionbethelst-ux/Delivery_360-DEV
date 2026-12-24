import { ACCEPTANCE_FILE_LIMIT, parseAcceptanceJson, validateAcceptanceReport } from '@/lib/acceptance-file';
import { acceptanceMatrix, MATRIX_LIMIT } from '@/lib/acceptance-matrix';

export async function readLocalEvidence(file: File, guard: () => void): Promise<string> {
  guard();
  if (!file || !Number.isSafeInteger(file.size) || file.size < 1 || file.size > ACCEPTANCE_FILE_LIMIT) throw Error('Archivo local fuera de límite.');
  let timer: ReturnType<typeof setTimeout> | undefined;
  try {
    const bytes = await Promise.race([file.arrayBuffer(), new Promise<ArrayBuffer>((_, reject) => {
      timer = setTimeout(() => reject(Error('Lectura local agotada.')), 5000);
    })]);
    guard();
    if (Object.prototype.toString.call(bytes) !== '[object ArrayBuffer]' || bytes.byteLength !== file.size) throw Error('Archivo local cambiado.');
    const raw = new TextDecoder('utf-8', {fatal: true, ignoreBOM: true}).decode(bytes);
    guard(); return raw;
  } finally { if (timer !== undefined) clearTimeout(timer); }
}

/** A batch is replaced atomically: never publish the valid subset of a rejected selection. */
export async function readAcceptanceBatch(files: File[], revision: string, guard: () => void) {
  guard();
  if (!Array.isArray(files) || files.length < 1 || files.length > MATRIX_LIMIT || !/^[a-f0-9]{40}$/.test(revision)) throw Error('Selección inválida.');
  // All sizes are checked before any potentially slow read begins.
  if (files.some(f => !f || !Number.isSafeInteger(f.size) || f.size < 1 || f.size > ACCEPTANCE_FILE_LIMIT)) throw Error('Límite de archivo excedido.');
  const reports = await Promise.all(files.map(async file => validateAcceptanceReport(parseAcceptanceJson(await readLocalEvidence(file, guard)))));
  guard(); const matrix = acceptanceMatrix(reports, revision); guard(); return matrix;
}

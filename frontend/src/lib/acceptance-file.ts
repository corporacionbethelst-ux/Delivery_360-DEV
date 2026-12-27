import { reportBaselines, makeReport, type CaseResult, type RoundContext } from '@/lib/local-acceptance';

export const ACCEPTANCE_FILE_LIMIT = 65536;
export type AcceptanceReport = ReturnType<typeof makeReport>;
export type ResumeIdentity = Pick<RoundContext, 'revision' | 'device' | 'browser' | 'operator_id' | 'operator_role'>;
const invalid = (): never => { throw Error('Informe no verificable para esta ronda. Revisa cuenta, rol, revisión, dispositivo y navegador.'); };
const keys = (value: unknown, expected: string[]): value is Record<string, unknown> =>
  !!value && typeof value === 'object' && !Array.isArray(value) && Object.keys(value).sort().join(',') === [...expected].sort().join(',');

/** Bounded v1 JSON: reject duplicate decoded keys before JSON.parse can discard them. */
export function parseAcceptanceJson(raw: string): unknown {
  if (typeof raw !== 'string' || !raw.length || new TextEncoder().encode(raw).length > ACCEPTANCE_FILE_LIMIT) return invalid();
  let at = 0, nodes = 0;
  const ws = () => { while (/[\x20\t\r\n]/.test(raw[at] ?? '') && at < raw.length) at++; };
  const string = (): string => {
    const start = at++;
    while (at < raw.length) {
      if (raw[at] === '\\') { at += 2; continue; }
      if (raw[at++] === '"') { try { return JSON.parse(raw.slice(start, at)); } catch { return invalid(); } }
    }
    return invalid();
  };
  const value = (depth: number): void => {
    if (depth > 8 || ++nodes > 1200) return invalid();
    ws(); const token = raw[at];
    if (token === '{') {
      at++; ws(); const seen = new Set<string>();
      if (raw[at] === '}') { at++; return; }
      while (at < raw.length) {
        if (raw[at] !== '"') return invalid();
        const key = string(); if (seen.has(key)) return invalid(); seen.add(key);
        ws(); if (raw[at++] !== ':') return invalid(); value(depth + 1); ws();
        if (raw[at] === '}') { at++; return; }
        if (raw[at++] !== ',') return invalid(); ws();
      }
      return invalid();
    }
    if (token === '[') {
      at++; ws(); if (raw[at] === ']') { at++; return; }
      while (at < raw.length) {
        value(depth + 1); ws(); if (raw[at] === ']') { at++; return; }
        if (raw[at++] !== ',') return invalid();
      }
      return invalid();
    }
    if (token === '"') { string(); return; }
    const literal = /^(true|false|null|0|[1-9][0-9]*)/.exec(raw.slice(at));
    if (!literal) return invalid(); at += literal[0].length;
  };
  try { value(0); ws(); if (at !== raw.length) return invalid(); return JSON.parse(raw); }
  catch { return invalid(); }
}

export function validateAcceptanceReport(data: unknown): AcceptanceReport {
  try {
    if (!keys(data, ['schema', 'format', 'catalog_schema', 'evidence_kind', 'acceptance_verified', 'changes_readiness', 'context', 'exported_at', 'results', 'counts', 'ready_for_review', 'baseline'])
        || data.schema !== 1 || data.format !== 'delivery360.local-acceptance' || typeof data.catalog_schema !== 'number'
        || !Object.hasOwn(reportBaselines, data.catalog_schema)
        || data.evidence_kind !== 'operator_declaration' || data.acceptance_verified !== false || data.changes_readiness !== false
        || !keys(data.context, ['revision', 'device', 'browser', 'operator_id', 'operator_role', 'started_at'])
        || Object.values(data.context).some(v => typeof v !== 'string') || typeof data.exported_at !== 'string'
        || !Array.isArray(data.results) || !data.results.every(r => keys(r, ['id', 'status', 'note']) && Object.values(r).every(v => typeof v === 'string')))
      return invalid();
    const normalized = makeReport(data.context as RoundContext, data.results as CaseResult[], data.exported_at);
    const declaredBaseline = reportBaselines[data.catalog_schema as number];
    if (!keys(data.counts, Object.keys(normalized.counts))) return invalid();
    const counts = data.counts;
    if (Object.entries(normalized.counts).some(([k, v]) => counts[k] !== v)
        || data.ready_for_review !== normalized.ready_for_review || !keys(data.baseline, ['verified', 'total'])
        || data.baseline.verified !== declaredBaseline.verified || data.baseline.total !== declaredBaseline.total) return invalid();
    return { ...normalized, catalog_schema: data.catalog_schema as number, baseline: { ...declaredBaseline } };
  } catch { return invalid(); }
}

export function readAcceptanceReport(raw: string, identity: ResumeIdentity): AcceptanceReport {
  if (!keys(identity, ['revision', 'device', 'browser', 'operator_id', 'operator_role']) || Object.values(identity).some(v => typeof v !== 'string')) return invalid();
  const report = validateAcceptanceReport(parseAcceptanceJson(raw));
  if (Object.entries(identity).some(([key, value]) => report.context[key as keyof RoundContext] !== value)) return invalid();
  return report;
}

export async function readAcceptanceFile(file: File, identity: ResumeIdentity, guard: () => void): Promise<AcceptanceReport> {
  guard();
  if (!file || file.size < 1 || file.size > ACCEPTANCE_FILE_LIMIT) return invalid();
  let timeout: ReturnType<typeof setTimeout> | undefined;
  let bytes: ArrayBuffer;
  try {
    bytes = await Promise.race([file.arrayBuffer(), new Promise<ArrayBuffer>((_, reject) => {
      timeout = setTimeout(() => reject(Error('Lectura local agotada.')), 5000);
    })]);
  } finally { if (timeout !== undefined) clearTimeout(timeout); }
  guard();
  if (bytes.byteLength !== file.size || bytes.byteLength > ACCEPTANCE_FILE_LIMIT) return invalid();
  let text: string;
  try { text = new TextDecoder('utf-8', { fatal: true, ignoreBOM: true }).decode(bytes); } catch { return invalid(); }
  const result = readAcceptanceReport(text, identity); guard(); return result;
}

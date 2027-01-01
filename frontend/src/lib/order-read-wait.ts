/** Read only scheduling hints. Never render an error payload or retry a write. */
export const MAX_ORDER_READ_WAIT_SECONDS = 2_147_483_647;
function header(headers: unknown, name: string): unknown {
  if (!headers || typeof headers !== "object") return undefined;
  const value = headers as Record<string, unknown> & { get?: (key: string) => unknown };
  if (typeof value.get === "function") return value.get(name);
  const key = Object.keys(value).find(key => key.toLowerCase() === name);
  return key === undefined ? undefined : value[key];
}
function httpDate(value: unknown): number | null {
  if (typeof value !== "string" || value.length > 64) return null;
  const text = value.trim();
  if (!/^[A-Z][a-z]{2}, \d{2} [A-Z][a-z]{2} \d{4} \d{2}:\d{2}:\d{2} GMT$/.test(text)) return null;
  const time = Date.parse(text);
  return Number.isFinite(time) && new Date(time).toUTCString() === text ? time : null;
}
export function orderReadWaitSeconds(error: unknown, receivedAt = Date.now()): number {
  let fallback = 0;
  try {
    const e = error as { status?: unknown; response?: { status?: unknown; headers?: unknown } } | null;
    const status = e?.response?.status ?? e?.status;
    if (status !== 429 && status !== 503) return 0;
    fallback = status === 429 ? 1 : 0;
    const raw = header(e?.response?.headers, "retry-after");
    if (typeof raw !== "string" || raw.length > 64) return fallback;
    const value = raw.trim();
    let seconds: number;
    if (/^\d{1,10}$/.test(value)) seconds = Number(value);
    else {
      const target = httpDate(value);
      const reference = httpDate(header(e?.response?.headers, "date")) ?? receivedAt;
      if (target === null || !Number.isFinite(reference)) return fallback;
      seconds = Math.max(0, Math.ceil((target - reference) / 1000));
    }
    return Number.isSafeInteger(seconds) && seconds >= 0 && seconds <= MAX_ORDER_READ_WAIT_SECONDS
      ? seconds : fallback;
  } catch { return fallback; }
}

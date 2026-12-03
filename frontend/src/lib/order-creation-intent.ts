/** Local reminder only: no payload, credentials, server receipt or idempotency key. */
export interface OrderCreationIntent {
  version: 1;
  owner: string;
  nonce: string;
}
const key = (owner: string) => {
  if (typeof owner !== "string" || !owner.trim() || owner.length > 128)
    throw Error("Cuenta no verificable.");
  return `delivery360-order-creation-review-v1:${encodeURIComponent(owner)}`;
};
export interface ReceiptedCreationIntent {
  version: 2;
  owner: string;
  request_key: string;
}
/** One shared slot prevents a new protocol from overwriting a legacy reminder. */
export function readCreationReview(owner: string) {
  const raw = creationRaw(owner);
  if (raw === null) return { raw, intent: null };
  if (raw.length > 1024) throw Error("Recordatorio no verificable.");
  const value = JSON.parse(raw);
  if (value?.version === 1) return readCreationIntent(owner);
  if (
    !value ||
    Object.keys(value).sort().join(",") !== "owner,request_key,version" ||
    value.version !== 2 ||
    value.owner !== owner ||
    typeof value.request_key !== "string" ||
    !/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(
      value.request_key,
    )
  )
    throw Error("Recordatorio no verificable.");
  return { raw, intent: value as ReceiptedCreationIntent };
}
export function saveReceiptedCreationIntent(owner: string) {
  if (creationRaw(owner) !== null) throw Error("Revisa el envío anterior.");
  const intent: ReceiptedCreationIntent = {
    version: 2,
    owner,
    request_key: crypto.randomUUID(),
  };
  const raw = JSON.stringify(intent);
  sessionStorage.setItem(key(owner), raw);
  if (readCreationReview(owner).raw !== raw)
    throw Error("No se conservó el recordatorio.");
  return { raw, intent };
}
export const creationRaw = (owner: string) =>
  sessionStorage.getItem(key(owner));
export function readCreationIntent(owner: string) {
  const raw = creationRaw(owner);
  if (raw === null) return { raw, intent: null };
  if (raw.length > 1024) throw Error("Recordatorio no verificable.");
  const value = JSON.parse(raw) as OrderCreationIntent;
  if (
    !value ||
    Object.keys(value).sort().join(",") !== "nonce,owner,version" ||
    value.version !== 1 ||
    value.owner !== owner ||
    typeof value.nonce !== "string" ||
    !/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(
      value.nonce,
    )
  )
    throw Error("Recordatorio no verificable.");
  return { raw, intent: value };
}
export function saveCreationIntent(owner: string) {
  if (creationRaw(owner) !== null) throw Error("Revisa el envío anterior.");
  const value: OrderCreationIntent = {
    version: 1,
    owner,
    nonce: crypto.randomUUID(),
  };
  const raw = JSON.stringify(value);
  sessionStorage.setItem(key(owner), raw);
  if (readCreationIntent(owner).raw !== raw)
    throw Error("No se conservó el recordatorio.");
  return raw;
}
export function clearCreationIntent(owner: string, raw: string | null) {
  if (creationRaw(owner) !== raw) throw Error("El recordatorio cambió.");
  sessionStorage.removeItem(key(owner));
  if (creationRaw(owner) !== null)
    throw Error("No se pudo cerrar el recordatorio.");
}
/** These responses reject this API operation before its transaction commits. */
export function creationRejected(error: unknown) {
  const status = (error as { response?: { status?: unknown } } | null)?.response
    ?.status;
  return (
    typeof status === "number" &&
    [400, 401, 403, 409, 422, 429].includes(status)
  );
}
export function creationRejectionMessage(error: unknown) {
  const status = (error as { response?: { status?: unknown } } | null)?.response
    ?.status;
  if (status === 401 || status === 403)
    return "La API rechazó la solicitud por acceso. Verifica tu sesión y tus permisos antes de continuar.";
  if (status === 429)
    return "La API limitó la solicitud. Espera antes de preparar un nuevo envío.";
  return "La API rechazó la solicitud. Revisa los datos y permisos antes de preparar otro envío.";
}

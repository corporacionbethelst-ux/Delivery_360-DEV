/** A fresh explicit deletion identity, generated before any network write. */
export function createZoneDeletionKey(): string {
  if (typeof globalThis.crypto?.randomUUID !== "function")
    throw new Error("No se pudo preparar la solicitud de eliminación");
  const value = globalThis.crypto.randomUUID();
  if (
    !/^[a-f0-9]{8}-[a-f0-9]{4}-4[a-f0-9]{3}-[89ab][a-f0-9]{3}-[a-f0-9]{12}$/i.test(
      value,
    )
  )
    throw new Error("No se pudo preparar la solicitud de eliminación");
  return value;
}

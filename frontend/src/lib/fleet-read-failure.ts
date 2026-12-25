/** Safe user-facing text; never render server payloads, query strings or credentials. */
export function fleetReadFailure(
  error: unknown,
  kind: "directorio" | "inventario",
) {
  try {
    const value = error as {
      status?: unknown;
      response?: { status?: unknown };
    } | null;
    const status = value?.response?.status ?? value?.status;
    if (status === 422)
      return "La consulta contiene filtros o paginación no válidos. Revisa los filtros y consulta nuevamente desde el inicio.";
    if (status === 401 || status === 403)
      return "Tu sesión no permite esta consulta. Revisa tu acceso antes de consultar de nuevo.";
  } catch {}
  return `No se pudo verificar el ${kind}. Revisa la sesión y vuelve a consultar.`;
}

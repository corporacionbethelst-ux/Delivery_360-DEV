import type { Zone, ZoneCreateInput } from "@/types/zone";

export const ZONE_COLOR_OPTIONS = [
  { hex: "#3b82f6", label: "Azul", className: "bg-blue-500" },
  { hex: "#22c55e", label: "Verde", className: "bg-green-500" },
  { hex: "#a855f7", label: "Violeta", className: "bg-purple-500" },
  { hex: "#f97316", label: "Naranja", className: "bg-orange-500" },
  { hex: "#ef4444", label: "Rojo", className: "bg-red-500" },
  { hex: "#14b8a6", label: "Turquesa", className: "bg-teal-500" },
  { hex: "#6b7280", label: "Gris", className: "bg-gray-500" },
] as const;

export interface ZoneCreateDraft {
  name: string;
  code: string;
  estimatedMinutes: string;
  priority: boolean;
  color: string;
}
export const emptyZoneCreateDraft = (): ZoneCreateDraft => ({
  name: "",
  code: "",
  estimatedMinutes: "30",
  priority: false,
  color: "#6b7280",
});
export type ZoneCreateMetadata = Required<
  Pick<
    ZoneCreateInput,
    | "name"
    | "code"
    | "estimated_time_min"
    | "is_priority"
    | "is_active"
    | "color_hex"
  >
>;
export type ZoneCreationRecord = ZoneCreateMetadata & { id: string };

/** Only operational fields are submitted. Exact tariffs and bonus factors stay separate. */
export function prepareZoneCreate(draft: ZoneCreateDraft): ZoneCreateMetadata {
  const name = draft.name.trim(),
    code = draft.code.trim().toUpperCase();
  if (!name || !code)
    throw new Error("El nombre y el código son obligatorios.");
  if (name.length > 100 || code.length > 20)
    throw new Error(
      "El nombre admite hasta 100 caracteres y el código hasta 20.",
    );
  const minutes = Number(draft.estimatedMinutes);
  if (
    !draft.estimatedMinutes.trim() ||
    !Number.isInteger(minutes) ||
    minutes < 1 ||
    minutes > 240
  )
    throw new Error(
      "El tiempo estimado debe ser un entero entre 1 y 240 minutos.",
    );
  const color = draft.color.trim().toLowerCase();
  if (!/^#[0-9a-f]{6}$/.test(color))
    throw new Error("Selecciona un color válido para la zona.");
  if (typeof draft.priority !== "boolean")
    throw new Error("Revisa la prioridad de la zona.");
  return {
    name,
    code,
    estimated_time_min: minutes,
    is_priority: draft.priority,
    is_active: true,
    color_hex: color,
  };
}

/** Bind the HTTP acknowledgement to every submitted value; a catalog search is not a receipt. */
export function readZoneCreateAcknowledgement(
  value: unknown,
  payload: ZoneCreateMetadata,
): ZoneCreationRecord {
  const invalid = () => new Error("Registro de zona no confirmado");
  if (!value || typeof value !== "object" || Array.isArray(value))
    throw invalid();
  const row = value as Record<string, unknown>;
  if (
    typeof row.id !== "string" ||
    !/^[a-f0-9]{8}-[a-f0-9]{4}-[1-5][a-f0-9]{3}-[89ab][a-f0-9]{3}-[a-f0-9]{12}$/i.test(
      row.id,
    )
  )
    throw invalid();
  for (const [key, expected] of Object.entries(payload))
    if (row[key] !== expected) throw invalid();
  return { id: row.id, ...payload };
}

/** Preserve unknown counts and legacy monetary fields, while keeping the loaded list safe to render. */
export function readZoneCatalog(value: unknown): Zone[] {
  if (!Array.isArray(value) || value.length > 100)
    throw new Error("Catálogo de zonas no confirmado");
  const ids = new Set<string>();
  return value.map((item) => {
    if (!item || typeof item !== "object" || Array.isArray(item))
      throw new Error("Zona no confirmada");
    const row = item as Record<string, unknown>;
    if (
      typeof row.id !== "string" ||
      !row.id.trim() ||
      ids.has(row.id) ||
      typeof row.name !== "string" ||
      !row.name.trim() ||
      typeof row.code !== "string" ||
      !row.code.trim() ||
      typeof row.is_active !== "boolean" ||
      typeof row.is_priority !== "boolean" ||
      typeof row.color_hex !== "string" ||
      !Number.isFinite(row.estimated_time_min)
    )
      throw new Error("Zona no confirmada");
    ids.add(row.id);
    return { ...row } as unknown as Zone;
  });
}

import { api } from "@/lib/api";
import {
  directoryQuery,
  directoryCursor,
  readDirectory,
  type DirectoryQuery,
} from "@/lib/rider-directory";
export async function fetchRiderDirectory(
  query: DirectoryQuery,
  cursor: string | null = null,
  signal?: AbortSignal,
) {
  const q = directoryQuery(query),
    position = directoryCursor(cursor);
  return readDirectory(
    await api.get<unknown>("/riders/directory", {
      params: { ...q, limit: 50, ...(position ? { cursor: position } : {}) },
      signal,
    }),
    q,
    50,
  );
}

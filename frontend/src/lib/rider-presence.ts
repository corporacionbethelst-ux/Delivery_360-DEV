/** One browser connection intent. Server ownership/document checks remain authoritative. */
export type PresencePhase =
  | "offline"
  | "paused"
  | "connecting"
  | "online"
  | "disconnecting"
  | "unconfirmed";
export interface PresenceState {
  phase: PresencePhase;
  locationError: string | null;
}
interface PresenceDependencies {
  geolocation?: Pick<Geolocation, "getCurrentPosition" | "watchPosition" | "clearWatch">;
  sendHeartbeat: (lat: number, lng: number) => Promise<void>;
  setOffline: () => Promise<unknown>;
  isCurrent: () => boolean;
  now: () => number;
  publish: (state: PresenceState) => void;
}
export const RIDER_HEARTBEAT_INTERVAL_MS = 15000;
const initialOptions: PositionOptions = {
  enableHighAccuracy: true, timeout: 20000, maximumAge: 30000,
};
const fallbackOptions: PositionOptions = {
  enableHighAccuracy: false, timeout: 15000, maximumAge: 120000,
};
const codeOf = (error: unknown): number | undefined =>
  error && typeof error === "object" && "code" in error
    ? (error as { code?: number }).code : undefined;
function geoMessage(error: unknown): string {
  switch (codeOf(error)) {
    case 1: return "Permiso de ubicación denegado. Actívalo para conectarte.";
    case 2: return "No se pudo obtener ubicación. Verifica GPS o datos.";
    case 3: return "La ubicación tardó demasiado. Intenta nuevamente.";
    default: return "Error al obtener ubicación.";
  }
}

export class RiderPresence {
  private state: PresenceState = { phase: "offline", locationError: null };
  private revision = 0;
  private disposed = false;
  private busy = false;
  private watchId: number | null = null;
  private flight: Promise<void> | null = null;
  private lastStartedAt: number | null = null;

  constructor(private readonly deps: PresenceDependencies, initiallyOnline = false) {
    if (initiallyOnline) this.state = { phase: "paused", locationError: null };
  }

  private current(ticket = this.revision): boolean {
    return !this.disposed && ticket === this.revision && this.deps.isCurrent();
  }
  private publish(patch: Partial<PresenceState>): void {
    if (!this.current()) return;
    this.state = { ...this.state, ...patch };
    this.deps.publish({ ...this.state });
  }
  private clearWatch(): void {
    const id = this.watchId;
    this.watchId = null;
    if (id !== null) {
      try { this.deps.geolocation?.clearWatch(id); } catch { /* Retire callbacks even if browser cleanup fails. */ }
    }
  }
  dispose(): void {
    this.disposed = true;
    ++this.revision;
    this.clearWatch();
    // Never send a compensating write with another account's credentials.
  }

  async toggle(): Promise<void> {
    if (!this.current() || this.busy) return;
    if (this.state.phase === "offline" || this.state.phase === "paused") await this.connect();
    else await this.disconnect();
  }

  /** Reading an online profile never starts GPS or changes server availability. */
  async goOffline(): Promise<void> {
    if (!this.current() || this.busy || this.state.phase === "offline") return;
    await this.disconnect();
  }

  async connect(): Promise<void> {
    if (!this.current() || this.busy || (this.state.phase !== "offline" && this.state.phase !== "paused")) return;
    const ticket = ++this.revision;
    this.busy = true;
    this.publish({ phase: "connecting", locationError: null });
    try {
      const geo = this.deps.geolocation;
      if (!geo) {
        this.publish({ locationError: "Geolocalización no soportada" });
        await this.disconnect();
        return;
      }
      let position: GeolocationPosition;
      const getPosition = (options: PositionOptions) =>
        new Promise<GeolocationPosition>((resolve, reject) =>
          geo.getCurrentPosition(resolve, reject, options),
        );
      try {
        position = await getPosition(initialOptions);
      } catch (error) {
        if (!this.current(ticket)) return;
        if (codeOf(error) !== 3) throw error;
        position = await getPosition(fallbackOptions);
      }
      if (!this.current(ticket)) return;
      const ok = await this.heartbeat(position, ticket, true);
      if (!this.current(ticket)) return;
      if (!ok) {
        this.publish({ phase: "offline" });
        return;
      }
      this.publish({ phase: "online" });
      const id = geo.watchPosition(
        (next) => { void this.heartbeat(next, ticket); },
        (error) => {
          if (!this.current(ticket)) return;
          this.publish({ locationError: geoMessage(error) });
          void this.disconnect();
        },
        initialOptions,
      );
      // A browser callback may already have retired this intent before returning its ID.
      if (this.current(ticket)) this.watchId = id;
      else {
        try { geo.clearWatch(id); } catch { /* Already retired. */ }
      }
    } catch (error) {
      if (!this.current(ticket)) return;
      this.publish({ locationError: geoMessage(error) });
      await this.disconnect();
    } finally {
      if (this.current(ticket)) {
        this.busy = false;
      }
    }
  }

  private async heartbeat(position: GeolocationPosition, ticket: number, force = false): Promise<boolean> {
    if (!this.current(ticket) || this.flight) return false;
    const now = this.deps.now();
    if (!force && this.lastStartedAt !== null && now - this.lastStartedAt < RIDER_HEARTBEAT_INTERVAL_MS) return false;
    // Reserve before HTTP, including failed/429 requests; do not queue stale coordinates.
    this.lastStartedAt = now;
    const work = Promise.resolve().then(() => {
      if (this.current(ticket)) {
        return this.deps.sendHeartbeat(position.coords.latitude, position.coords.longitude);
      }
    });
    this.flight = work;
    let failed = false, failure: unknown;
    try { await work; }
    catch (error) { failed = true; failure = error; }
    finally { if (this.flight === work) this.flight = null; }
    if (!this.current(ticket)) return false;
    if (failed) {
      const status = (failure as { response?: { status?: number } } | null)?.response?.status;
      this.publish({ locationError: status === 429
        ? "Demasiadas solicitudes. Espera."
        : "Error al actualizar ubicación." });
      if (status !== 429) await this.disconnect();
      return false;
    }
    this.publish({ locationError: null });
    return true;
  }

  private async disconnect(): Promise<void> {
    if (!this.current() || this.state.phase === "disconnecting") return;
    const ticket = ++this.revision;
    this.busy = true;
    this.clearWatch();
    this.publish({ phase: "disconnecting" });
    // Drain the HTTP promise, never its wrapper (which can itself request offline).
    await this.flight?.catch(() => undefined);
    if (!this.current(ticket)) return;
    try {
      const result = await this.deps.setOffline();
      if (!this.current(ticket)) return;
      if (!result || typeof result !== "object" || !("is_online" in result) || result.is_online !== false) {
        throw new Error("Offline acknowledgement was not confirmed");
      }
      this.publish({ phase: "offline", locationError: null });
    } catch {
      if (this.current(ticket)) this.publish({
        phase: "unconfirmed",
        locationError: "No se pudo confirmar la desconexión. Vuelve a intentarlo.",
      });
    } finally {
      if (this.current(ticket)) this.busy = false;
    }
  }
}

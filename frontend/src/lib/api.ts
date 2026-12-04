import type { UserSession } from "@/types/nexus";

export function getApiBase(): string {
  if (typeof window !== "undefined" && window.location.port === "3000") {
    return "http://127.0.0.1:8080";
  }
  return "";
}

export function getStoredSession(): UserSession | null {
  if (typeof window === "undefined") return null;
  try {
    const raw = localStorage.getItem("nexuscore_user");
    return raw ? (JSON.parse(raw) as UserSession) : null;
  } catch {
    return null;
  }
}

export function saveStoredSession(session: UserSession | null): void {
  if (typeof window === "undefined") return;
  if (session) {
    localStorage.setItem("nexuscore_user", JSON.stringify(session));
  } else {
    localStorage.removeItem("nexuscore_user");
  }
}

export async function apiFetch<T>(
  path: string,
  options: RequestInit = {}
): Promise<T> {
  const session = getStoredSession();
  const headers = new Headers(options.headers || {});
  if (!headers.has("Content-Type") && !(options.body instanceof FormData)) {
    headers.set("Content-Type", "application/json");
  }
  if (session?.access_token) {
    headers.set("Authorization", `Bearer ${session.access_token}`);
  }

  const res = await fetch(`${getApiBase()}${path}`, {
    ...options,
    headers,
  });

  if (!res.ok) {
    let errMsg = `HTTP ${res.status}`;
    try {
      const errData = await res.json();
      errMsg = errData.detail || errData.message || errMsg;
    } catch {
      const txt = await res.text();
      if (txt) errMsg = txt;
    }
    throw new Error(errMsg);
  }

  return res.json() as Promise<T>;
}

class SoundEffects {
  private muted = false;
  private ctx: AudioContext | null = null;

  private ensureContext(): AudioContext | null {
    if (typeof window === "undefined" || this.muted) return null;
    if (!this.ctx) {
      const AudioCtx = window.AudioContext || (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext;
      if (AudioCtx) this.ctx = new AudioCtx();
    }
    if (this.ctx && this.ctx.state === "suspended") {
      this.ctx.resume().catch(() => {});
    }
    return this.ctx;
  }

  toggleMute(): boolean {
    this.muted = !this.muted;
    return this.muted;
  }

  isMuted(): boolean {
    return this.muted;
  }

  playTone(freq: number, duration = 0.08, type: OscillatorType = "sine", gainVal = 0.04) {
    const ctx = this.ensureContext();
    if (!ctx) return;
    try {
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();
      osc.type = type;
      osc.frequency.setValueAtTime(freq, ctx.currentTime);
      gain.gain.setValueAtTime(gainVal, ctx.currentTime);
      gain.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + duration);
      osc.connect(gain);
      gain.connect(ctx.destination);
      osc.start();
      osc.stop(ctx.currentTime + duration);
    } catch {
      // Ignore audio errors when user hasn't interacted yet
    }
  }

  playClick() {
    this.playTone(620, 0.05, "sine", 0.03);
  }

  playSuccess() {
    this.playTone(523.25, 0.08, "triangle", 0.04);
    setTimeout(() => this.playTone(659.25, 0.12, "triangle", 0.04), 70);
  }

  playWarning() {
    this.playTone(320, 0.14, "sawtooth", 0.035);
  }
}

export const soundFX = new SoundEffects();

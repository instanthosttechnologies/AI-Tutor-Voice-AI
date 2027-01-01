/**
 * Real Backend Voice WebSocket Client (Step 08.7 Full Audio & Streaming Fix).
 *
 * Connects directly to the FastAPI endpoint:
 *   ws://<host>:8005/api/v1/ws/voice/{session_id}
 *
 * Features:
 * - Gapless streaming PCM playback queue (nextPlayTime scheduling, no chunk clobbering)
 * - 16 kHz pcm_s16le microphone uplink helper (sendAudioChunk)
 * - Synchronous AudioContext unlock for browser autoplay policy compliance
 * - Live user_transcript, partial_turn/turn_complete assistant_response, and turn_audio_complete handling
 * - Clean interruption, pause/resume, disconnect, and resource disposal
 */
import type { AudioVisemeEngine } from "../engines/AudioVisemeEngine";
import type { AuthClient } from "./AuthClient";

export interface BackendAssistantPayload {
  event: "assistant_response";
  session_id: string;
  answer?: string;
  response?: string;
  text?: string;
  language?: string;
  mode?: string;
  product?: string;
  topic?: string;
  is_final?: boolean;
  partial_turn?: boolean;
  turn_complete?: boolean;
  turn_id?: string | null;
  sources?: unknown[];
  suggested_options?: string[];
  [key: string]: unknown;
}

export interface BackendUserTranscriptPayload {
  event: "user_transcript";
  session_id: string;
  text?: string;
  is_final?: boolean;
  turn_id?: string | null;
  language?: string;
  [key: string]: unknown;
}

export interface TutorWsCallbacks {
  onOpen?: (sessionId: string) => void;
  onSessionStarted?: (payload: Record<string, unknown>) => void;
  onThinking?: (sessionId: string) => void;
  onUserTranscript?: (payload: BackendUserTranscriptPayload) => void;
  onAssistantResponse?: (payload: BackendAssistantPayload) => void;
  onTurnAudioComplete?: (payload: Record<string, unknown>) => void;
  onAudioPlaybackStart?: (durationMs: number) => void;
  onAudioPlaybackEnd?: () => void;
  onInterrupted?: (sessionId: string) => void;
  onSessionEnded?: (sessionId: string) => void;
  onError?: (message: string) => void;
  onClose?: (code: number) => void;
}

export function decodePcm16LeBase64ToFloat32(b64: string): Float32Array {
  const binary = atob(b64);
  const byteLen = binary.length;
  const sampleCount = Math.floor(byteLen / 2);
  const out = new Float32Array(sampleCount);
  for (let i = 0; i < sampleCount; i++) {
    const lo = binary.charCodeAt(i * 2);
    const hi = binary.charCodeAt(i * 2 + 1);
    let val = (hi << 8) | lo;
    if (val >= 0x8000) val -= 0x10000;
    out[i] = val / 32768.0;
  }
  return out;
}

/**
 * Downsamples Float32 mono microphone samples from inputRate (e.g. 48000 Hz)
 * to targetRate (16000 Hz) and encodes as base64 signed 16-bit little-endian PCM.
 */
export function encodeFloat32ToPcm16LeBase64(
  samples: Float32Array,
  inputRate: number,
  targetRate = 16000
): string {
  const ratio = inputRate > 0 && targetRate > 0 ? inputRate / targetRate : 1;
  const outLen = Math.max(1, Math.floor(samples.length / ratio));
  const bytes = new Uint8Array(outLen * 2);
  const view = new DataView(bytes.buffer);
  for (let i = 0; i < outLen; i++) {
    const srcIdx = Math.min(samples.length - 1, Math.floor(i * ratio));
    const clamped = Math.max(-1, Math.min(1, samples[srcIdx]));
    const int16 = clamped < 0 ? Math.round(clamped * 32768) : Math.round(clamped * 32767);
    view.setInt16(i * 2, int16, true);
  }
  let binary = "";
  const chunkSize = 0x8000;
  for (let i = 0; i < bytes.length; i += chunkSize) {
    binary += String.fromCharCode(...bytes.subarray(i, i + chunkSize));
  }
  return btoa(binary);
}

export class TutorVoiceWebSocketClient {
  private readonly baseUrl: string;
  private readonly visemeEngine: AudioVisemeEngine;
  private readonly callbacks: TutorWsCallbacks;
  private readonly authClient?: AuthClient;

  private ws: WebSocket | null = null;
  private sessionId: string | null = null;
  private audioCtx: AudioContext | null = null;
  private analyser: AnalyserNode | null = null;
  private scheduledSources = new Set<AudioBufferSourceNode>();
  private nextPlayTime = 0;
  private isPlayingQueue = false;
  private connecting = false;
  private paused = false;
  private greetingSent = false;

  constructor(
    visemeEngine: AudioVisemeEngine,
    callbacks: TutorWsCallbacks,
    baseUrl = "ws://127.0.0.1:8005/api/v1/ws/voice",
    authClient?: AuthClient
  ) {
    this.visemeEngine = visemeEngine;
    this.callbacks = callbacks;
    this.baseUrl = baseUrl.replace(/\/+$/, "");
    this.authClient = authClient;
  }

  public isConnected(): boolean {
    return this.ws !== null && this.ws.readyState === WebSocket.OPEN;
  }

  public getSessionId(): string | null {
    return this.sessionId;
  }

  public unlockAudio(): void {
    const ctx = this.ensureAudioContext();
    if (ctx && ctx.state === "suspended") {
      ctx.resume().catch(() => {});
    }
  }

  public async connect(sessionId: string, explicitTicket?: string): Promise<boolean> {
    if (this.connecting || this.isConnected()) {
      return this.isConnected();
    }
    this.connecting = true;
    this.sessionId = sessionId;
    this.paused = false;
    this.greetingSent = false;

    let query = "";
    if (explicitTicket) {
      query = `?ticket=${encodeURIComponent(explicitTicket)}`;
    } else if (this.authClient && this.authClient.isAuthenticated()) {
      try {
        const ticketRes = await this.authClient.requestWsTicket(sessionId);
        query = `?ticket=${encodeURIComponent(ticketRes.ticket)}`;
      } catch (err) {
        this.connecting = false;
        this.callbacks.onError?.(`WebSocket ticket acquisition failed: ${String(err)}`);
        return false;
      }
    }

    return new Promise<boolean>((resolve) => {
      try {
        const socket = new WebSocket(`${this.baseUrl}/${encodeURIComponent(sessionId)}${query}`);
        this.ws = socket;

        socket.onopen = () => {
          this.connecting = false;
          this.callbacks.onOpen?.(sessionId);
          resolve(true);
        };

        socket.onmessage = (evt) => {
          try {
            const payload = JSON.parse(String(evt.data));
            this.handleIncoming(payload);
          } catch {
            this.callbacks.onError?.("Invalid JSON payload received from voice WebSocket.");
          }
        };

        socket.onerror = () => {
          this.connecting = false;
          this.callbacks.onError?.("WebSocket connection error (backend unreachable or refused).");
          resolve(false);
        };

        socket.onclose = (ev) => {
          this.connecting = false;
          this.stopPlayback();
          this.ws = null;
          this.callbacks.onClose?.(ev.code);
        };
      } catch (err) {
        this.connecting = false;
        this.callbacks.onError?.(`WebSocket init failed: ${String(err)}`);
        resolve(false);
      }
    });
  }

  private handleIncoming(payload: Record<string, unknown>): void {
    const ev = String(payload.event ?? "");
    const sid = String(payload.session_id ?? this.sessionId ?? "");

    if (ev === "session_started") {
      this.callbacks.onSessionStarted?.(payload);
    } else if (ev === "thinking") {
      this.callbacks.onThinking?.(sid);
    } else if (ev === "user_transcript") {
      this.callbacks.onUserTranscript?.(payload as BackendUserTranscriptPayload);
    } else if (ev === "assistant_response") {
      this.callbacks.onAssistantResponse?.(payload as BackendAssistantPayload);
    } else if (ev === "turn_audio_complete") {
      this.callbacks.onTurnAudioComplete?.(payload);
    } else if (ev === "audio_output") {
      const b64 = String(payload.audio_b64 ?? "");
      const sr = Number(payload.sample_rate ?? 24000);
      if (b64 && !this.paused) {
        this.enqueuePcmBase64(b64, sr);
      }
    } else if (ev === "interrupted") {
      this.stopPlayback();
      this.callbacks.onInterrupted?.(sid);
    } else if (ev === "session_ended") {
      this.stopPlayback();
      this.callbacks.onSessionEnded?.(sid);
    } else if (ev === "error") {
      this.callbacks.onError?.(String(payload.message ?? "Backend voice error."));
    }
  }

  private ensureAudioContext(): AudioContext | null {
    if (typeof window === "undefined") return null;
    if (!this.audioCtx || this.audioCtx.state === "closed") {
      const Ctx =
        window.AudioContext ||
        (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext;
      this.audioCtx = new Ctx();
      this.analyser = this.visemeEngine.attachToContext(this.audioCtx);
      this.analyser.connect(this.audioCtx.destination);
    }
    return this.audioCtx;
  }

  /**
   * Gapless jitter-buffered playback scheduler for streaming PCM chunks.
   * Never cancels an earlier chunk that is still playing or queued.
   */
  private enqueuePcmBase64(b64: string, sampleRate: number): void {
    try {
      const ctx = this.ensureAudioContext();
      if (!ctx || !this.analyser) return;
      if (ctx.state === "suspended") {
        ctx.resume().catch(() => {});
      }
      const samples = decodePcm16LeBase64ToFloat32(b64);
      if (samples.length === 0) return;
      const buffer = ctx.createBuffer(1, samples.length, sampleRate);
      buffer.getChannelData(0).set(samples);

      const src = ctx.createBufferSource();
      src.buffer = buffer;
      src.connect(this.analyser);

      const startAt = Math.max(ctx.currentTime + 0.04, this.nextPlayTime);
      this.nextPlayTime = startAt + buffer.duration;
      this.scheduledSources.add(src);

      if (!this.isPlayingQueue) {
        this.isPlayingQueue = true;
        this.callbacks.onAudioPlaybackStart?.(buffer.duration * 1000);
      }

      src.onended = () => {
        this.scheduledSources.delete(src);
        try {
          src.disconnect();
        } catch {
          // ignore
        }
        if (this.scheduledSources.size === 0 && this.isPlayingQueue) {
          this.isPlayingQueue = false;
          this.nextPlayTime = 0;
          this.visemeEngine.reset();
          this.callbacks.onAudioPlaybackEnd?.();
        }
      };

      src.start(startAt);
    } catch {
      this.callbacks.onError?.("Audio playback failed in browser.");
    }
  }

  public sendAudioChunk(audioB64: string, sampleRate = 16000): boolean {
    if (!this.isConnected() || this.paused || !audioB64) return false;
    this.ws!.send(JSON.stringify({ type: "audio_input", audio_b64: audioB64, sample_rate: sampleRate }));
    return true;
  }

  public triggerGreeting(): boolean {
    if (!this.isConnected() || this.greetingSent) return false;
    this.greetingSent = true;
    this.ws!.send(JSON.stringify({ type: "trigger_greeting" }));
    return true;
  }

  public sendTextQuestion(text: string, language?: string, mode = "guided"): boolean {
    if (!this.isConnected() || !text.trim()) return false;
    this.ws!.send(JSON.stringify({ type: "text_input", text: text.trim(), language, mode }));
    return true;
  }

  public setLanguage(language: string): boolean {
    if (!this.isConnected()) return false;
    this.ws!.send(JSON.stringify({ type: "set_language", language }));
    return true;
  }

  public sendInterrupt(): boolean {
    this.stopPlayback();
    if (!this.isConnected()) return false;
    this.ws!.send(JSON.stringify({ type: "interrupt" }));
    return true;
  }

  public setPaused(paused: boolean): void {
    this.paused = paused;
    if (paused) {
      this.stopPlayback();
    }
    if (this.isConnected()) {
      this.ws!.send(JSON.stringify({ type: paused ? "pause" : "resume", paused }));
    }
  }

  public stopPlayback(): void {
    this.scheduledSources.forEach((src) => {
      try {
        src.onended = null;
        src.stop();
        src.disconnect();
      } catch {
        // already stopped
      }
    });
    this.scheduledSources.clear();
    this.nextPlayTime = 0;
    this.isPlayingQueue = false;
    this.visemeEngine.reset();
  }

  public endSession(): void {
    this.stopPlayback();
    if (this.ws) {
      try {
        if (this.ws.readyState === WebSocket.OPEN) {
          this.ws.send(JSON.stringify({ type: "end_session" }));
        }
        this.ws.close();
      } catch {
        // ignore
      }
      this.ws = null;
    }
    if (this.audioCtx) {
      this.visemeEngine.disconnect();
      this.audioCtx.close().catch(() => {});
      this.audioCtx = null;
      this.analyser = null;
    }
    this.sessionId = null;
    this.connecting = false;
  }
}

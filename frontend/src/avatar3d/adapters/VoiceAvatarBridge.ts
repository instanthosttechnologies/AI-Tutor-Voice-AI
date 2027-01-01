/**
 * Voice-to-Avatar Event Bridge (Step 03 Functional Completion).
 * Character-independent adapter bridging Amazon Nova Sonic / mock voice WebSocket events
 * to AvatarAnimationController with:
 * - Duplicate event ID deduplication (bounded ring)
 * - Stale sequence number rejection
 * - Bounded pending event queue
 * - Audio-clock-primary sync & latency/drift measurement
 * - Timeout, error, interruption & clean session termination
 */
import type { AvatarAnimationController } from "../engines/AvatarAnimationController";
import type { AvatarLifecycleState } from "../types/avatar.types";

export type VoiceEventType =
  | "session_started"
  | "greeting_complete"
  | "tool_call_start"
  | "tool_call_complete"
  | "speaking_start"
  | "audio_chunk"
  | "speaking_end"
  | "interrupted"
  | "paused"
  | "resumed"
  | "timeout"
  | "error"
  | "closed";

export interface VoiceBridgeEvent {
  type: VoiceEventType;
  eventId?: string;
  seq?: number;
  timestampMs?: number;
  audioLevel?: number;
  lowEnergy?: number;
  midEnergy?: number;
  highEnergy?: number;
  language?: "en" | "hi" | "hinglish";
}

export interface BridgeMetrics {
  processedEvents: number;
  droppedDuplicate: number;
  droppedStale: number;
  droppedOverflow: number;
  lastAudioToMouthLatencyMs: number;
  lastInterruptionLatencyMs: number;
  maxDriftMs: number;
  queueDepth: number;
  sessionActive: boolean;
  lastError: string | null;
}

export class VoiceAvatarBridge {
  private readonly controller: AvatarAnimationController;
  private readonly maxQueueSize: number;
  private readonly maxSeenIds: number;
  private readonly staleDriftMs: number;

  private seenIds: string[] = [];
  private seenSet = new Set<string>();
  private lastSeq = -1;
  private audioQueue: VoiceBridgeEvent[] = [];
  private audioClockMs = 0;
  private sessionActive = false;
  private lastError: string | null = null;

  private processedEvents = 0;
  private droppedDuplicate = 0;
  private droppedStale = 0;
  private droppedOverflow = 0;
  private lastAudioToMouthLatencyMs = 0;
  private lastInterruptionLatencyMs = 0;
  private maxDriftMs = 0;

  constructor(
    controller: AvatarAnimationController,
    opts?: { maxQueueSize?: number; maxSeenIds?: number; staleDriftMs?: number }
  ) {
    this.controller = controller;
    this.maxQueueSize = opts?.maxQueueSize ?? 32;
    this.maxSeenIds = opts?.maxSeenIds ?? 128;
    this.staleDriftMs = opts?.staleDriftMs ?? 120;
  }

  public handleEvent(evt: VoiceBridgeEvent, nowMs: number = Date.now()): AvatarLifecycleState {
    // 1. Deduplicate by eventId
    if (evt.eventId) {
      if (this.seenSet.has(evt.eventId)) {
        this.droppedDuplicate++;
        return this.controller.stateMachine.state;
      }
      this.seenSet.add(evt.eventId);
      this.seenIds.push(evt.eventId);
      if (this.seenIds.length > this.maxSeenIds) {
        const old = this.seenIds.shift();
        if (old) this.seenSet.delete(old);
      }
    }

    // 2. Reject stale out-of-order sequence events (except terminal/interruption safety events)
    const bypassSeq = evt.type === "interrupted" || evt.type === "closed" || evt.type === "timeout" || evt.type === "error";
    if (!bypassSeq && evt.seq !== undefined) {
      if (evt.seq <= this.lastSeq) {
        this.droppedStale++;
        return this.controller.stateMachine.state;
      }
      this.lastSeq = evt.seq;
    }

    this.processedEvents++;
    const evtTs = evt.timestampMs ?? nowMs;

    switch (evt.type) {
      case "session_started":
        this.sessionActive = true;
        this.lastError = null;
        this.audioQueue.length = 0;
        return this.controller.transition("START_CALL");

      case "greeting_complete":
        return this.controller.transition("LISTENING");

      case "tool_call_start":
        this.audioQueue.length = 0;
        return this.controller.transition("THINKING");

      case "tool_call_complete":
      case "speaking_start":
        return this.controller.transition("SPEAKING");

      case "audio_chunk": {
        if (!this.sessionActive || this.controller.stateMachine.state !== "SPEAKING") {
          this.droppedStale++;
          return this.controller.stateMachine.state;
        }
        const drift = Math.abs(nowMs - evtTs);
        if (evt.timestampMs !== undefined && nowMs - evtTs > this.staleDriftMs) {
          this.droppedStale++;
          return this.controller.stateMachine.state;
        }
        if (drift > this.maxDriftMs && evt.timestampMs !== undefined) {
          this.maxDriftMs = drift;
        }
        if (this.audioQueue.length >= this.maxQueueSize) {
          this.audioQueue.shift();
          this.droppedOverflow++;
        }
        this.audioQueue.push(evt);
        this.controller.visemeEngine.evaluateFromLevels(
          evt.audioLevel ?? 0,
          evt.lowEnergy ?? 0,
          evt.midEnergy ?? 0,
          evt.highEnergy ?? 0,
          true
        );
        this.lastAudioToMouthLatencyMs = Math.max(0, nowMs - evtTs);
        return this.controller.stateMachine.state;
      }

      case "speaking_end":
        this.audioQueue.length = 0;
        return this.controller.transition("LISTENING");

      case "interrupted": {
        const t0 = nowMs;
        this.audioQueue.length = 0;
        const st = this.controller.transition("INTERRUPTED");
        this.lastInterruptionLatencyMs = Math.max(0, Date.now() - t0);
        return st;
      }

      case "paused":
        return this.controller.transition("PAUSED");

      case "resumed":
        return this.controller.transition("RESUMED");

      case "timeout":
        this.lastError = "session_timeout";
        this.sessionActive = false;
        this.audioQueue.length = 0;
        return this.controller.transition("END_CALL");

      case "error":
        this.lastError = "voice_stream_error";
        this.audioQueue.length = 0;
        return this.controller.transition("END_CALL");

      case "closed":
        this.sessionActive = false;
        this.audioQueue.length = 0;
        this.lastSeq = -1;
        return this.controller.transition("END_CALL");
    }
  }

  public advanceAudioClock(clockMs: number): void {
    this.audioClockMs = clockMs;
    while (this.audioQueue.length > 0) {
      const head = this.audioQueue[0];
      if (head.timestampMs !== undefined && this.audioClockMs - head.timestampMs > this.staleDriftMs) {
        this.audioQueue.shift();
        this.droppedStale++;
      } else {
        break;
      }
    }
  }

  public consumeQueuedAudio(): VoiceBridgeEvent | null {
    return this.audioQueue.shift() ?? null;
  }

  public getMetrics(): BridgeMetrics {
    return {
      processedEvents: this.processedEvents,
      droppedDuplicate: this.droppedDuplicate,
      droppedStale: this.droppedStale,
      droppedOverflow: this.droppedOverflow,
      lastAudioToMouthLatencyMs: Math.round(this.lastAudioToMouthLatencyMs * 100) / 100,
      lastInterruptionLatencyMs: Math.round(this.lastInterruptionLatencyMs * 100) / 100,
      maxDriftMs: Math.round(this.maxDriftMs * 100) / 100,
      queueDepth: this.audioQueue.length,
      sessionActive: this.sessionActive,
      lastError: this.lastError,
    };
  }

  public resetSession(): void {
    this.audioQueue.length = 0;
    this.seenIds.length = 0;
    this.seenSet.clear();
    this.lastSeq = -1;
    this.audioClockMs = 0;
    this.sessionActive = false;
    this.lastError = null;
    this.controller.resetAll();
    this.controller.stateMachine.reset();
  }
}

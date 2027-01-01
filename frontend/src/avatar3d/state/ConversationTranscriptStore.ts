/**
 * Session-scoped Live Conversation Transcript Store (Step 04 Continuation).
 *
 * Guarantees:
 * - In-place partial -> finalized replacement (never duplicates bubbles for partial text)
 * - Session ID isolation (rejects stale events from previous sessions)
 * - Event ID deduplication (bounded ring)
 * - Out-of-order sequence rejection
 * - Preserves completed messages after endSession() for user review
 * - Bounded message & event history
 */

export type TranscriptSpeaker = "user" | "tutor" | "system";

export interface TranscriptMessage {
  id: string;
  sessionId: string;
  speaker: TranscriptSpeaker;
  text: string;
  timestamp: string;
  isFinal: boolean;
  interrupted?: boolean;
  language?: string;
}

export interface TranscriptUpsertInput {
  id: string;
  sessionId: string;
  speaker: TranscriptSpeaker;
  text: string;
  eventId?: string;
  seq?: number;
  timestamp?: string;
  isFinal: boolean;
  interrupted?: boolean;
  language?: string;
}

export interface TranscriptStoreStats {
  sessionId: string | null;
  messageCount: number;
  droppedDuplicate: number;
  droppedStaleSession: number;
  droppedStaleSeq: number;
}

export class ConversationTranscriptStore {
  private readonly maxMessages: number;
  private readonly maxSeenIds: number;

  private activeSessionId: string | null = null;
  private sessionActive = false;
  private messages: TranscriptMessage[] = [];
  private seenIds: string[] = [];
  private seenSet = new Set<string>();
  private lastSeqByMessage = new Map<string, number>();

  public droppedDuplicate = 0;
  public droppedStaleSession = 0;
  public droppedStaleSeq = 0;

  constructor(opts?: { maxMessages?: number; maxSeenIds?: number }) {
    this.maxMessages = opts?.maxMessages ?? 200;
    this.maxSeenIds = opts?.maxSeenIds ?? 256;
  }

  public startSession(sessionId: string): void {
    this.activeSessionId = sessionId;
    this.sessionActive = true;
    this.messages = [];
    this.seenIds = [];
    this.seenSet.clear();
    this.lastSeqByMessage.clear();
  }

  public endSession(): void {
    // Preserve completed messages for review; block new stale updates.
    this.sessionActive = false;
  }

  public isSessionActive(): boolean {
    return this.sessionActive;
  }

  public getSessionId(): string | null {
    return this.activeSessionId;
  }

  public getMessages(): TranscriptMessage[] {
    return this.messages.map((m) => ({ ...m }));
  }

  public upsert(input: TranscriptUpsertInput): boolean {
    if (!this.activeSessionId || input.sessionId !== this.activeSessionId) {
      this.droppedStaleSession++;
      return false;
    }

    if (input.eventId) {
      if (this.seenSet.has(input.eventId)) {
        this.droppedDuplicate++;
        return false;
      }
      this.seenSet.add(input.eventId);
      this.seenIds.push(input.eventId);
      if (this.seenIds.length > this.maxSeenIds) {
        const oldest = this.seenIds.shift();
        if (oldest) this.seenSet.delete(oldest);
      }
    }

    if (input.seq !== undefined) {
      const prev = this.lastSeqByMessage.get(input.id) ?? -1;
      if (input.seq <= prev) {
        this.droppedStaleSeq++;
        return false;
      }
      this.lastSeqByMessage.set(input.id, input.seq);
    }

    const nowTs =
      input.timestamp ??
      new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" });

    const existingIdx = this.messages.findIndex((m) => m.id === input.id);
    if (existingIdx >= 0) {
      const prev = this.messages[existingIdx];
      // Never overwrite a finalized/interrupted message with stale partial text
      if (prev.isFinal && !input.isFinal) {
        this.droppedStaleSeq++;
        return false;
      }
      this.messages[existingIdx] = {
        ...prev,
        text: input.text,
        isFinal: input.isFinal,
        interrupted: input.interrupted ?? prev.interrupted,
        language: input.language ?? prev.language,
      };
      return true;
    }

    this.messages.push({
      id: input.id,
      sessionId: input.sessionId,
      speaker: input.speaker,
      text: input.text,
      timestamp: nowTs,
      isFinal: input.isFinal,
      interrupted: input.interrupted,
      language: input.language,
    });

    if (this.messages.length > this.maxMessages) {
      const removed = this.messages.shift();
      if (removed) this.lastSeqByMessage.delete(removed.id);
    }
    return true;
  }

  public interruptActiveTutorMessage(sessionId: string): boolean {
    if (!this.activeSessionId || sessionId !== this.activeSessionId) {
      this.droppedStaleSession++;
      return false;
    }
    for (let i = this.messages.length - 1; i >= 0; i--) {
      if (this.messages[i].speaker === "tutor" && !this.messages[i].isFinal) {
        this.messages[i] = {
          ...this.messages[i],
          isFinal: true,
          interrupted: true,
        };
        return true;
      }
    }
    return false;
  }

  public getStats(): TranscriptStoreStats {
    return {
      sessionId: this.activeSessionId,
      messageCount: this.messages.length,
      droppedDuplicate: this.droppedDuplicate,
      droppedStaleSession: this.droppedStaleSession,
      droppedStaleSeq: this.droppedStaleSeq,
    };
  }
}

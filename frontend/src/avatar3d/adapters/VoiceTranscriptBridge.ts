/**
 * Voice-to-Transcript Event Bridge (Step 04 Continuation).
 * Maps verified backend voice_ws.py events:
 * - session_started (greeting)
 * - user_transcript / text_input (partial & finalized user speech)
 * - thinking
 * - assistant_response (progressive or finalized AI response text)
 * - interrupted (finalizes & flags in-flight tutor message so stale chunks are rejected)
 * - session_ended / error
 *
 * NOTE: Text comes strictly from backend/mock transcript events — NEVER synthesized from amplitude/visemes.
 */
import { ConversationTranscriptStore, type TranscriptMessage } from "../state/ConversationTranscriptStore";

export interface BackendVoiceTranscriptEvent {
  event:
    | "session_started"
    | "user_transcript"
    | "text_input"
    | "thinking"
    | "assistant_response"
    | "interrupted"
    | "session_ended"
    | "error";
  session_id: string;
  event_id?: string;
  message_id?: string;
  seq?: number;
  text?: string;
  answer?: string;
  greeting?: string;
  language?: string;
  is_final?: boolean;
  message?: string;
}

export class VoiceTranscriptBridge {
  public readonly store: ConversationTranscriptStore;

  constructor(store?: ConversationTranscriptStore) {
    this.store = store ?? new ConversationTranscriptStore();
  }

  public handleEvent(evt: BackendVoiceTranscriptEvent): TranscriptMessage[] {
    switch (evt.event) {
      case "session_started":
        this.store.startSession(evt.session_id);
        if (evt.greeting) {
          this.store.upsert({
            id: evt.message_id ?? `${evt.session_id}_greeting`,
            sessionId: evt.session_id,
            speaker: "tutor",
            text: evt.greeting,
            eventId: evt.event_id,
            seq: evt.seq,
            isFinal: true,
            language: evt.language,
          });
        }
        break;

      case "user_transcript":
      case "text_input": {
        const text = (evt.text ?? "").trim();
        if (!text) break;
        this.store.upsert({
          id: evt.message_id ?? `${evt.session_id}_user_active`,
          sessionId: evt.session_id,
          speaker: "user",
          text,
          eventId: evt.event_id,
          seq: evt.seq,
          isFinal: evt.is_final ?? true,
          language: evt.language,
        });
        break;
      }

      case "assistant_response": {
        const text = (evt.answer ?? evt.text ?? "").trim();
        if (!text) break;
        this.store.upsert({
          id: evt.message_id ?? `${evt.session_id}_tutor_active`,
          sessionId: evt.session_id,
          speaker: "tutor",
          text,
          eventId: evt.event_id,
          seq: evt.seq,
          isFinal: evt.is_final ?? true,
          language: evt.language,
        });
        break;
      }

      case "interrupted":
        this.store.interruptActiveTutorMessage(evt.session_id);
        break;

      case "error":
        this.store.upsert({
          id: evt.message_id ?? `${evt.session_id}_err_${Date.now()}`,
          sessionId: evt.session_id,
          speaker: "system",
          text: evt.message ?? "Voice session interrupted by an error.",
          eventId: evt.event_id,
          isFinal: true,
        });
        break;

      case "session_ended":
        this.store.endSession();
        break;

      case "thinking":
      default:
        break;
    }

    return this.store.getMessages();
  }
}

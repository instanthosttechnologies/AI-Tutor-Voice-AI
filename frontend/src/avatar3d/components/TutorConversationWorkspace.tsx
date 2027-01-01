"use client";

import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import dynamic from "next/dynamic";
import {
  encodeFloat32ToPcm16LeBase64,
  TutorVoiceWebSocketClient,
} from "@/avatar3d/adapters/TutorVoiceWebSocketClient";
import { VoiceAvatarBridge } from "@/avatar3d/adapters/VoiceAvatarBridge";
import { VoiceTranscriptBridge } from "@/avatar3d/adapters/VoiceTranscriptBridge";
import { LiveConversationTranscript } from "@/avatar3d/components/LiveConversationTranscript";
import { RobotConversationControls } from "@/avatar3d/components/RobotConversationControls";
import { useAvatarAnimation } from "@/avatar3d/hooks/useAvatarAnimation";
import { useAvatarAudio } from "@/avatar3d/hooks/useAvatarAudio";
import type { TranscriptMessage } from "@/avatar3d/state/ConversationTranscriptStore";

const ReusedRealEstateRobot3D = dynamic(
  () => import("@/avatar3d/components/ReusedRealEstateRobot3D").then((m) => m.ReusedRealEstateRobot3D),
  { ssr: false }
);

function generateGuestSessionId(): string {
  if (typeof crypto !== "undefined" && typeof crypto.randomUUID === "function") {
    return `guest_${crypto.randomUUID().replace(/-/g, "")}`;
  }
  const bytes = new Uint8Array(16);
  if (typeof crypto !== "undefined" && typeof crypto.getRandomValues === "function") {
    crypto.getRandomValues(bytes);
    return `guest_${Array.from(bytes, (b) => b.toString(16).padStart(2, "0")).join("")}`;
  }
  return `guest_${Date.now().toString(36)}`;
}

function getBackendOrigins(): { httpBase: string; wsBase: string } {
  if (typeof window === "undefined") {
    return { httpBase: "http://localhost:8005", wsBase: "ws://localhost:8005/api/v1/ws/voice" };
  }
  const host = window.location.hostname || "localhost";
  const httpProto = window.location.protocol === "https:" ? "https:" : "http:";
  const wsProto = window.location.protocol === "https:" ? "wss:" : "ws:";
  return {
    httpBase: `${httpProto}//${host}:8005`,
    wsBase: `${wsProto}//${host}:8005/api/v1/ws/voice`,
  };
}

const STATE_LABELS: Record<string, { label: string; dotClass: string }> = {
  IDLE: { label: "Ready", dotClass: "bg-slate-400" },
  CONNECTING: { label: "Connecting", dotClass: "bg-amber-400 animate-pulse" },
  LISTENING: { label: "Listening", dotClass: "bg-emerald-500 animate-pulse" },
  THINKING: { label: "Thinking", dotClass: "bg-amber-500 animate-pulse" },
  SPEAKING: { label: "Speaking", dotClass: "bg-sky-500 animate-pulse" },
  PAUSED: { label: "Paused", dotClass: "bg-amber-400" },
  INTERRUPTED: { label: "Listening", dotClass: "bg-emerald-500" },
};

function sanitizeCustomerError(rawMsg: string | undefined): string {
  if (!rawMsg) return "Voice session is temporarily unavailable. Please try again in a moment.";
  const lower = rawMsg.toLowerCase();
  if (
    lower.includes("safeguard") ||
    lower.includes("postgresql") ||
    lower.includes("run_id") ||
    lower.includes("exhausted") ||
    lower.includes("live_test_approved") ||
    lower.includes("bedrock") ||
    lower.includes("traceback")
  ) {
    return "Voice service is temporarily unavailable. Please try again in a moment.";
  }
  return rawMsg;
}

const APPROVED_OPENING_GREETING =
  "Welcome to JAI AI Technical Voice Tutor. I'm your virtual technical trainer. Today, we can learn about Trailer Mechanical Suspension, Trailer Air Suspension, or Trailer Axle. Which product would you like to explore?";

/**
 * Final Approved Customer-Facing AI Tutor Interface (No Login Required):
 * - Direct entry at "/" (and compatible alias at "/avatar3d-preview").
 * - LEFT: Existing 3D animated AI Tutor robot + centrally aligned conversation controls.
 * - RIGHT: Live conversation transcript (English, Hindi Devanagari, Hinglish).
 * - Mobile: Robot first -> Controls directly below -> Transcript underneath.
 * - Idle: ONLY "Start Conversation". Active: EXACTLY Mute/Unmute, Pause/Resume, End.
 * - Zero login screen, zero registration page, zero Test Harness or debug controls.
 */
export function TutorConversationWorkspace() {
  const { controller, updateDiagnostics } = useAvatarAnimation();
  const bridge = useMemo(() => new VoiceAvatarBridge(controller), [controller]);
  const transcriptBridge = useMemo(() => new VoiceTranscriptBridge(), []);
  const audio = useAvatarAudio(controller.visemeEngine);

  const [isActive, setIsActive] = useState(false);
  const [isMuted, setIsMuted] = useState(false);
  const [isPaused, setIsPaused] = useState(false);
  const [voiceMode, setVoiceMode] = useState<"live" | "mock">("mock");
  const [activeState, setActiveState] = useState<string>("IDLE");
  const [messages, setMessages] = useState<TranscriptMessage[]>([]);
  const [connectionError, setConnectionError] = useState<string | null>(null);

  const sessionIdRef = useRef<string>("");
  const wsClientRef = useRef<TutorVoiceWebSocketClient | null>(null);
  const micStreamRef = useRef<MediaStream | null>(null);
  const micCtxRef = useRef<AudioContext | null>(null);
  const micSourceRef = useRef<MediaStreamAudioSourceNode | null>(null);
  const micProcessorRef = useRef<ScriptProcessorNode | null>(null);
  const mutedRef = useRef(false);
  const pausedRef = useRef(false);
  const startingRef = useRef(false);
  const seqRef = useRef(0);
  const activeAssistantTurnRef = useRef<string>("");
  const activeUserTurnRef = useRef<string>("");

  const nextSeq = () => {
    seqRef.current += 1;
    return seqRef.current;
  };

  const releaseMic = useCallback(() => {
    if (micProcessorRef.current) {
      try {
        micProcessorRef.current.onaudioprocess = null;
        micProcessorRef.current.disconnect();
      } catch {
        // ignore
      }
      micProcessorRef.current = null;
    }
    if (micSourceRef.current) {
      try {
        micSourceRef.current.disconnect();
      } catch {
        // ignore
      }
      micSourceRef.current = null;
    }
    if (micCtxRef.current) {
      micCtxRef.current.close().catch(() => {});
      micCtxRef.current = null;
    }
    if (micStreamRef.current) {
      micStreamRef.current.getTracks().forEach((t) => t.stop());
      micStreamRef.current = null;
    }
  }, []);

  useEffect(() => {
    return () => {
      releaseMic();
      wsClientRef.current?.endSession();
      wsClientRef.current = null;
      bridge.resetSession();
    };
  }, [bridge, releaseMic]);

  const handleStart = async () => {
    if (isActive || startingRef.current) return;
    startingRef.current = true;
    setConnectionError(null);
    const { httpBase, wsBase } = getBackendOrigins();

    // Detect real backend voice mode (nova_sonic live vs offline mock)
    let detectedMode: "live" | "mock" = "mock";
    try {
      const hResp = await fetch(`${httpBase}/api/v1/health`, { method: "GET" });
      if (hResp.ok) {
        const health = (await hResp.json()) as { voice_mode?: string };
        detectedMode = health.voice_mode && health.voice_mode !== "mock" ? "live" : "mock";
      }
    } catch {
      detectedMode = "mock";
    }
    setVoiceMode(detectedMode);

    let sid = generateGuestSessionId();
    let wsTicket: string | undefined;
    try {
      const resp = await fetch(`${httpBase}/api/v1/guest/session`, {
        method: "POST",
        credentials: "include",
      });
      if (resp.ok) {
        const data = (await resp.json()) as { session_id?: string; ws_ticket?: string };
        if (data.session_id) sid = data.session_id;
        if (data.ws_ticket) wsTicket = data.ws_ticket;
      }
    } catch {
      // Fallback cleanly to client-generated ID when backend guest endpoint is offline
    }
    sessionIdRef.current = sid;
    seqRef.current = 0;
    mutedRef.current = false;
    pausedRef.current = false;
    startingRef.current = false;
    activeAssistantTurnRef.current = "";
    activeUserTurnRef.current = "";

    setIsActive(true);
    setIsMuted(false);
    setIsPaused(false);
    // Stay in CONNECTING until the backend WebSocket confirms session_started
    setActiveState("CONNECTING");

    if (detectedMode === "mock") {
      setMessages(
        transcriptBridge.handleEvent({
          event: "session_started",
          session_id: sid,
          event_id: `${sid}_greeting`,
          greeting: APPROVED_OPENING_GREETING,
          language: "en-IN",
        })
      );
    } else {
      setMessages(
        transcriptBridge.handleEvent({
          event: "session_started",
          session_id: sid,
          event_id: `${sid}_greeting_live`,
          greeting: "",
          language: "en-IN",
        })
      );
    }

    const client = new TutorVoiceWebSocketClient(
      controller.visemeEngine,
      {
        onSessionStarted: () => {
          setConnectionError(null);
          startingRef.current = false;
          setActiveState(bridge.handleEvent({ type: "session_started", eventId: `${sid}_start`, seq: nextSeq() }));
          if (detectedMode === "live") {
            // Trigger opening spoken greeting WITHOUT echoing internal instruction as a user message
            client.triggerGreeting();
          }
        },
        onThinking: () => {
          setActiveState(bridge.handleEvent({ type: "tool_call_start", eventId: `ws_think_${Date.now()}`, seq: nextSeq() }));
        },
        onUserTranscript: (payload) => {
          const text = String(payload.text ?? "").trim();
          if (!text) return;
          const isFinal = Boolean(payload.is_final ?? true);
          const msgId =
            payload.turn_id || activeUserTurnRef.current || `${sid}_u_${Date.now()}`;
          activeUserTurnRef.current = isFinal ? "" : msgId;
          setMessages(
            transcriptBridge.handleEvent({
              event: "user_transcript",
              session_id: sid,
              message_id: msgId,
              text,
              language: payload.language,
              is_final: isFinal,
            })
          );
        },
        onAssistantResponse: (payload) => {
          const text = String(payload.answer ?? payload.response ?? payload.text ?? "").trim();
          if (text) {
            const isFinal = Boolean(payload.is_final ?? true);
            const msgId =
              payload.turn_id || activeAssistantTurnRef.current || `${sid}_t_${Date.now()}`;
            activeAssistantTurnRef.current = isFinal ? "" : msgId;
            setMessages(
              transcriptBridge.handleEvent({
                event: "assistant_response",
                session_id: sid,
                message_id: msgId,
                text,
                language: payload.language,
                is_final: isFinal,
              })
            );
          }
        },
        onAudioPlaybackStart: () => {
          setActiveState(bridge.handleEvent({ type: "speaking_start", eventId: `ws_aud_${Date.now()}`, seq: nextSeq() }));
        },
        onAudioPlaybackEnd: () => {
          setActiveState(bridge.handleEvent({ type: "speaking_end", eventId: `ws_end_${Date.now()}`, seq: nextSeq() }));
        },
        onInterrupted: () => {
          activeAssistantTurnRef.current = "";
          setMessages(transcriptBridge.handleEvent({ event: "interrupted", session_id: sid }));
          setActiveState(bridge.handleEvent({ type: "interrupted", eventId: `ws_int_${Date.now()}`, seq: nextSeq() }));
        },
        onError: (msg) => {
          startingRef.current = false;
          setConnectionError(sanitizeCustomerError(msg));
          releaseMic();
          setIsActive(false);
          setActiveState("IDLE");
        },
        onClose: () => {
          startingRef.current = false;
          if (wsClientRef.current === client) {
            wsClientRef.current = null;
          }
        },
      },
      wsBase
    );
    wsClientRef.current = client;
    // Synchronously unlock AudioContext during Start Conversation user gesture
    client.unlockAudio();
    void client.connect(sid, wsTicket);

    if (typeof navigator !== "undefined" && navigator.mediaDevices?.getUserMedia) {
      try {
        const stream = await navigator.mediaDevices.getUserMedia({
          audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true },
        });
        micStreamRef.current = stream;

        // Wire live 16 kHz pcm_s16le microphone capture -> WebSocket uplink
        const Ctx =
          window.AudioContext ||
          (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext;
        const micCtx = new Ctx();
        micCtxRef.current = micCtx;
        const src = micCtx.createMediaStreamSource(stream);
        micSourceRef.current = src;
        const processor = micCtx.createScriptProcessor(4096, 1, 1);
        micProcessorRef.current = processor;

        processor.onaudioprocess = (ev) => {
          if (mutedRef.current || pausedRef.current || !client.isConnected()) return;
          const input = ev.inputBuffer.getChannelData(0);
          const b64 = encodeFloat32ToPcm16LeBase64(input, micCtx.sampleRate, 16000);
          client.sendAudioChunk(b64, 16000);
        };
        src.connect(processor);
        const silentGain = micCtx.createGain();
        silentGain.gain.value = 0;
        processor.connect(silentGain);
        silentGain.connect(micCtx.destination);
      } catch {
        setConnectionError("Microphone access was not granted. You can still review the conversation.");
      }
    }
  };

  const handleToggleMute = () => {
    const nextMuted = !isMuted;
    mutedRef.current = nextMuted;
    setIsMuted(nextMuted);
    if (micStreamRef.current) {
      micStreamRef.current.getAudioTracks().forEach((track) => {
        track.enabled = !nextMuted && !pausedRef.current;
      });
    }
  };

  const handleTogglePause = () => {
    const nextPaused = !isPaused;
    pausedRef.current = nextPaused;
    setIsPaused(nextPaused);
    wsClientRef.current?.setPaused(nextPaused);
    if (micStreamRef.current) {
      micStreamRef.current.getAudioTracks().forEach((track) => {
        track.enabled = !nextPaused && !mutedRef.current;
      });
    }
    if (nextPaused) {
      audio.pause();
      setActiveState(bridge.handleEvent({ type: "paused", eventId: `pause_${Date.now()}`, seq: nextSeq() }));
    } else {
      setActiveState(bridge.handleEvent({ type: "resumed", eventId: `resume_${Date.now()}`, seq: nextSeq() }));
    }
  };

  const handleEnd = () => {
    const { httpBase } = getBackendOrigins();
    audio.stop();
    wsClientRef.current?.endSession();
    wsClientRef.current = null;
    releaseMic();
    const sid = sessionIdRef.current;
    if (sid) {
      setMessages(transcriptBridge.handleEvent({ event: "session_ended", session_id: sid }));
      void fetch(`${httpBase}/api/v1/guest/session/${encodeURIComponent(sid)}/end`, {
        method: "POST",
        credentials: "include",
      }).catch(() => {});
    }
    bridge.handleEvent({ type: "closed", eventId: `end_${Date.now()}`, seq: nextSeq() });
    bridge.resetSession();
    seqRef.current = 0;
    mutedRef.current = false;
    pausedRef.current = false;
    startingRef.current = false;
    activeAssistantTurnRef.current = "";
    activeUserTurnRef.current = "";
    setIsActive(false);
    setIsMuted(false);
    setIsPaused(false);
    setActiveState("IDLE");
    setConnectionError(null);
  };

  const statusMeta = STATE_LABELS[activeState] ?? STATE_LABELS.IDLE;

  return (
    <main className="min-h-screen bg-gradient-to-b from-sky-50 via-white to-slate-100 px-4 py-5 text-slate-900 sm:px-6 lg:px-8">
      <div className="mx-auto flex max-w-6xl flex-col gap-5">
        <header className="flex flex-col items-center justify-center gap-1 border-b border-sky-100 pb-4 text-center">
          <h1 className="text-xl font-bold tracking-tight text-slate-900 sm:text-2xl">
            JAI AI Technical Voice Tutor
          </h1>
          <p className="text-xs font-medium text-slate-500 sm:text-sm">
            Interactive English Technical Training • Trailer Mechanical Suspension, Trailer Air Suspension &amp; Axle
          </p>
        </header>

        {connectionError ? (
          <div
            role="alert"
            className="rounded-xl border border-amber-200 bg-amber-50 px-4 py-2.5 text-center text-xs font-medium text-amber-900"
          >
            {connectionError}
          </div>
        ) : null}

        {/* Approved Layout: LEFT 3D Robot + Controls | RIGHT Live Transcript (Mobile: Robot -> Controls -> Transcript) */}
        <section className="grid grid-cols-1 gap-6 lg:grid-cols-12 lg:items-stretch">
          <div className="flex flex-col items-center gap-4 lg:col-span-5">
            <div className="relative flex w-full max-w-md flex-col items-center justify-center rounded-3xl border border-sky-200/70 bg-gradient-to-b from-sky-900 via-slate-900 to-slate-950 p-6 shadow-xl">
              <div className="absolute left-4 top-4 inline-flex items-center gap-1.5 rounded-full bg-white/10 px-2.5 py-1 text-[10px] font-semibold text-sky-100 backdrop-blur">
                <span className={`h-1.5 w-1.5 rounded-full ${statusMeta.dotClass}`} />
                {statusMeta.label}
              </div>

              <ReusedRealEstateRobot3D
                controller={controller}
                className="h-72 w-72 sm:h-80 sm:w-80"
                onDiagnostics={updateDiagnostics}
              />
            </div>

            <div className="flex w-full max-w-md justify-center">
              <RobotConversationControls
                isActive={isActive}
                isMuted={isMuted}
                isPaused={isPaused}
                onStart={handleStart}
                onToggleMute={handleToggleMute}
                onTogglePause={handleTogglePause}
                onEnd={handleEnd}
              />
            </div>
          </div>

          <div className="lg:col-span-7">
            <LiveConversationTranscript
              messages={messages}
              sessionActive={isActive}
              voiceMode={voiceMode}
              className="h-[460px] lg:h-[520px]"
            />
          </div>
        </section>
      </div>
    </main>
  );
}

"use client";

import React, { useEffect, useRef } from "react";
import { AlertCircle, Bot, User } from "lucide-react";
import type { TranscriptMessage } from "../state/ConversationTranscriptStore";

interface LiveConversationTranscriptProps {
  messages: TranscriptMessage[];
  sessionActive: boolean;
  voiceMode?: "live" | "mock";
  className?: string;
}

/**
 * Live Conversation Transcript Panel (Unicode & Devanagari ready).
 * Positioned on the right side of the 3D robot in the approved layout.
 * Auto-scrolls only when user is already near the bottom (respects manual scroll-up).
 */
export function LiveConversationTranscript({
  messages,
  sessionActive,
  voiceMode = "mock",
  className = "",
}: LiveConversationTranscriptProps) {
  const scrollRef = useRef<HTMLDivElement | null>(null);
  const stickToBottomRef = useRef<boolean>(true);

  const handleScroll = () => {
    const el = scrollRef.current;
    if (!el) return;
    const distanceFromBottom = el.scrollHeight - el.scrollTop - el.clientHeight;
    stickToBottomRef.current = distanceFromBottom < 48;
  };

  useEffect(() => {
    const el = scrollRef.current;
    if (el && stickToBottomRef.current) {
      el.scrollTop = el.scrollHeight;
    }
  }, [messages]);

  return (
    <div
      className={`flex h-full min-h-[340px] flex-col rounded-3xl border border-sky-100 bg-white shadow-lg ${className}`}
      aria-label="Live Conversation Transcript"
    >
      <div className="flex items-center justify-between border-b border-slate-100 px-5 py-3.5">
        <div>
          <h2 className="text-sm font-bold text-slate-900">Live Conversation Transcript</h2>
          <p className="text-[11px] text-slate-500">
            {sessionActive
              ? voiceMode === "live"
                ? "Active session • Real-time English voice conversation"
                : "Active session • Offline mock voice mode"
              : messages.length > 0
              ? "Session ended • Transcript retained for review"
              : "Click Start Conversation to begin"}
          </p>
        </div>
        <span
          className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-[10px] font-semibold ${
            sessionActive
              ? "bg-emerald-50 text-emerald-700"
              : "bg-slate-100 text-slate-600"
          }`}
        >
          <span
            className={`h-1.5 w-1.5 rounded-full ${
              sessionActive ? "bg-emerald-500 animate-pulse" : "bg-slate-400"
            }`}
          />
          {sessionActive ? (voiceMode === "live" ? "Live" : "Live (Mock)") : "Idle"}
        </span>
      </div>

      <div
        ref={scrollRef}
        onScroll={handleScroll}
        className="flex-1 space-y-3.5 overflow-y-auto px-5 py-4"
      >
        {messages.length === 0 ? (
          <div className="flex h-full flex-col items-center justify-center text-center text-xs text-slate-400">
            <Bot className="mb-2 h-8 w-8 text-sky-300" />
            <p>Conversation transcript will appear here.</p>
            <p className="mt-1 text-[11px]">Supports English voice conversations.</p>
          </div>
        ) : (
          messages.map((m) => (
            <div
              key={m.id}
              className={`flex items-start gap-2.5 ${m.speaker === "user" ? "flex-row-reverse" : ""}`}
            >
              <div
                className={`flex h-8 w-8 shrink-0 items-center justify-center rounded-full ${
                  m.speaker === "user"
                    ? "bg-sky-600 text-white"
                    : m.speaker === "system"
                    ? "bg-rose-100 text-rose-600"
                    : "bg-sky-100 text-sky-700"
                }`}
              >
                {m.speaker === "user" ? (
                  <User className="h-4 w-4" />
                ) : m.speaker === "system" ? (
                  <AlertCircle className="h-4 w-4" />
                ) : (
                  <Bot className="h-4 w-4" />
                )}
              </div>

              <div
                className={`max-w-[82%] rounded-2xl px-3.5 py-2.5 text-sm shadow-sm ${
                  m.speaker === "user"
                    ? "rounded-tr-sm bg-sky-600 text-white"
                    : m.speaker === "system"
                    ? "border border-rose-200 bg-rose-50 text-rose-800"
                    : "rounded-tl-sm border border-slate-100 bg-slate-50 text-slate-800"
                }`}
              >
                <div className="mb-0.5 flex items-center gap-2 text-[10px] opacity-80">
                  <span className="font-semibold">
                    {m.speaker === "user" ? "You" : m.speaker === "system" ? "System" : "AI Tutor"}
                  </span>
                  <span>{m.timestamp}</span>
                  {!m.isFinal && (
                    <span className="rounded bg-amber-200/80 px-1 py-0.2 text-[9px] font-bold text-amber-900">
                      Partial
                    </span>
                  )}
                  {m.interrupted && (
                    <span className="rounded bg-orange-200 px-1 py-0.2 text-[9px] font-bold text-orange-900">
                      Interrupted
                    </span>
                  )}
                </div>
                <p className="whitespace-pre-wrap leading-relaxed" lang={m.language?.startsWith("hi") ? "hi" : "en"}>
                  {m.text}
                </p>
              </div>
            </div>
          ))
        )}
      </div>
    </div>
  );
}

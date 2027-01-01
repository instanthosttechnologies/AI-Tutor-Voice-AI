"use client";

import React from "react";
import { Mic, MicOff, Pause, PhoneOff, Play } from "lucide-react";

interface RobotConversationControlsProps {
  isActive: boolean;
  isMuted: boolean;
  isPaused: boolean;
  onStart: () => void;
  onToggleMute: () => void;
  onTogglePause: () => void;
  onEnd: () => void;
}

/**
 * Approved conversation control bar positioned directly below the reused 3D robot visual.
 *
 * - Initial IDLE state: displays ONLY "Start Conversation".
 * - Active conversation: hides "Start Conversation" and displays EXACTLY three controls:
 *   1. Mute / Unmute
 *   2. Pause / Resume
 *   3. End
 * - Zero diagnostic controls in this user-facing bar.
 */
export function RobotConversationControls({
  isActive,
  isMuted,
  isPaused,
  onStart,
  onToggleMute,
  onTogglePause,
  onEnd,
}: RobotConversationControlsProps) {
  if (!isActive) {
    return (
      <div className="w-full max-w-sm">
        <button
          type="button"
          onClick={onStart}
          className="flex w-full items-center justify-center space-x-2 rounded-2xl bg-sky-600 px-5 py-3.5 text-sm font-bold text-white shadow-lg shadow-sky-600/25 transition-all hover:bg-sky-700 active:scale-95 focus:outline-none focus:ring-4 focus:ring-sky-200"
        >
          <Mic className="h-5 w-5" />
          <span>Start Conversation</span>
        </button>
      </div>
    );
  }

  return (
    <div className="flex w-full max-w-sm items-center justify-between gap-2.5">
      <button
        type="button"
        onClick={onToggleMute}
        aria-label={isMuted ? "Unmute microphone" : "Mute microphone"}
        className={`flex flex-1 items-center justify-center space-x-1.5 rounded-2xl border px-3 py-3 text-xs font-semibold transition-all ${
          isMuted
            ? "border-amber-300 bg-amber-50 text-amber-800 hover:bg-amber-100"
            : "border-slate-200 bg-slate-100 text-slate-700 hover:bg-slate-200"
        }`}
      >
        {isMuted ? <MicOff className="h-4 w-4 text-amber-600" /> : <Mic className="h-4 w-4" />}
        <span>{isMuted ? "Unmute" : "Mute"}</span>
      </button>

      <button
        type="button"
        onClick={onTogglePause}
        aria-label={isPaused ? "Resume conversation" : "Pause conversation"}
        className={`flex flex-1 items-center justify-center space-x-1.5 rounded-2xl border px-3 py-3 text-xs font-semibold transition-all ${
          isPaused
            ? "border-sky-300 bg-sky-50 text-sky-800 hover:bg-sky-100"
            : "border-slate-200 bg-slate-100 text-slate-700 hover:bg-slate-200"
        }`}
      >
        {isPaused ? <Play className="h-4 w-4 text-sky-600" /> : <Pause className="h-4 w-4" />}
        <span>{isPaused ? "Resume" : "Pause"}</span>
      </button>

      <button
        type="button"
        onClick={onEnd}
        aria-label="End conversation"
        className="flex flex-1 items-center justify-center space-x-1.5 rounded-2xl bg-rose-600 px-3 py-3 text-xs font-semibold text-white shadow-md shadow-rose-600/25 transition-all hover:bg-rose-700 active:scale-95"
      >
        <PhoneOff className="h-4 w-4" />
        <span>End</span>
      </button>
    </div>
  );
}

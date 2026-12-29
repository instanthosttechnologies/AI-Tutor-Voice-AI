"use client";

import React from "react";
import { Bot } from "lucide-react";
import type { RobotState } from "@/lib/tutor-api";

export function RobotTutorAvatar({ state }: { state: RobotState }) {
  const stateConfig: Record<RobotState, { label: string; ring: string; badge: string }> = {
    idle: { label: "Ready to Teach", ring: "bg-sky-500/20", badge: "bg-slate-800 text-sky-300" },
    listening: { label: "Listening...", ring: "bg-emerald-500/35", badge: "bg-emerald-900/70 text-emerald-300" },
    thinking: { label: "Checking Handbook...", ring: "bg-amber-500/35", badge: "bg-amber-900/70 text-amber-300" },
    speaking: { label: "Speaking...", ring: "bg-rose-500/35", badge: "bg-rose-900/70 text-rose-200" },
  };
  const cfg = stateConfig[state];

  return (
    <div className="flex flex-col items-center gap-3 py-4">
      <div className="relative flex h-28 w-28 items-center justify-center">
        {(state === "listening" || state === "speaking" || state === "thinking") && (
          <div className={`robot-ring absolute inset-0 rounded-full ${cfg.ring}`} />
        )}
        <div
          className={`relative z-10 flex h-24 w-24 items-center justify-center rounded-full border-2 shadow-xl transition-all duration-300 ${
            state === "listening"
              ? "border-emerald-400 bg-gradient-to-br from-emerald-900 to-slate-900 scale-105"
              : state === "speaking"
              ? "border-rose-400 bg-gradient-to-br from-rose-900 to-slate-900 scale-105"
              : state === "thinking"
              ? "border-amber-400 bg-gradient-to-br from-amber-900 to-slate-900"
              : "border-sky-400/70 bg-gradient-to-br from-slate-800 to-slate-900"
          }`}
        >
          <Bot className="h-12 w-12 text-white" />
        </div>
      </div>
      <span className={`rounded-full px-3 py-1 text-xs font-medium ${cfg.badge}`}>
        {cfg.label}
      </span>
      {state === "speaking" && (
        <div className="flex items-end gap-1 h-5">
          {[40, 80, 60, 100, 50, 75].map((h, i) => (
            <span
              key={i}
              className="w-1.5 rounded-full bg-rose-400 animate-pulse"
              style={{ height: `${h}%`, animationDelay: `${i * 90}ms` }}
            />
          ))}
        </div>
      )}
    </div>
  );
}

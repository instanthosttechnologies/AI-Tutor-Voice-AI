"use client";

import React, { useMemo, useRef, useState } from "react";
import dynamic from "next/dynamic";
import {
  Bot,
  ChevronDown,
  Mic,
  Pause,
  PhoneOff,
  Play,
  Upload,
  User,
  Zap,
} from "lucide-react";
import { CharacterModelAdapter } from "@/avatar3d/adapters/CharacterModelAdapter";
import { useAvatarAnimation } from "@/avatar3d/hooks/useAvatarAnimation";
import { useAvatarAudio } from "@/avatar3d/hooks/useAvatarAudio";
import type {
  AvatarLifecycleState,
  CharacterModelReport,
  LipSyncFrame,
  LipSyncMode,
} from "@/avatar3d/types/avatar.types";

const AvatarScene = dynamic(
  () => import("@/avatar3d/components/AvatarScene").then((m) => m.AvatarScene),
  { ssr: false }
);

interface ChatMsg {
  id: number;
  role: "tutor" | "user";
  text: string;
  time: string;
}

const INITIAL_MESSAGES: ChatMsg[] = [
  {
    id: 1,
    role: "tutor",
    text: "Hello! Welcome to Brainmagic AI Tutor. I'm your interactive technical presenter. Click Start Call to begin a simulated voice walkthrough.",
    time: "09:30 AM",
  },
  {
    id: 2,
    role: "user",
    text: "Can you explain how the browser-based 3D avatar works?",
    time: "09:31 AM",
  },
  {
    id: 3,
    role: "tutor",
    text: "Certainly! I render directly inside your browser using Three.js and WebGL—no dedicated server GPU is required. Right now I am running with simulated voice while we prepare the final rigged human GLB character.",
    time: "09:31 AM",
  },
];

/**
 * Isolated Reference UI Design Preview Route (/avatar3d-design-preview).
 * Does NOT replace the main "/" AI Tutor interface.
 * Clearly distinguishes simulated preview behavior from live AWS Nova Sonic sessions.
 */
export default function Avatar3DDesignPreviewPage() {
  const { controller, state, lipSyncMode, diagnostics, transition, setLipSyncMode, updateDiagnostics } =
    useAvatarAnimation();
  const audio = useAvatarAudio(controller.visemeEngine);
  const placeholderReport = useMemo(() => new CharacterModelAdapter().createPlaceholderReport(), []);

  const [messages, setMessages] = useState<ChatMsg[]>(INITIAL_MESSAGES);
  const [callActive, setCallActive] = useState(false);
  const [paused, setPaused] = useState(false);
  const [modelUrl, setModelUrl] = useState<string | null>(null);
  const [modelReport, setModelReport] = useState<
    CharacterModelReport & { triangleCount?: number; clipNames?: string[] }
  >(placeholderReport);
  const [profileOpen, setProfileOpen] = useState(false);
  const fileInputRef = useRef<HTMLInputElement>(null);

  const simulatedLipSync: LipSyncFrame | null =
    callActive && state === "SPEAKING" && !paused
      ? controller.visemeEngine.evaluateFromLevels(
          0.52 + 0.35 * Math.sin(Date.now() / 135),
          0.38 + 0.25 * Math.sin(Date.now() / 205),
          0.36 + 0.24 * Math.cos(Date.now() / 155),
          0.24 + 0.2 * Math.sin(Date.now() / 95),
          true
        )
      : null;

  const appendMsg = (role: "tutor" | "user", text: string) => {
    const now = new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
    setMessages((prev) => [...prev, { id: Date.now(), role, text, time: now }]);
  };

  const handleStartCall = () => {
    setCallActive(true);
    setPaused(false);
    transition("START_CALL");
    appendMsg("tutor", "Simulated voice session started (mock mode — no AWS connection). I'm listening!");
  };

  const handleEndCall = () => {
    setCallActive(false);
    setPaused(false);
    audio.stop();
    transition("END_CALL");
    appendMsg("tutor", "Simulated session ended. Animation resources reset to Idle.");
  };

  const handleState = (next: AvatarLifecycleState) => {
    if (next === "PAUSED") {
      setPaused(true);
      audio.pause();
    } else if (next === "RESUMED") {
      setPaused(false);
    } else if (next === "INTERRUPTED") {
      setPaused(false);
      audio.stop();
    } else if (next === "SPEAKING") {
      setCallActive(true);
      setPaused(false);
    }
    transition(next);
  };

  const handleGlbPick = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    if (modelUrl && modelUrl.startsWith("blob:")) {
      URL.revokeObjectURL(modelUrl);
    }
    setModelUrl(URL.createObjectURL(file));
  };

  return (
    <div className="min-h-screen bg-gradient-to-br from-sky-50 via-blue-50/80 to-indigo-50/70 text-slate-900">
      {/* Corporate Header */}
      <header className="sticky top-0 z-20 border-b border-sky-200/80 bg-white/90 backdrop-blur">
        <div className="mx-auto flex max-w-7xl items-center justify-between px-4 py-3 sm:px-6">
          <div className="flex items-center gap-3">
            <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-gradient-to-br from-sky-600 to-blue-800 text-white shadow-sm">
              <Zap className="h-5 w-5" />
            </div>
            <div>
              <h1 className="text-base font-bold tracking-tight text-slate-900 sm:text-lg">
                Brainmagic AI Tutor
              </h1>
              <div className="flex items-center gap-2 text-xs">
                <span className="inline-flex items-center gap-1.5 font-medium text-emerald-700">
                  <span className="h-2 w-2 rounded-full bg-emerald-500" />
                  Online (Simulated Preview)
                </span>
                <span className="hidden text-slate-400 sm:inline">•</span>
                <span className="hidden text-slate-500 sm:inline">
                  No AWS Live Call Active
                </span>
              </div>
            </div>
          </div>

          <div className="relative">
            <button
              onClick={() => setProfileOpen((v) => !v)}
              className="flex items-center gap-2 rounded-full border border-slate-200 bg-white px-3 py-1.5 text-sm text-slate-700 shadow-sm transition hover:bg-slate-50"
            >
              <span className="flex h-7 w-7 items-center justify-center rounded-full bg-sky-100 text-sky-700">
                <User className="h-4 w-4" />
              </span>
              <span className="hidden font-medium sm:inline">Preview User</span>
              <ChevronDown className="h-4 w-4 text-slate-400" />
            </button>
            {profileOpen && (
              <div className="absolute right-0 mt-2 w-56 rounded-xl border border-slate-200 bg-white p-2 text-xs shadow-lg">
                <div className="border-b border-slate-100 px-3 py-2 text-slate-500">
                  Design Preview Mode (Mock Voice)
                </div>
                <button
                  onClick={() => {
                    setProfileOpen(false);
                    fileInputRef.current?.click();
                  }}
                  className="mt-1 flex w-full items-center gap-2 rounded-lg px-3 py-2 text-left text-slate-700 hover:bg-sky-50"
                >
                  <Upload className="h-3.5 w-3.5 text-sky-600" />
                  Load Authorized GLB Model
                </button>
              </div>
            )}
          </div>
        </div>
      </header>

      {/* Main Responsive Split Layout */}
      <main className="mx-auto max-w-7xl px-4 py-6 sm:px-6">
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
          {/* LEFT: 3D Human Avatar Stage */}
          <section className="flex flex-col gap-4 lg:col-span-5">
            <div className="rounded-3xl border border-sky-200/80 bg-white p-4 shadow-md">
              <div className="mb-2 flex items-center justify-between text-xs">
                <span className="rounded-full bg-sky-100 px-2.5 py-1 font-semibold text-sky-800">
                  State: {state}
                </span>
                <span className="rounded-full bg-amber-50 px-2.5 py-1 font-medium text-amber-800">
                  {modelReport.isPlaceholderRig ? "Temporary Placeholder Rig" : "GLB Character Loaded"}
                </span>
              </div>

              <div className="overflow-hidden rounded-2xl bg-gradient-to-b from-sky-100 via-blue-50 to-slate-100">
                <AvatarScene
                  controller={controller}
                  modelUrl={modelUrl}
                  simulatedLipSync={simulatedLipSync}
                  heightClassName="h-[360px] sm:h-[420px]"
                  onDiagnostics={updateDiagnostics}
                  onModelReport={setModelReport}
                />
              </div>

              {/* Compact Diagnostics Strip */}
              <div className="mt-3 grid grid-cols-3 gap-2 rounded-xl bg-slate-50 p-2.5 text-center text-[11px]">
                <div>
                  <div className="text-slate-400">FPS</div>
                  <div className="font-bold text-slate-800">{diagnostics.fps}</div>
                </div>
                <div>
                  <div className="text-slate-400">Mode</div>
                  <div className="truncate font-bold text-sky-700">
                    {lipSyncMode === "amplitude_energy" ? "Amplitude" : "Viseme"}
                  </div>
                </div>
                <div>
                  <div className="text-slate-400">Viseme</div>
                  <div className="font-bold text-slate-800">{diagnostics.activeViseme}</div>
                </div>
              </div>

              {/* Hidden GLB Upload Input */}
              <input
                ref={fileInputRef}
                type="file"
                accept=".glb,.gltf"
                onChange={handleGlbPick}
                className="hidden"
              />
            </div>

            {/* Primary Circular Call Controls */}
            <div className="flex items-center justify-center gap-10 rounded-3xl border border-sky-200/80 bg-white px-6 py-5 shadow-md">
              <div className="flex flex-col items-center gap-2">
                <button
                  onClick={handleStartCall}
                  aria-label="Start Call"
                  className="flex h-16 w-16 items-center justify-center rounded-full bg-gradient-to-br from-sky-500 to-blue-700 text-white shadow-lg shadow-blue-500/30 transition hover:scale-105 active:scale-95"
                >
                  <Mic className="h-7 w-7" />
                </button>
                <span className="text-xs font-semibold text-slate-700">Start Call</span>
              </div>

              <div className="flex flex-col items-center gap-2">
                <button
                  onClick={handleEndCall}
                  aria-label="End Call"
                  className="flex h-16 w-16 items-center justify-center rounded-full bg-gradient-to-br from-rose-500 to-red-700 text-white shadow-lg shadow-red-500/30 transition hover:scale-105 active:scale-95"
                >
                  <PhoneOff className="h-7 w-7" />
                </button>
                <span className="text-xs font-semibold text-slate-700">End Call</span>
              </div>
            </div>
          </section>

          {/* RIGHT: Conversation Panel & Preview Controls */}
          <section className="flex flex-col gap-4 lg:col-span-7">
            <div className="flex h-[460px] flex-col rounded-3xl border border-sky-200/80 bg-white shadow-md sm:h-[510px]">
              <div className="flex items-center justify-between border-b border-slate-100 px-5 py-3.5">
                <div>
                  <h2 className="text-sm font-bold text-slate-900">Conversation</h2>
                  <p className="text-[11px] text-slate-500">
                    Simulated local session • Browser-side WebGL rendering
                  </p>
                </div>
                <div className="flex items-center gap-1.5">
                  {(["amplitude_energy", "viseme_approx"] as LipSyncMode[]).map((m) => (
                    <button
                      key={m}
                      onClick={() => setLipSyncMode(m)}
                      className={`rounded-full px-2.5 py-1 text-[11px] font-medium transition ${
                        lipSyncMode === m
                          ? "bg-sky-600 text-white"
                          : "bg-slate-100 text-slate-600 hover:bg-slate-200"
                      }`}
                    >
                      {m === "amplitude_energy" ? "Mode A" : "Mode B"}
                    </button>
                  ))}
                </div>
              </div>

              <div className="flex-1 space-y-4 overflow-y-auto px-5 py-4">
                {messages.map((m) => (
                  <div
                    key={m.id}
                    className={`flex items-start gap-3 ${m.role === "user" ? "flex-row-reverse" : ""}`}
                  >
                    <div
                      className={`flex h-8 w-8 shrink-0 items-center justify-center rounded-full ${
                        m.role === "user"
                          ? "bg-blue-600 text-white"
                          : "bg-sky-100 text-sky-700"
                      }`}
                    >
                      {m.role === "user" ? <User className="h-4 w-4" /> : <Bot className="h-4 w-4" />}
                    </div>
                    <div
                      className={`max-w-[78%] rounded-2xl px-4 py-2.5 text-sm shadow-sm ${
                        m.role === "user"
                          ? "rounded-tr-sm bg-blue-600 text-white"
                          : "rounded-tl-sm border border-slate-100 bg-slate-50 text-slate-800"
                      }`}
                    >
                      <p>{m.text}</p>
                      <p
                        className={`mt-1 text-[10px] ${
                          m.role === "user" ? "text-blue-100" : "text-slate-400"
                        }`}
                      >
                        {m.time}
                      </p>
                    </div>
                  </div>
                ))}
              </div>

              {/* Simulated State Toolbar */}
              <div className="flex flex-wrap items-center gap-2 border-t border-slate-100 bg-slate-50/70 px-4 py-3 rounded-b-3xl">
                {(["LISTENING", "THINKING", "SPEAKING", "INTERRUPTED"] as AvatarLifecycleState[]).map((s) => (
                  <button
                    key={s}
                    onClick={() => handleState(s)}
                    className={`rounded-lg border px-2.5 py-1 text-xs font-medium transition ${
                      state === s
                        ? "border-sky-500 bg-sky-600 text-white"
                        : "border-slate-200 bg-white text-slate-700 hover:bg-sky-50"
                    }`}
                  >
                    {s}
                  </button>
                ))}
                <button
                  onClick={() => handleState(paused ? "RESUMED" : "PAUSED")}
                  className="inline-flex items-center gap-1 rounded-lg border border-slate-200 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-sky-50"
                >
                  {paused ? <Play className="h-3 w-3" /> : <Pause className="h-3 w-3" />}
                  {paused ? "Resume" : "Pause"}
                </button>
                <button
                  onClick={() => fileInputRef.current?.click()}
                  className="ml-auto inline-flex items-center gap-1 rounded-lg border border-sky-200 bg-sky-50 px-2.5 py-1 text-xs font-medium text-sky-700 hover:bg-sky-100"
                >
                  <Upload className="h-3 w-3" />
                  Load .GLB
                </button>
              </div>
            </div>

            {/* Honest Asset & Disclosure Banner */}
            <div className="rounded-2xl border border-amber-200 bg-amber-50/90 px-4 py-2.5 text-xs text-amber-900">
              <strong>Design Preview Notice:</strong> No authorized rigged human <code>.glb</code> model exists locally yet, so the temporary procedural placeholder bust is displayed. Load an authorized ARKit-rigged <code>.glb</code> via <strong>Load .GLB</strong> above to verify real skeletal bones and morph targets. Native Hindi audio validation remains pending.
            </div>
          </section>
        </div>
      </main>
    </div>
  );
}

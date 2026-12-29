"use client";

import React, { useEffect, useRef, useState } from "react";
import {
  AlertTriangle,
  BookOpen,
  CheckCircle2,
  Languages,
  Mic,
  MicOff,
  RotateCcw,
  Send,
  Square,
  Volume2,
  VolumeX,
} from "lucide-react";
import { RobotTutorAvatar } from "@/components/RobotTutorAvatar";
import {
  type AppLang,
  type ChatTurn,
  type ProductItem,
  type ProgressItem,
  type RobotState,
  type TopicItem,
  type TutorMode,
  WS_BASE,
  fetchProducts,
  fetchProgress,
  fetchTopics,
  resetTutorSession,
  sendChatRest,
} from "@/lib/tutor-api";

const ADAPTIVE_CHIPS = [
  "Explain simply",
  "Tell me everything briefly",
  "Explain step by step",
  "Next point",
  "Why is this important?",
  "Give me an example",
  "Ask me a question",
];

export default function JaiTutorPage() {
  const [sessionId, setSessionId] = useState("jai-session-local");
  const [lang, setLang] = useState<AppLang>("en-IN");
  const [mode, setMode] = useState<TutorMode>("guided");
  const [robotState, setRobotState] = useState<RobotState>("idle");
  const [ttsEnabled, setTtsEnabled] = useState(true);
  const [wsConnected, setWsConnected] = useState(false);

  const [products, setProducts] = useState<ProductItem[]>([]);
  const [selectedProduct, setSelectedProduct] = useState<string | null>(null);
  const [topics, setTopics] = useState<TopicItem[]>([]);
  const [progress, setProgress] = useState<ProgressItem[]>([]);

  const [input, setInput] = useState("");
  const [turns, setTurns] = useState<ChatTurn[]>([
    {
      role: "assistant",
      content:
        "Welcome to JAI AI Tutor. Which product would you like to learn about: Trailer Mechanical Suspension (TMS), Trailer Air Suspension (TAS) or Trailer Axle (TA)?",
      suggested_options: [
        "Trailer Mechanical Suspension",
        "Trailer Air Suspension",
        "Trailer Axle",
      ],
    },
  ]);

  const wsRef = useRef<WebSocket | null>(null);
  const bottomRef = useRef<HTMLDivElement | null>(null);
  const recognitionRef = useRef<any>(null);

  useEffect(() => {
    const id = `jai-${Math.random().toString(36).slice(2, 10)}`;
    setSessionId(id);
    fetchProducts().then(setProducts).catch(() => {});
  }, []);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [turns]);

  useEffect(() => {
    if (!sessionId || sessionId === "jai-session-local") return;
    const ws = new WebSocket(`${WS_BASE}/api/v1/ws/voice/${sessionId}`);
    ws.onopen = () => setWsConnected(true);
    ws.onclose = () => setWsConnected(false);
    ws.onmessage = (ev) => {
      try {
        const payload = JSON.parse(ev.data);
        if (payload.event === "thinking") {
          setRobotState("thinking");
        } else if (payload.event === "assistant_response") {
          handleAssistantPayload(payload);
        }
      } catch {
        // Ignore malformed messages
      }
    };
    wsRef.current = ws;
    return () => {
      ws.close();
    };
  }, [sessionId]);

  function speakText(text: string, targetLang: AppLang) {
    if (!ttsEnabled || typeof window === "undefined" || !("speechSynthesis" in window)) {
      setRobotState("idle");
      return;
    }
    window.speechSynthesis.cancel();
    const utter = new SpeechSynthesisUtterance(text.slice(0, 600));
    utter.lang = targetLang;
    utter.onstart = () => setRobotState("speaking");
    utter.onend = () => setRobotState("idle");
    utter.onerror = () => setRobotState("idle");
    window.speechSynthesis.speak(utter);
  }

  function handleAssistantPayload(data: any) {
    setTurns((prev) => [
      ...prev,
      {
        role: "assistant",
        content: data.answer || "",
        intent: data.intent,
        sources: data.sources || [],
        tools_used: data.tools_used || [],
        conflicts: data.conflicts || [],
        suggested_options: data.suggested_options || [],
        latency_ms: data.latency_ms,
      },
    ]);
    if (data.selected_product_code && data.selected_product_code !== selectedProduct) {
      setSelectedProduct(data.selected_product_code);
      fetchTopics(data.selected_product_code).then(setTopics).catch(() => {});
    }
    fetchProgress(sessionId).then(setProgress).catch(() => {});
    speakText(data.answer || "", (data.language as AppLang) || lang);
  }

  async function sendMessage(text: string) {
    const clean = text.trim();
    if (!clean) return;
    setInput("");
    setTurns((prev) => [...prev, { role: "user", content: clean }]);
    setRobotState("thinking");

    if (wsRef.current && wsRef.current.readyState === WebSocket.OPEN) {
      wsRef.current.send(
        JSON.stringify({ type: "text_input", text: clean, language: lang, mode })
      );
      return;
    }
    try {
      const data = await sendChatRest(sessionId, clean, lang, mode);
      handleAssistantPayload(data);
    } catch {
      setTurns((prev) => [
        ...prev,
        {
          role: "assistant",
          content: "Unable to reach the JAI AI Tutor backend. Please ensure the server is running on port 8005.",
        },
      ]);
      setRobotState("idle");
    }
  }

  function toggleMic() {
    if (typeof window === "undefined") return;
    const SpeechRec = (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition;
    if (!SpeechRec) {
      alert("Voice recognition is not supported in this browser. Please type your question or use Chrome/Edge.");
      return;
    }
    if (robotState === "listening" && recognitionRef.current) {
      recognitionRef.current.stop();
      setRobotState("idle");
      return;
    }
    const rec = new SpeechRec();
    rec.lang = lang;
    rec.interimResults = false;
    rec.maxAlternatives = 1;
    rec.onstart = () => setRobotState("listening");
    rec.onresult = (event: any) => {
      const transcript = event.results?.[0]?.[0]?.transcript;
      if (transcript) sendMessage(transcript);
    };
    rec.onerror = () => setRobotState("idle");
    rec.onend = () => {
      setRobotState((prev) => (prev === "listening" ? "idle" : prev));
    };
    recognitionRef.current = rec;
    rec.start();
  }

  function stopSpeaking() {
    if (typeof window !== "undefined" && "speechSynthesis" in window) {
      window.speechSynthesis.cancel();
    }
    if (wsRef.current?.readyState === WebSocket.OPEN) {
      wsRef.current.send(JSON.stringify({ type: "interrupt" }));
    }
    setRobotState("idle");
  }

  async function selectProduct(code: string, name: string) {
    setSelectedProduct(code);
    fetchTopics(code).then(setTopics).catch(() => {});
    await sendMessage(name);
  }

  async function handleReset() {
    stopSpeaking();
    await resetTutorSession(sessionId).catch(() => {});
    setSelectedProduct(null);
    setTopics([]);
    setProgress([]);
    setTurns([
      {
        role: "assistant",
        content:
          lang === "hi-IN"
            ? "JAI AI ट्यूटर में आपका स्वागत है। आप कौन से प्रोडक्ट के बारे में सीखना चाहते हैं: ट्रेलर मैकेनिकल सस्पेंशन (TMS), ट्रेलर एयर सस्पेंशन (TAS) या ट्रेलर एक्सल (TA)?"
            : "Welcome to JAI AI Tutor. Which product would you like to learn about: Trailer Mechanical Suspension (TMS), Trailer Air Suspension (TAS) or Trailer Axle (TA)?",
      },
    ]);
  }

  return (
    <div className="mx-auto flex min-h-screen max-w-7xl flex-col gap-4 p-4 lg:p-6">
      {/* Header */}
      <header className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-slate-800 bg-slate-900/90 px-5 py-3.5 shadow-lg">
        <div className="flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-jai-red font-bold text-white shadow">
            JAI
          </div>
          <div>
            <h1 className="text-lg font-semibold text-white">JAI AI Technical Voice Tutor</h1>
            <p className="text-xs text-slate-400">
              Trailer Suspension System & Axles • Handbook R1/Nov&apos;26 •{" "}
              <span className={wsConnected ? "text-emerald-400" : "text-amber-400"}>
                {wsConnected ? "Live WS Connected" : "REST Ready"}
              </span>
            </p>
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <div className="flex items-center rounded-lg border border-slate-700 bg-slate-800 p-0.5 text-xs">
            {(["guided", "quick_qa", "assessment"] as TutorMode[]).map((m) => (
              <button
                key={m}
                onClick={() => setMode(m)}
                className={`rounded-md px-2.5 py-1 font-medium transition ${
                  mode === m ? "bg-jai-red text-white" : "text-slate-300 hover:text-white"
                }`}
              >
                {m === "guided" ? "Guided" : m === "quick_qa" ? "Quick Q&A" : "Assessment"}
              </button>
            ))}
          </div>
          <button
            onClick={() => {
              const next: AppLang = lang === "en-IN" ? "hi-IN" : "en-IN";
              setLang(next);
              sendMessage(next === "hi-IN" ? "switch to hindi" : "switch to english");
            }}
            className="flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-800 px-3 py-1.5 text-xs font-medium text-slate-200 hover:border-sky-500"
          >
            <Languages className="h-3.5 w-3.5" />
            {lang === "en-IN" ? "English / हिंदी" : "हिंदी / English"}
          </button>
          <button
            onClick={() => setTtsEnabled((v) => !v)}
            className="rounded-lg border border-slate-700 bg-slate-800 p-1.5 text-slate-300 hover:text-white"
            title="Toggle Voice Playback"
          >
            {ttsEnabled ? <Volume2 className="h-4 w-4" /> : <VolumeX className="h-4 w-4" />}
          </button>
          <button
            onClick={handleReset}
            className="flex items-center gap-1 rounded-lg border border-slate-700 bg-slate-800 px-2.5 py-1.5 text-xs text-slate-300 hover:text-white"
          >
            <RotateCcw className="h-3.5 w-3.5" /> Reset
          </button>
        </div>
      </header>

      {/* Main Grid */}
      <div className="grid flex-1 grid-cols-1 gap-4 lg:grid-cols-12">
        {/* Left Sidebar: Robot + Products (TMS -> TAS -> TA) + Topics + Progress */}
        <aside className="flex flex-col gap-4 lg:col-span-4">
          <div className="rounded-2xl border border-slate-800 bg-slate-900 p-4 shadow">
            <RobotTutorAvatar state={robotState} />
            <div className="mt-2 flex items-center justify-center gap-2">
              <button
                onClick={toggleMic}
                className={`flex items-center gap-2 rounded-full px-5 py-2.5 text-sm font-semibold shadow transition ${
                  robotState === "listening"
                    ? "bg-emerald-600 text-white"
                    : "bg-jai-red text-white hover:bg-red-700"
                }`}
              >
                {robotState === "listening" ? <MicOff className="h-4 w-4" /> : <Mic className="h-4 w-4" />}
                {robotState === "listening" ? "Stop Listening" : "Speak to Tutor"}
              </button>
              {robotState === "speaking" && (
                <button
                  onClick={stopSpeaking}
                  className="flex items-center gap-1 rounded-full border border-rose-500/60 bg-rose-950 px-3 py-2 text-xs text-rose-200"
                >
                  <Square className="h-3.5 w-3.5" /> Stop
                </button>
              )}
            </div>
          </div>

          {/* Approved Product Sequence: TMS -> TAS -> TA */}
          <div className="rounded-2xl border border-slate-800 bg-slate-900 p-4 shadow">
            <h2 className="mb-3 text-xs font-semibold uppercase tracking-wider text-slate-400">
              Products (Approved Sequence)
            </h2>
            <div className="flex flex-col gap-2">
              {(products.length
                ? products
                : [
                    { code: "TMS", name: "Trailer Mechanical Suspension", variants: ["Tandem", "Tridem"], sequence_order: 1 },
                    { code: "TAS", name: "Trailer Air Suspension", variants: ["Fixed Module", "Lift Module"], sequence_order: 2 },
                    { code: "TA", name: "Trailer Axle", variants: ["ABS Axle"], sequence_order: 3 },
                  ]
              ).map((p) => (
                <button
                  key={p.code}
                  onClick={() => selectProduct(p.code, p.name)}
                  className={`rounded-xl border px-3.5 py-2.5 text-left transition ${
                    selectedProduct === p.code
                      ? "border-jai-red bg-red-950/40 text-white"
                      : "border-slate-800 bg-slate-950/60 text-slate-200 hover:border-slate-600"
                  }`}
                >
                  <div className="flex items-center justify-between">
                    <span className="text-sm font-semibold">
                      {p.sequence_order}. {p.name}
                    </span>
                    <span className="rounded bg-slate-800 px-1.5 py-0.5 text-[10px] font-bold text-sky-300">
                      {p.code}
                    </span>
                  </div>
                  <p className="mt-1 text-[11px] text-slate-400">
                    {(p.variants || []).join(" • ")}
                  </p>
                </button>
              ))}
            </div>
          </div>

          {/* Dynamic Topics */}
          {topics.length > 0 && (
            <div className="rounded-2xl border border-slate-800 bg-slate-900 p-4 shadow">
              <h2 className="mb-2.5 text-xs font-semibold uppercase tracking-wider text-slate-400">
                Topics for {selectedProduct}
              </h2>
              <div className="flex flex-wrap gap-1.5">
                {topics.map((t) => (
                  <button
                    key={t.slug}
                    onClick={() => sendMessage(`${selectedProduct} ${t.name}`)}
                    className="rounded-lg border border-slate-700 bg-slate-800 px-2.5 py-1.5 text-xs text-slate-200 hover:border-sky-400 hover:text-white"
                  >
                    {lang === "hi-IN" ? t.hindi_name || t.name : t.name}
                  </button>
                ))}
              </div>
            </div>
          )}

          {/* Learning Progress */}
          {progress.length > 0 && (
            <div className="rounded-2xl border border-slate-800 bg-slate-900 p-4 shadow">
              <h2 className="mb-2 text-xs font-semibold uppercase tracking-wider text-slate-400">
                Learning Progress
              </h2>
              <div className="flex flex-col gap-2">
                {progress.map((pr, idx) => (
                  <div key={idx} className="rounded-lg bg-slate-950/70 p-2 text-xs">
                    <div className="flex items-center justify-between text-slate-200">
                      <span>
                        {pr.product_code} — {pr.topic_slug.replace(/_/g, " ")}
                      </span>
                      <span className="flex items-center gap-1 text-emerald-400">
                        <CheckCircle2 className="h-3 w-3" /> {pr.mastery_score}%
                      </span>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}
        </aside>

        {/* Right Panel: Conversation Transcript & Input */}
        <main className="flex flex-col rounded-2xl border border-slate-800 bg-slate-900 shadow lg:col-span-8">
          <div className="flex-1 space-y-3 overflow-y-auto p-4 max-h-[62vh]">
            {turns.map((turn, idx) => (
              <div
                key={idx}
                className={`flex flex-col ${turn.role === "user" ? "items-end" : "items-start"}`}
              >
                <div
                  className={`max-w-[88%] whitespace-pre-wrap rounded-2xl px-4 py-3 text-sm leading-relaxed shadow ${
                    turn.role === "user"
                      ? "bg-jai-red text-white"
                      : "border border-slate-800 bg-slate-950 text-slate-100"
                  }`}
                >
                  {turn.content}
                </div>

                {/* Conflicts */}
                {turn.conflicts && turn.conflicts.length > 0 && (
                  <div className="mt-1.5 flex max-w-[88%] items-start gap-1.5 rounded-lg border border-amber-500/40 bg-amber-950/50 px-3 py-1.5 text-[11px] text-amber-200">
                    <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
                    <span>{turn.conflicts[0]}</span>
                  </div>
                )}

                {/* Sources */}
                {turn.sources && turn.sources.length > 0 && (
                  <div className="mt-1.5 flex flex-wrap gap-1.5">
                    {turn.sources.map((s, si) => (
                      <span
                        key={si}
                        className="inline-flex items-center gap-1 rounded-full border border-slate-700 bg-slate-800/80 px-2.5 py-0.5 text-[11px] text-sky-300"
                      >
                        <BookOpen className="h-3 w-3" />
                        {s.label} • p.{s.printed_page} (PDF {s.physical_pdf_page})
                      </span>
                    ))}
                    {typeof turn.latency_ms === "number" && (
                      <span className="rounded-full bg-slate-800 px-2 py-0.5 text-[10px] text-slate-400">
                        {turn.latency_ms} ms
                      </span>
                    )}
                  </div>
                )}

                {/* Suggested Options */}
                {turn.suggested_options && turn.suggested_options.length > 0 && (
                  <div className="mt-2 flex flex-wrap gap-1.5">
                    {turn.suggested_options.map((opt, oi) => (
                      <button
                        key={oi}
                        onClick={() => sendMessage(opt)}
                        className="rounded-full border border-sky-500/40 bg-sky-950/40 px-3 py-1 text-xs text-sky-200 hover:bg-sky-900/60"
                      >
                        {opt}
                      </button>
                    ))}
                  </div>
                )}
              </div>
            ))}
            <div ref={bottomRef} />
          </div>

          {/* Adaptive Teaching Quick Controls */}
          <div className="flex flex-wrap gap-1.5 border-t border-slate-800 px-4 py-2.5">
            {ADAPTIVE_CHIPS.map((chip) => (
              <button
                key={chip}
                onClick={() => sendMessage(chip)}
                className="rounded-full border border-slate-700 bg-slate-800/70 px-3 py-1 text-[11px] text-slate-300 hover:border-sky-400 hover:text-white"
              >
                {chip}
              </button>
            ))}
          </div>

          {/* Text Input Bar */}
          <form
            onSubmit={(e) => {
              e.preventDefault();
              sendMessage(input);
            }}
            className="flex items-center gap-2 border-t border-slate-800 p-3"
          >
            <input
              type="text"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder={
                lang === "hi-IN"
                  ? "अपना तकनीकी सवाल लिखें या माइक बटन दबाएं..."
                  : "Ask about TMS, TAS, TA, torque, maintenance, warranty, parts, or service centres..."
              }
              className="flex-1 rounded-xl border border-slate-700 bg-slate-950 px-4 py-2.5 text-sm text-white placeholder-slate-500 focus:border-sky-500 focus:outline-none"
            />
            <button
              type="submit"
              className="flex h-10 w-10 items-center justify-center rounded-xl bg-jai-red text-white hover:bg-red-700"
              aria-label="Send message"
            >
              <Send className="h-4 w-4" />
            </button>
          </form>
        </main>
      </div>
    </div>
  );
}

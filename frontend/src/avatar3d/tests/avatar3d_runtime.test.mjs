import test from "node:test";
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import { pathToFileURL } from "node:url";

const OUT_DIR = path.resolve(process.cwd(), ".tmp_avatar3d_test_build");
const TSC_BIN = path.resolve(process.cwd(), "node_modules/typescript/bin/tsc");

// Compile pure TS engines/adapters once for executable runtime testing
fs.rmSync(OUT_DIR, { recursive: true, force: true });
execFileSync(
  process.execPath,
  [
    TSC_BIN,
    "--module", "commonjs",
    "--target", "ES2020",
    "--moduleResolution", "node",
    "--esModuleInterop",
    "--skipLibCheck",
    "--outDir", OUT_DIR,
    "src/avatar3d/state/AvatarStateMachine.ts",
    "src/avatar3d/engines/AudioVisemeEngine.ts",
    "src/avatar3d/engines/FacialExpressionEngine.ts",
    "src/avatar3d/engines/SkeletalAnimationEngine.ts",
    "src/avatar3d/engines/AvatarAnimationController.ts",
    "src/avatar3d/adapters/MorphTargetAdapter.ts",
    "src/avatar3d/adapters/VoiceAvatarBridge.ts",
    "src/avatar3d/state/ConversationTranscriptStore.ts",
    "src/avatar3d/adapters/VoiceTranscriptBridge.ts",
    "src/avatar3d/adapters/TutorVoiceWebSocketClient.ts",
  ],
  { stdio: "inherit" }
);

const loadMod = (rel) => import(pathToFileURL(path.join(OUT_DIR, rel)).href);
const { AvatarStateMachine } = await loadMod("state/AvatarStateMachine.js");
const { AudioVisemeEngine } = await loadMod("engines/AudioVisemeEngine.js");
const { FacialExpressionEngine } = await loadMod("engines/FacialExpressionEngine.js");
const { SkeletalAnimationEngine } = await loadMod("engines/SkeletalAnimationEngine.js");
const { AvatarAnimationController } = await loadMod("engines/AvatarAnimationController.js");
const { MorphTargetAdapter } = await loadMod("adapters/MorphTargetAdapter.js");
const { VoiceAvatarBridge } = await loadMod("adapters/VoiceAvatarBridge.js");
const { ConversationTranscriptStore } = await loadMod("state/ConversationTranscriptStore.js");
const { VoiceTranscriptBridge } = await loadMod("adapters/VoiceTranscriptBridge.js");
const { decodePcm16LeBase64ToFloat32 } = await loadMod("adapters/TutorVoiceWebSocketClient.js");

test("runtime: AvatarStateMachine transitions, invalid state rejection & idempotency", () => {
  const sm = new AvatarStateMachine();
  assert.equal(sm.state, "IDLE");
  assert.equal(sm.transition("START_CALL"), "LISTENING");
  const lenBefore = sm.history.length;
  assert.equal(sm.transition("START_CALL"), "LISTENING");
  assert.equal(sm.history.length, lenBefore); // idempotent
  assert.equal(sm.transition("THINKING"), "THINKING");
  assert.equal(sm.transition("SPEAKING"), "SPEAKING");
  assert.equal(sm.isMouthActiveAllowed(), true);
  assert.equal(sm.transition("PAUSED"), "PAUSED");
  assert.equal(sm.isMouthActiveAllowed(), false);
  assert.equal(sm.transition("RESUMED"), "SPEAKING");
  assert.equal(sm.transition("INTERRUPTED"), "LISTENING");
  assert.equal(sm.isMouthActiveAllowed(), false);
  assert.equal(sm.transition("END_CALL"), "IDLE");
  assert.throws(() => sm.transition("BAD_STATE"), /Invalid avatar lifecycle state/);
});

test("runtime: AudioVisemeEngine Mode A/B, sensitivity, viseme blending & silence closure", () => {
  const eng = new AudioVisemeEngine();
  eng.setMode("viseme_approx");
  eng.configure({ sensitivity: 1.2, visemeBlendRate: 0.5 });

  // High-frequency vowel -> ee
  const f1 = eng.evaluateFromLevels(0.7, 0.1, 0.2, 0.85, true);
  assert.equal(f1.isSpeaking, true);
  assert.ok(f1.mouthOpen > 0.2);
  assert.equal(f1.viseme, "ee");
  assert.ok(eng.getVisemeWeights().ee > 0.4);

  // Silence closes mouth quickly
  let fSil = f1;
  for (let i = 0; i < 15; i++) {
    fSil = eng.evaluateFromLevels(0.0, 0.0, 0.0, 0.0, true);
  }
  assert.equal(fSil.isSpeaking, false);
  assert.equal(fSil.mouthOpen, 0);
  assert.equal(fSil.viseme, "sil");

  // Disallowed speaking immediately zeroes mouth
  eng.evaluateFromLevels(0.8, 0.5, 0.5, 0.5, true);
  const fBlocked = eng.evaluateFromLevels(0.8, 0.5, 0.5, 0.5, false);
  assert.equal(fBlocked.mouthOpen, 0);
  assert.equal(fBlocked.isSpeaking, false);
});

test("runtime: MorphTargetAdapter resolves ARKit & alternative aliases safely", () => {
  const adapter = new MorphTargetAdapter();
  const syntheticMesh = {
    morphTargetDictionary: { viseme_aa: 0, blinkLeft: 1, blinkRight: 2, Smile_L: 3 },
    morphTargetInfluences: [0, 0, 0, 0],
  };
  const avail = adapter.detectAvailableTargets(syntheticMesh);
  assert.equal(adapter.hasARKitSupport(avail), true);

  const applied = adapter.apply(
    syntheticMesh,
    {
      blinkLeft: 0.8,
      blinkRight: 0.75,
      eyeGazeX: 0,
      eyeGazeY: 0,
      browRaise: 0.2,
      smile: 0.3,
      jawOpen: 0.6,
      mouthFunnel: 0.1,
      mouthSmile: 0.3,
      expressionName: "speaking",
    },
    "aa"
  );
  assert.equal(applied, 4);
  assert.ok(syntheticMesh.morphTargetInfluences[0] >= 0.6);
  assert.equal(syntheticMesh.morphTargetInfluences[1], 0.8);

  // Missing morph targets do not crash
  assert.equal(adapter.apply({}, { jawOpen: 0.5, blinkLeft: 0, blinkRight: 0, eyeGazeX: 0, eyeGazeY: 0, browRaise: 0, smile: 0, mouthFunnel: 0, mouthSmile: 0, expressionName: "neutral" }), 0);
});

test("runtime: FacialExpressionEngine & SkeletalAnimationEngine postures & gestures", () => {
  const fe = new FacialExpressionEngine();
  const sk = new SkeletalAnimationEngine();
  const speakLip = { mouthOpen: 0.5, mouthWidth: 0.6, audioLevel: 0.7, isSpeaking: true, mode: "viseme_approx", viseme: "aa" };
  const expr = fe.sample(1.0, 0.05, "SPEAKING", speakLip, 1.0);
  assert.equal(expr.expressionName, "speaking");
  assert.ok(expr.jawOpen > 0.1);

  const pose = sk.sample(1.2, 0.05, "SPEAKING", 0.8);
  assert.ok(Math.abs(pose.handGestureIntensity) > 0.05);
  assert.ok(Math.abs(pose.spineBreath) > 0.001);

  // Paused freezes skeletal pose
  const frozen = sk.sample(3.5, 0.05, "PAUSED", 0.9);
  assert.deepEqual(frozen, pose);
});

test("runtime: VoiceAvatarBridge dedup, stale seq, bounded queue, latency, timeout & 10-session stability", () => {
  const ctrl = new AvatarAnimationController();
  const bridge = new VoiceAvatarBridge(ctrl, { maxQueueSize: 4, maxSeenIds: 10, staleDriftMs: 100 });
  const t0 = Date.now();

  assert.equal(bridge.handleEvent({ type: "session_started", eventId: "e1", seq: 1 }, t0), "LISTENING");
  // Duplicate event ignored
  bridge.handleEvent({ type: "tool_call_start", eventId: "e1", seq: 2 }, t0);
  assert.equal(bridge.getMetrics().droppedDuplicate, 1);

  // Valid thinking -> speaking
  assert.equal(bridge.handleEvent({ type: "tool_call_start", eventId: "e2", seq: 2 }, t0), "THINKING");
  assert.equal(bridge.handleEvent({ type: "speaking_start", eventId: "e3", seq: 3 }, t0), "SPEAKING");

  // Stale seq rejected
  bridge.handleEvent({ type: "tool_call_start", eventId: "e_old", seq: 1 }, t0);
  assert.equal(bridge.getMetrics().droppedStale, 1);

  // Overflow bounded queue (max 4)
  for (let i = 0; i < 6; i++) {
    bridge.handleEvent(
      { type: "audio_chunk", eventId: `a${i}`, seq: 10 + i, timestampMs: t0, audioLevel: 0.6, lowEnergy: 0.4, midEnergy: 0.4, highEnergy: 0.3 },
      t0 + 10
    );
  }
  assert.equal(bridge.getMetrics().queueDepth, 4);
  assert.equal(bridge.getMetrics().droppedOverflow, 2);
  assert.ok(bridge.getMetrics().lastAudioToMouthLatencyMs <= 100);

  // Interruption immediately clears queue & closes mouth
  assert.equal(bridge.handleEvent({ type: "interrupted", eventId: "int1" }, t0 + 20), "LISTENING");
  assert.equal(bridge.getMetrics().queueDepth, 0);
  assert.equal(ctrl.visemeEngine.getFrame().mouthOpen, 0);
  assert.ok(bridge.getMetrics().lastInterruptionLatencyMs < 50);

  // Timeout recovery
  assert.equal(bridge.handleEvent({ type: "timeout", eventId: "to1" }, t0 + 30), "IDLE");
  assert.equal(bridge.getMetrics().lastError, "session_timeout");
  assert.equal(bridge.getMetrics().sessionActive, false);

  // 10 repeated sessions stay bounded
  for (let s = 0; s < 10; s++) {
    bridge.resetSession();
    assert.equal(bridge.handleEvent({ type: "session_started", eventId: `s${s}_1`, seq: 1 }, t0), "LISTENING");
    assert.equal(bridge.handleEvent({ type: "speaking_start", eventId: `s${s}_2`, seq: 2 }, t0), "SPEAKING");
    assert.equal(bridge.handleEvent({ type: "closed", eventId: `s${s}_3`, seq: 3 }, t0), "IDLE");
    assert.equal(bridge.getMetrics().queueDepth, 0);
  }
});

test("runtime: VoiceTranscriptBridge partial->final, dedup, stale session, Hindi Unicode, interrupt & retention", () => {
  const store = new ConversationTranscriptStore({ maxMessages: 50, maxSeenIds: 50 });
  const tb = new VoiceTranscriptBridge(store);

  // Start session 1 with greeting
  let msgs = tb.handleEvent({ event: "session_started", session_id: "s1", greeting: "Hello!", event_id: "g1" });
  assert.equal(msgs.length, 1);

  // Partial user transcript replaced in-place (no duplicate bubble)
  msgs = tb.handleEvent({ event: "user_transcript", session_id: "s1", message_id: "u1", seq: 1, text: "Tell me...", is_final: false, event_id: "u1p" });
  assert.equal(msgs.length, 2);
  assert.equal(msgs[1].isFinal, false);

  // Duplicate event ignored
  msgs = tb.handleEvent({ event: "user_transcript", session_id: "s1", message_id: "u1", seq: 2, text: "DUP", is_final: false, event_id: "u1p" });
  assert.equal(msgs[1].text, "Tell me...");
  assert.equal(store.droppedDuplicate, 1);

  // Finalized user transcript replaces partial text
  msgs = tb.handleEvent({ event: "user_transcript", session_id: "s1", message_id: "u1", seq: 3, text: "ट्रेलर सस्पेंशन बताइए", is_final: true, language: "hi-IN" });
  assert.equal(msgs.length, 2);
  assert.equal(msgs[1].isFinal, true);
  assert.equal(msgs[1].text, "ट्रेलर सस्पेंशन बताइए");

  // Out-of-order stale partial rejected after finalize
  tb.handleEvent({ event: "user_transcript", session_id: "s1", message_id: "u1", seq: 2, text: "STALE", is_final: false });
  assert.equal(store.getMessages()[1].text, "ट्रेलर सस्पेंशन बताइए");

  // Progressive AI tutor response interrupted mid-stream
  tb.handleEvent({ event: "assistant_response", session_id: "s1", message_id: "t1", seq: 1, text: "Air suspension keeps...", is_final: false });
  msgs = tb.handleEvent({ event: "interrupted", session_id: "s1" });
  assert.equal(msgs[2].isFinal, true);
  assert.equal(msgs[2].interrupted, true);

  // Late chunk after interrupt is rejected
  tb.handleEvent({ event: "assistant_response", session_id: "s1", message_id: "t1", seq: 2, text: "STALE TAIL", is_final: false });
  assert.equal(store.getMessages()[2].text, "Air suspension keeps...");

  // End session retains transcript for review
  msgs = tb.handleEvent({ event: "session_ended", session_id: "s1" });
  assert.equal(msgs.length, 3);
  assert.equal(store.isSessionActive(), false);

  // New session rejects stale events from s1
  tb.handleEvent({ event: "session_started", session_id: "s2", greeting: "Welcome back!" });
  msgs = tb.handleEvent({ event: "assistant_response", session_id: "s1", message_id: "old", text: "LEAK", is_final: true });
  assert.equal(msgs.length, 1);
  assert.equal(store.droppedStaleSession >= 1, true);
});

test("runtime: 24kHz PCM decoding -> RMS analysis -> mouth open & silence closure", () => {
  // Synthesize 24kHz 16-bit mono PCM sine wave (200 ms = 4800 samples)
  const sr = 24000;
  const n = 4800;
  const buf = Buffer.alloc(n * 2);
  for (let i = 0; i < n; i++) {
    const val = Math.round(Math.sin((2 * Math.PI * 320 * i) / sr) * 18000);
    buf.writeInt16LE(val, i * 2);
  }
  const decoded = decodePcm16LeBase64ToFloat32(buf.toString("base64"));
  assert.equal(decoded.length, n);
  // Compute RMS
  let sumSq = 0;
  for (let i = 0; i < decoded.length; i++) sumSq += decoded[i] * decoded[i];
  const rms = Math.min(1.0, Math.sqrt(sumSq / decoded.length) * 3.5);
  assert.ok(rms > 0.5, `Expected active speech RMS > 0.5, got ${rms}`);

  const eng = new AudioVisemeEngine();
  const fSpeak = eng.evaluateFromLevels(rms, 0.5, 0.6, 0.3, true);
  assert.equal(fSpeak.isSpeaking, true);
  assert.ok(fSpeak.mouthOpen > 0.25);

  // Silence chunk (zeros) closes mouth cleanly
  const silBuf = Buffer.alloc(4800 * 2);
  const silDecoded = decodePcm16LeBase64ToFloat32(silBuf.toString("base64"));
  let silSum = 0;
  for (let i = 0; i < silDecoded.length; i++) silSum += silDecoded[i] * silDecoded[i];
  assert.equal(silSum, 0);
  let fClose = fSpeak;
  for (let k = 0; k < 20; k++) fClose = eng.evaluateFromLevels(0, 0, 0, 0, true);
  assert.equal(fClose.mouthOpen, 0);
  assert.equal(fClose.isSpeaking, false);

  // Truncated / empty PCM handled safely (zero crash)
  assert.equal(decodePcm16LeBase64ToFloat32("").length, 0);
  assert.equal(decodePcm16LeBase64ToFloat32(Buffer.from([0x01]).toString("base64")).length, 0);
});

test.after(() => {
  fs.rmSync(OUT_DIR, { recursive: true, force: true });
});

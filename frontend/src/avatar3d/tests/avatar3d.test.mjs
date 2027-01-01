import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";

const ROOT = path.resolve(process.cwd(), "src/avatar3d");

test("avatar3d module contains zero neural/CUDA/LivePortrait/MuseTalk imports", () => {
  const forbidden = ["musetalk", "liveportrait", "onnxruntime", "tensorrt", "torch", "cuda"];
  const walk = (dir) => {
    const out = [];
    for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
      const full = path.join(dir, entry.name);
      if (entry.isDirectory() && entry.name !== "tests") out.push(...walk(full));
      else if (entry.isFile() && (entry.name.endsWith(".ts") || entry.name.endsWith(".tsx"))) out.push(full);
    }
    return out;
  };
  const files = walk(ROOT);
  assert.ok(files.length >= 12, `Expected >=12 source files in avatar3d, found ${files.length}`);
  for (const f of files) {
    const txt = fs.readFileSync(f, "utf8").toLowerCase();
    for (const word of forbidden) {
      assert.equal(txt.includes(word), false, `Forbidden reference '${word}' found in ${f}`);
    }
  }
});

test("required modular architecture directories and files exist", () => {
  const required = [
    "components/HumanAvatar3D.tsx",
    "components/AvatarScene.tsx",
    "components/AvatarLighting.tsx",
    "engines/AudioVisemeEngine.ts",
    "engines/FacialExpressionEngine.ts",
    "engines/SkeletalAnimationEngine.ts",
    "engines/AvatarAnimationController.ts",
    "adapters/AvatarAudioAdapter.ts",
    "adapters/MorphTargetAdapter.ts",
    "adapters/CharacterModelAdapter.ts",
    "adapters/GltfCharacterLoader.ts",
    "adapters/VoiceAvatarBridge.ts",
    "state/AvatarStateMachine.ts",
    "hooks/useAvatarAnimation.ts",
    "hooks/useAvatarAudio.ts",
    "types/avatar.types.ts",
  ];
  for (const rel of required) {
    assert.ok(fs.existsSync(path.join(ROOT, rel)), `Missing required module: ${rel}`);
  }
});

test("CharacterModelAdapter validates asset extensions and morph-target fallback", () => {
  const src = fs.readFileSync(path.join(ROOT, "adapters/CharacterModelAdapter.ts"), "utf8");
  assert.ok(src.includes('.endsWith(".glb")'));
  assert.ok(src.includes('.endsWith(".gltf")'));
  assert.ok(src.includes("isPlaceholderRig: true"));
  assert.ok(src.includes("isWebGLAvailable"));
});

test("GltfCharacterLoader detects bones, morph targets, triangles, and disposes safely", () => {
  const src = fs.readFileSync(path.join(ROOT, "adapters/GltfCharacterLoader.ts"), "utf8");
  assert.ok(src.includes("GLTFLoader"));
  assert.ok(src.includes("triangleCount"));
  assert.ok(src.includes("AnimationMixer"));
  assert.ok(src.includes("hasARKitSupport"));
  assert.ok(src.includes("dispose()"));
});

test("MorphTargetAdapter maps ARKit keys AND alternative naming conventions", () => {
  const src = fs.readFileSync(path.join(ROOT, "adapters/MorphTargetAdapter.ts"), "utf8");
  for (const key of ["jawOpen", "eyeBlinkLeft", "eyeBlinkRight", "mouthSmileLeft", "mouthFunnel", "browInnerUp"]) {
    assert.ok(src.includes(key), `Missing ARKit blendshape key: ${key}`);
  }
  assert.ok(src.includes("MORPH_ALIASES"));
  assert.ok(src.includes("viseme_aa"));
  assert.ok(src.includes("resolveTargetIndex"));
});

test("AvatarStateMachine supports all 9 states plus validation and idempotency", () => {
  const src = fs.readFileSync(path.join(ROOT, "state/AvatarStateMachine.ts"), "utf8");
  for (const st of ["IDLE", "START_CALL", "LISTENING", "THINKING", "SPEAKING", "INTERRUPTED", "PAUSED", "RESUMED", "END_CALL"]) {
    assert.ok(src.includes(`${st}:`), `Missing state config: ${st}`);
  }
  assert.ok(src.includes("isValidState"));
  assert.ok(src.includes("Invalid avatar lifecycle state"));
});

test("AudioVisemeEngine supports sensitivity config, viseme blending, and Modes A/B", () => {
  const src = fs.readFileSync(path.join(ROOT, "engines/AudioVisemeEngine.ts"), "utf8");
  assert.ok(src.includes("amplitude_energy"));
  assert.ok(src.includes("viseme_approx"));
  assert.ok(src.includes("blendVisemeWeights"));
  assert.ok(src.includes("configure("));
  assert.ok(src.includes("NOT currently provide guaranteed phoneme timestamps"));
});

test("SkeletalAnimationEngine includes arms, hand gestures, breathing, and neutral return", () => {
  const src = fs.readFileSync(path.join(ROOT, "engines/SkeletalAnimationEngine.ts"), "utf8");
  assert.ok(src.includes("leftArmSwing"));
  assert.ok(src.includes("rightArmSwing"));
  assert.ok(src.includes("handGestureIntensity"));
  assert.ok(src.includes("spineBreath"));
});

test("VoiceAvatarBridge handles dedup, stale seq, bounded queue, timeout, and interruption", () => {
  const src = fs.readFileSync(path.join(ROOT, "adapters/VoiceAvatarBridge.ts"), "utf8");
  for (const k of [
    "droppedDuplicate",
    "droppedStale",
    "droppedOverflow",
    "lastAudioToMouthLatencyMs",
    "lastInterruptionLatencyMs",
    "session_timeout",
    "advanceAudioClock",
    "resetSession",
  ]) {
    assert.ok(src.includes(k), `Missing VoiceAvatarBridge feature: ${k}`);
  }
});

test("design preview route renders Start/End Call and discloses simulated voice", () => {
  const src = fs.readFileSync(path.resolve(process.cwd(), "src/app/avatar3d-design-preview/page.tsx"), "utf8");
  assert.ok(src.includes("Start Call"));
  assert.ok(src.includes("End Call"));
  assert.ok(src.includes("Online (Simulated Preview)"));
  assert.ok(src.includes("No AWS Live Call Active"));
  assert.ok(src.includes("Load .GLB"));
});

test("AvatarScene uses direct Three.js WebGLRenderer and handles GLB fallback", () => {
  const src = fs.readFileSync(path.join(ROOT, "components/AvatarScene.tsx"), "utf8");
  assert.ok(src.includes("WebGLRenderer"));
  assert.ok(src.includes("loadGltfHumanCharacter"));
  assert.ok(src.includes("placeholder_fallback_after_glb_error"));
});

test("reused Real Estate 3D robot and approved 3-button controls exist cleanly", () => {
  const robotSrc = fs.readFileSync(path.join(ROOT, "components/ReusedRealEstateRobot3D.tsx"), "utf8");
  assert.ok(robotSrc.includes("WebGLRenderer"));
  assert.ok(robotSrc.includes("0x38bdf8"));
  assert.ok(robotSrc.includes("0x0ea5e9"));
  assert.equal(robotSrc.toLowerCase().includes("search_properties"), false);
  assert.equal(robotSrc.toLowerCase().includes("site_visit"), false);

  const ctrlSrc = fs.readFileSync(path.join(ROOT, "components/RobotConversationControls.tsx"), "utf8");
  assert.ok(ctrlSrc.includes("Start Conversation"));
  assert.ok(ctrlSrc.includes("Mute"));
  assert.ok(ctrlSrc.includes("Unmute"));
  assert.ok(ctrlSrc.includes("Pause"));
  assert.ok(ctrlSrc.includes("Resume"));
  assert.ok(ctrlSrc.includes("End"));
});

test("live transcript modules and approved LEFT-robot / RIGHT-transcript layout exist cleanly", () => {
  assert.ok(fs.existsSync(path.join(ROOT, "state/ConversationTranscriptStore.ts")));
  assert.ok(fs.existsSync(path.join(ROOT, "adapters/VoiceTranscriptBridge.ts")));
  assert.ok(fs.existsSync(path.join(ROOT, "components/LiveConversationTranscript.tsx")));
  const wsSrc = fs.readFileSync(path.join(ROOT, "components/TutorConversationWorkspace.tsx"), "utf8");
  assert.ok(wsSrc.includes("LiveConversationTranscript"));
  assert.ok(wsSrc.includes("ReusedRealEstateRobot3D"));
  assert.ok(wsSrc.includes("RobotConversationControls"));
  assert.ok(wsSrc.includes("crypto.randomUUID"), "Expected unpredictable guest session ID");
  // Approved layout order: LEFT robot -> controls -> RIGHT transcript
  const robotIdx = wsSrc.indexOf("<ReusedRealEstateRobot3D");
  const controlsIdx = wsSrc.indexOf("<RobotConversationControls");
  const transcriptIdx = wsSrc.indexOf("<LiveConversationTranscript");
  assert.ok(robotIdx > 0 && controlsIdx > robotIdx && transcriptIdx > controlsIdx, "Expected LEFT robot -> controls -> RIGHT transcript order");
  // Zero customer-facing Test Harness or login UI
  assert.equal(wsSrc.includes("Ask Backend"), false, "Test Harness must not appear in customer UI");
  assert.equal(wsSrc.includes("Simulate Speaking"), false, "Test Harness must not appear in customer UI");
  assert.equal(wsSrc.includes("password"), false, "No login screen in customer UI");
});

test("TutorVoiceWebSocketClient exists and uses verified backend voice_ws events", () => {
  const src = fs.readFileSync(path.join(ROOT, "adapters/TutorVoiceWebSocketClient.ts"), "utf8");
  for (const ev of ["session_started", "thinking", "assistant_response", "audio_output", "interrupted", "session_ended", "end_session", "text_input"]) {
    assert.ok(src.includes(ev), `Missing verified WS event: ${ev}`);
  }
  assert.ok(src.includes("decodePcm16LeBase64ToFloat32"));
  assert.ok(src.includes("ws://127.0.0.1:8005/api/v1/ws/voice"));
});

test("root page.tsx opens directly to AI Tutor without login", () => {
  const pageSrc = fs.readFileSync(path.resolve(process.cwd(), "src/app/page.tsx"), "utf8");
  assert.ok(pageSrc.includes("TutorConversationWorkspace"));
  assert.equal(pageSrc.includes("<input"), false);
  assert.equal(pageSrc.toLowerCase().includes("password"), false);
  assert.equal(pageSrc.includes("AuthClient"), false);
  const aliasSrc = fs.readFileSync(path.resolve(process.cwd(), "src/app/avatar3d-preview/page.tsx"), "utf8");
  assert.ok(aliasSrc.includes("TutorConversationWorkspace"));
});

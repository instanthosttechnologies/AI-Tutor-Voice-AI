/**
 * Core types for the Browser-Based 3D Human Avatar module (frontend/src/avatar3d).
 * Zero server-side GPU dependencies.
 */

export type AvatarLifecycleState =
  | "IDLE"
  | "START_CALL"
  | "LISTENING"
  | "THINKING"
  | "SPEAKING"
  | "INTERRUPTED"
  | "PAUSED"
  | "RESUMED"
  | "END_CALL";

export type LipSyncMode = "amplitude_energy" | "viseme_approx";

export type VisemeKey =
  | "sil"
  | "aa"
  | "ee"
  | "oh"
  | "oo"
  | "mbp"
  | "fv"
  | "l";

export interface LipSyncFrame {
  mouthOpen: number; // 0..1
  mouthWidth: number; // 0..1
  audioLevel: number; // 0..1
  isSpeaking: boolean;
  mode: LipSyncMode;
  viseme: VisemeKey;
}

export interface FacialExpressionState {
  blinkLeft: number; // 0..1
  blinkRight: number; // 0..1
  eyeGazeX: number; // -1..1
  eyeGazeY: number; // -1..1
  browRaise: number; // -1..1
  smile: number; // 0..1
  jawOpen: number; // 0..1
  mouthFunnel: number; // 0..1
  mouthSmile: number; // 0..1
  expressionName: "neutral" | "listening" | "thinking" | "speaking" | "smile";
}

export interface SkeletalPoseState {
  headPitch: number;
  headYaw: number;
  headRoll: number;
  neckPitch: number;
  spineBreath: number;
  shoulderLift: number;
}

export interface CharacterModelReport {
  loaded: boolean;
  source: string;
  isPlaceholderRig: boolean;
  licenseNote: string;
  meshCount: number;
  boneNames: string[];
  morphTargetNames: string[];
  hasARKitBlendshapes: boolean;
  error?: string;
}

export interface AvatarDiagnostics {
  state: AvatarLifecycleState;
  mode: LipSyncMode;
  fps: number;
  frameTimeMs: number;
  audioLevel: number;
  mouthOpen: number;
  activeViseme: VisemeKey;
  modelStatus: string;
  rendererInfo: string;
  webglSupported: boolean;
  fallbackActive: boolean;
}

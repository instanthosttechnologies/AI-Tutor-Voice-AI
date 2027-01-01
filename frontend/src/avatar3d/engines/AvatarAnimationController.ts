/**
 * Unified Avatar Animation Controller coordinating State, Lip-Sync, Facial Expressions, and Skeleton.
 * Completely independent of any server-side GPU or neural inference engine.
 */
import { AudioVisemeEngine } from "../engines/AudioVisemeEngine";
import { FacialExpressionEngine } from "../engines/FacialExpressionEngine";
import { SkeletalAnimationEngine } from "../engines/SkeletalAnimationEngine";
import { AvatarStateMachine } from "../state/AvatarStateMachine";
import type {
  AvatarLifecycleState,
  FacialExpressionState,
  LipSyncFrame,
  LipSyncMode,
  SkeletalPoseState,
} from "../types/avatar.types";

export interface ControllerStepOutput {
  state: AvatarLifecycleState;
  lipSync: LipSyncFrame;
  expression: FacialExpressionState;
  pose: SkeletalPoseState;
}

export class AvatarAnimationController {
  public readonly stateMachine = new AvatarStateMachine();
  public readonly visemeEngine = new AudioVisemeEngine();
  public readonly facialEngine = new FacialExpressionEngine();
  public readonly skeletalEngine = new SkeletalAnimationEngine();

  public setLipSyncMode(mode: LipSyncMode): void {
    this.visemeEngine.setMode(mode);
  }

  public transition(next: AvatarLifecycleState): AvatarLifecycleState {
    const out = this.stateMachine.transition(next);
    if (!this.stateMachine.isMouthActiveAllowed()) {
      this.visemeEngine.reset();
    }
    if (next === "END_CALL") {
      this.resetAll();
    }
    return out;
  }

  public step(
    elapsedS: number,
    dtS: number,
    intensity: number = 1.0,
    manualLipSync?: LipSyncFrame,
    exprOverrides?: Partial<FacialExpressionState>
  ): ControllerStepOutput {
    const st = this.stateMachine.state;
    const speakingAllowed = this.stateMachine.isMouthActiveAllowed();
    const lipSync = manualLipSync
      ? speakingAllowed
        ? manualLipSync
        : { ...manualLipSync, mouthOpen: 0, audioLevel: 0, isSpeaking: false, viseme: "sil" as const }
      : this.visemeEngine.update(speakingAllowed);

    const expression = this.facialEngine.sample(elapsedS, dtS, st, lipSync, intensity, exprOverrides);
    const pose = this.skeletalEngine.sample(elapsedS, dtS, st, lipSync.audioLevel);

    return { state: st, lipSync, expression, pose };
  }

  public resetAll(): void {
    this.visemeEngine.reset();
    this.facialEngine.reset();
    this.skeletalEngine.reset();
  }
}

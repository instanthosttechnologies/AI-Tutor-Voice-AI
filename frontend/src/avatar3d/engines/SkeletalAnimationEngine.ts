/**
 * Skeletal Animation Engine (Step 03 Functional Completion).
 * Procedural breathing, head rotation/nodding, neck, shoulder lift, subtle arm/hand speaking gestures,
 * listening/thinking postures, and smooth return to neutral posture. Zero neural dependencies.
 */
import type { AvatarLifecycleState, SkeletalPoseState } from "../types/avatar.types";
import { AVATAR_BEHAVIOR_CONFIGS } from "../state/AvatarStateMachine";

export interface ExtendedSkeletalPose extends SkeletalPoseState {
  leftArmSwing: number;
  rightArmSwing: number;
  handGestureIntensity: number;
}

export class SkeletalAnimationEngine {
  private current: ExtendedSkeletalPose = {
    headPitch: 0,
    headYaw: 0,
    headRoll: 0,
    neckPitch: 0,
    spineBreath: 0,
    shoulderLift: 0,
    leftArmSwing: 0,
    rightArmSwing: 0,
    handGestureIntensity: 0,
  };

  public sample(
    elapsedS: number,
    dtS: number,
    state: AvatarLifecycleState,
    audioLevel: number = 0
  ): ExtendedSkeletalPose {
    if (state === "PAUSED") {
      return { ...this.current };
    }

    const cfg = AVATAR_BEHAVIOR_CONFIGS[state];
    const rate = Math.min(1.0, dtS * 5.0);

    // Subtle human breathing cycle (~0.25 Hz)
    const breath = Math.sin(elapsedS * 1.55) * cfg.breathAmplitude;

    let nod = 0;
    let driftYaw = Math.sin(elapsedS * 0.4) * 0.03;
    let driftRoll = Math.sin(elapsedS * 0.28) * 0.015;
    let leftArm = 0;
    let rightArm = 0;
    let handIntensity = 0;

    if (state === "LISTENING" || state === "INTERRUPTED") {
      nod = Math.max(0, Math.sin(elapsedS * 1.1) - 0.65) * 0.16;
    } else if (state === "SPEAKING") {
      const energy = Math.min(1, Math.max(0, audioLevel));
      nod = Math.sin(elapsedS * 3.1) * (0.025 + energy * 0.05);
      driftYaw = Math.sin(elapsedS * 1.2) * 0.04;
      leftArm = Math.sin(elapsedS * 1.8) * (0.04 + energy * 0.08);
      rightArm = Math.cos(elapsedS * 1.6) * (0.04 + energy * 0.09);
      handIntensity = 0.25 + energy * 0.55;
    } else if (state === "THINKING") {
      rightArm = 0.06;
    }

    const lerp = (a: number, b: number) => a + (b - a) * rate;
    this.current = {
      headPitch: lerp(this.current.headPitch, cfg.headPitch + nod),
      headYaw: lerp(this.current.headYaw, cfg.headYaw + driftYaw),
      headRoll: lerp(this.current.headRoll, cfg.headRoll + driftRoll),
      neckPitch: lerp(this.current.neckPitch, (cfg.headPitch + nod) * 0.35),
      spineBreath: breath,
      shoulderLift: breath * 0.65,
      leftArmSwing: lerp(this.current.leftArmSwing, leftArm),
      rightArmSwing: lerp(this.current.rightArmSwing, rightArm),
      handGestureIntensity: lerp(this.current.handGestureIntensity, handIntensity),
    };

    return { ...this.current };
  }

  public reset(): void {
    this.current = {
      headPitch: 0,
      headYaw: 0,
      headRoll: 0,
      neckPitch: 0,
      spineBreath: 0,
      shoulderLift: 0,
      leftArmSwing: 0,
      rightArmSwing: 0,
      handGestureIntensity: 0,
    };
  }
}

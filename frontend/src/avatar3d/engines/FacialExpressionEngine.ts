/**
 * Facial Expression Engine for Browser-Based 3D Human Avatar.
 * Smooth interpolation for blinking, gaze, eyebrows, smile, and jaw/mouth controls.
 */
import type { AvatarLifecycleState, FacialExpressionState, LipSyncFrame } from "../types/avatar.types";

export class FacialExpressionEngine {
  private current: FacialExpressionState = {
    blinkLeft: 0,
    blinkRight: 0,
    eyeGazeX: 0,
    eyeGazeY: 0,
    browRaise: 0,
    smile: 0.12,
    jawOpen: 0,
    mouthFunnel: 0,
    mouthSmile: 0.12,
    expressionName: "neutral",
  };

  public sample(
    elapsedS: number,
    dtS: number,
    state: AvatarLifecycleState,
    lipSync: LipSyncFrame,
    intensity: number = 1.0,
    overrides?: Partial<FacialExpressionState>
  ): FacialExpressionState {
    const k = Math.max(0, Math.min(1.5, intensity));
    const lerpRate = Math.min(1.0, dtS * 10.0);

    // Natural blink every ~4.1 seconds (150ms blink duration)
    const cycle = elapsedS % 4.1;
    const autoBlink = cycle >= 3.92 && cycle <= 4.07 ? Math.sin(((cycle - 3.92) / 0.15) * Math.PI) : 0;

    let targetBrow = 0;
    let targetSmile = 0.12;
    let targetGazeX = Math.sin(elapsedS * 0.45) * 0.08;
    let targetGazeY = Math.cos(elapsedS * 0.35) * 0.04;
    let expr: FacialExpressionState["expressionName"] = "neutral";

    if (state === "LISTENING" || state === "INTERRUPTED") {
      targetBrow = 0.18 * k;
      targetSmile = 0.22 * k;
      targetGazeX = 0;
      targetGazeY = 0;
      expr = "listening";
    } else if (state === "THINKING") {
      targetBrow = -0.08 * k;
      targetSmile = 0.05 * k;
      targetGazeX = 0.22 * k;
      targetGazeY = 0.18 * k;
      expr = "thinking";
    } else if (state === "SPEAKING") {
      targetBrow = (0.08 + lipSync.audioLevel * 0.22) * k;
      targetSmile = 0.18 * k;
      expr = "speaking";
    } else if (state === "START_CALL") {
      targetBrow = 0.2 * k;
      targetSmile = 0.45 * k;
      expr = "smile";
    }

    const jawTarget = state === "SPEAKING" ? lipSync.mouthOpen * k : 0;
    const funnelTarget =
      state === "SPEAKING" && (lipSync.viseme === "oo" || lipSync.viseme === "oh")
        ? Math.min(1, lipSync.mouthOpen * 1.1)
        : 0;

    const lerp = (a: number, b: number) => a + (b - a) * lerpRate;
    this.current = {
      blinkLeft: overrides?.blinkLeft ?? (state === "PAUSED" ? this.current.blinkLeft : autoBlink),
      blinkRight: overrides?.blinkRight ?? (state === "PAUSED" ? this.current.blinkRight : autoBlink),
      eyeGazeX: overrides?.eyeGazeX ?? lerp(this.current.eyeGazeX, targetGazeX),
      eyeGazeY: overrides?.eyeGazeY ?? lerp(this.current.eyeGazeY, targetGazeY),
      browRaise: overrides?.browRaise ?? lerp(this.current.browRaise, targetBrow),
      smile: overrides?.smile ?? lerp(this.current.smile, targetSmile),
      jawOpen: overrides?.jawOpen ?? lerp(this.current.jawOpen, jawTarget),
      mouthFunnel: overrides?.mouthFunnel ?? lerp(this.current.mouthFunnel, funnelTarget),
      mouthSmile: overrides?.mouthSmile ?? lerp(this.current.mouthSmile, targetSmile),
      expressionName: overrides?.expressionName ?? expr,
    };

    return { ...this.current };
  }

  public reset(): void {
    this.current = {
      blinkLeft: 0,
      blinkRight: 0,
      eyeGazeX: 0,
      eyeGazeY: 0,
      browRaise: 0,
      smile: 0.12,
      jawOpen: 0,
      mouthFunnel: 0,
      mouthSmile: 0.12,
      expressionName: "neutral",
    };
  }
}

/**
 * Avatar State Machine for Browser-Based 3D Human Avatar (Step 03 Functional Completion).
 * Includes valid-state validation, duplicate Start/End Call idempotency, timeout & error recovery.
 */
import type { AvatarLifecycleState } from "../types/avatar.types";

export interface AvatarBehaviorConfig {
  label: string;
  expression: "neutral" | "listening" | "thinking" | "speaking" | "smile";
  headPitch: number;
  headYaw: number;
  headRoll: number;
  breathAmplitude: number;
  mouthActiveAllowed: boolean;
  statusColor: string;
}

export const AVATAR_BEHAVIOR_CONFIGS: Record<AvatarLifecycleState, AvatarBehaviorConfig> = {
  IDLE: {
    label: "Ready",
    expression: "neutral",
    headPitch: 0,
    headYaw: 0,
    headRoll: 0,
    breathAmplitude: 0.012,
    mouthActiveAllowed: false,
    statusColor: "#38bdf8",
  },
  START_CALL: {
    label: "Starting...",
    expression: "smile",
    headPitch: -0.04,
    headYaw: 0.02,
    headRoll: 0,
    breathAmplitude: 0.016,
    mouthActiveAllowed: false,
    statusColor: "#38bdf8",
  },
  LISTENING: {
    label: "Listening...",
    expression: "listening",
    headPitch: 0.06,
    headYaw: 0,
    headRoll: 0.02,
    breathAmplitude: 0.014,
    mouthActiveAllowed: false,
    statusColor: "#10b981",
  },
  THINKING: {
    label: "Thinking...",
    expression: "thinking",
    headPitch: -0.09,
    headYaw: 0.08,
    headRoll: 0.04,
    breathAmplitude: 0.01,
    mouthActiveAllowed: false,
    statusColor: "#f59e0b",
  },
  SPEAKING: {
    label: "Speaking...",
    expression: "speaking",
    headPitch: 0.01,
    headYaw: 0,
    headRoll: 0,
    breathAmplitude: 0.018,
    mouthActiveAllowed: true,
    statusColor: "#0ea5e9",
  },
  INTERRUPTED: {
    label: "Interrupted",
    expression: "listening",
    headPitch: 0.04,
    headYaw: -0.03,
    headRoll: 0,
    breathAmplitude: 0.014,
    mouthActiveAllowed: false,
    statusColor: "#fb923c",
  },
  PAUSED: {
    label: "Paused",
    expression: "neutral",
    headPitch: 0,
    headYaw: 0,
    headRoll: 0,
    breathAmplitude: 0,
    mouthActiveAllowed: false,
    statusColor: "#94a3b8",
  },
  RESUMED: {
    label: "Resumed",
    expression: "neutral",
    headPitch: 0,
    headYaw: 0,
    headRoll: 0,
    breathAmplitude: 0.014,
    mouthActiveAllowed: false,
    statusColor: "#38bdf8",
  },
  END_CALL: {
    label: "Session Ended",
    expression: "neutral",
    headPitch: 0,
    headYaw: 0,
    headRoll: 0,
    breathAmplitude: 0.012,
    mouthActiveAllowed: false,
    statusColor: "#94a3b8",
  },
};

const VALID_STATES = new Set<string>(Object.keys(AVATAR_BEHAVIOR_CONFIGS));

export class AvatarStateMachine {
  private _state: AvatarLifecycleState = "IDLE";
  private _prePauseState: AvatarLifecycleState = "IDLE";
  public readonly history: AvatarLifecycleState[] = ["IDLE"];

  public get state(): AvatarLifecycleState {
    return this._state;
  }

  public get behavior(): AvatarBehaviorConfig {
    return AVATAR_BEHAVIOR_CONFIGS[this._state];
  }

  public static isValidState(value: string): value is AvatarLifecycleState {
    return VALID_STATES.has(value);
  }

  public transition(next: AvatarLifecycleState): AvatarLifecycleState {
    if (!AvatarStateMachine.isValidState(next)) {
      throw new Error(`Invalid avatar lifecycle state: ${String(next)}`);
    }

    // Idempotent guards for repeated Start Call / End Call
    if (next === "START_CALL" && this._state === "LISTENING") {
      return this._state;
    }
    if (next === "END_CALL" && this._state === "IDLE") {
      return this._state;
    }

    if (next === "PAUSED") {
      if (this._state !== "PAUSED") {
        this._prePauseState = this._state;
      }
      this._state = "PAUSED";
    } else if (next === "RESUMED") {
      this._state = this._state === "PAUSED" ? this._prePauseState : this._state;
    } else if (next === "INTERRUPTED") {
      this._state = "LISTENING";
    } else if (next === "END_CALL") {
      this._state = "IDLE";
    } else if (next === "START_CALL") {
      this._state = "LISTENING";
    } else {
      this._state = next;
    }

    this.history.push(this._state);
    if (this.history.length > 64) {
      this.history.shift();
    }
    return this._state;
  }

  public isMouthActiveAllowed(): boolean {
    return AVATAR_BEHAVIOR_CONFIGS[this._state].mouthActiveAllowed;
  }

  public reset(): void {
    this._state = "IDLE";
    this._prePauseState = "IDLE";
    this.history.length = 0;
    this.history.push("IDLE");
  }
}

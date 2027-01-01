/**
 * Character-Independent Morph Target Adapter (Step 03 Functional Completion).
 * Supports ARKit standard names + Oculus/ReadyPlayerMe/Blender/VRM aliases.
 * Gracefully handles missing morph targets without throwing runtime errors.
 */
import type { FacialExpressionState, VisemeKey } from "../types/avatar.types";

export const ARKIT_STANDARD_KEYS = [
  "jawOpen",
  "eyeBlinkLeft",
  "eyeBlinkRight",
  "mouthSmileLeft",
  "mouthSmileRight",
  "mouthFunnel",
  "browInnerUp",
  "browDownLeft",
  "browDownRight",
] as const;

/** Alternative blendshape naming conventions across character rigs. */
export const MORPH_ALIASES: Record<(typeof ARKIT_STANDARD_KEYS)[number], string[]> = {
  jawOpen: ["jawOpen", "mouthOpen", "viseme_aa", "A", "Jaw_Open"],
  eyeBlinkLeft: ["eyeBlinkLeft", "blinkLeft", "Blink_L", "eyesClosed"],
  eyeBlinkRight: ["eyeBlinkRight", "blinkRight", "Blink_R", "eyesClosed"],
  mouthSmileLeft: ["mouthSmileLeft", "mouthSmile", "Smile_L", "happy"],
  mouthSmileRight: ["mouthSmileRight", "mouthSmile", "Smile_R", "happy"],
  mouthFunnel: ["mouthFunnel", "viseme_O", "viseme_U", "O"],
  browInnerUp: ["browInnerUp", "browOuterUpLeft", "Brow_Up"],
  browDownLeft: ["browDownLeft", "Brow_Down_L"],
  browDownRight: ["browDownRight", "Brow_Down_R"],
};

export const VISEME_TO_BLEND_WEIGHTS: Record<VisemeKey, { jawOpen: number; funnel: number; smile: number }> = {
  sil: { jawOpen: 0.0, funnel: 0.0, smile: 0.08 },
  aa: { jawOpen: 0.78, funnel: 0.05, smile: 0.12 },
  ee: { jawOpen: 0.36, funnel: 0.0, smile: 0.65 },
  oh: { jawOpen: 0.62, funnel: 0.85, smile: 0.0 },
  oo: { jawOpen: 0.32, funnel: 0.95, smile: 0.0 },
  mbp: { jawOpen: 0.02, funnel: 0.05, smile: 0.05 },
  fv: { jawOpen: 0.18, funnel: 0.1, smile: 0.28 },
  l: { jawOpen: 0.28, funnel: 0.0, smile: 0.18 },
};

export interface MorphTargetMeshLike {
  morphTargetDictionary?: Record<string, number>;
  morphTargetInfluences?: number[];
}

export class MorphTargetAdapter {
  public detectAvailableTargets(mesh: MorphTargetMeshLike): string[] {
    return mesh.morphTargetDictionary ? Object.keys(mesh.morphTargetDictionary) : [];
  }

  public hasARKitSupport(availableNames: string[]): boolean {
    const set = new Set(availableNames);
    const has = (key: (typeof ARKIT_STANDARD_KEYS)[number]) =>
      MORPH_ALIASES[key].some((alias) => set.has(alias));
    return has("jawOpen") && has("eyeBlinkLeft") && has("eyeBlinkRight");
  }

  public resolveTargetIndex(
    dict: Record<string, number>,
    canonicalKey: (typeof ARKIT_STANDARD_KEYS)[number]
  ): number | undefined {
    for (const alias of MORPH_ALIASES[canonicalKey]) {
      const idx = dict[alias];
      if (idx !== undefined) return idx;
    }
    return undefined;
  }

  public apply(
    mesh: MorphTargetMeshLike,
    expr: FacialExpressionState,
    activeViseme: VisemeKey = "sil"
  ): number {
    const dict = mesh.morphTargetDictionary;
    const inf = mesh.morphTargetInfluences;
    if (!dict || !inf) return 0;

    const vWeights = VISEME_TO_BLEND_WEIGHTS[activeViseme] ?? VISEME_TO_BLEND_WEIGHTS.sil;
    const targets: Record<(typeof ARKIT_STANDARD_KEYS)[number], number> = {
      jawOpen: Math.max(expr.jawOpen, vWeights.jawOpen * (expr.jawOpen > 0.03 ? 1 : 0)),
      eyeBlinkLeft: expr.blinkLeft,
      eyeBlinkRight: expr.blinkRight,
      mouthSmileLeft: Math.max(expr.mouthSmile, vWeights.smile * 0.5),
      mouthSmileRight: Math.max(expr.mouthSmile, vWeights.smile * 0.5),
      mouthFunnel: Math.max(expr.mouthFunnel, vWeights.funnel * (expr.jawOpen > 0.05 ? 1 : 0)),
      browInnerUp: Math.max(0, expr.browRaise),
      browDownLeft: Math.max(0, -expr.browRaise),
      browDownRight: Math.max(0, -expr.browRaise),
    };

    let applied = 0;
    for (const key of ARKIT_STANDARD_KEYS) {
      const idx = this.resolveTargetIndex(dict, key);
      if (idx !== undefined && idx >= 0 && idx < inf.length) {
        inf[idx] = Math.max(0, Math.min(1, targets[key]));
        applied++;
      }
    }
    return applied;
  }
}

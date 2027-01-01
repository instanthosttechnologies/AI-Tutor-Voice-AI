/**
 * Character Model Adapter & WebGL Capability Detector.
 * Validates GLB/GLTF metadata (bones, morph targets, license) and checks browser WebGL support.
 */
import type { CharacterModelReport } from "../types/avatar.types";
import { MorphTargetAdapter } from "./MorphTargetAdapter";

export function isWebGLAvailable(): boolean {
  if (typeof window === "undefined" || typeof document === "undefined") {
    return false;
  }
  try {
    const canvas = document.createElement("canvas");
    return !!(
      window.WebGLRenderingContext &&
      (canvas.getContext("webgl2") || canvas.getContext("webgl"))
    );
  } catch {
    return false;
  }
}

export function validateCharacterAssetPath(path: string | null | undefined): {
  valid: boolean;
  reason?: string;
} {
  if (!path || !path.trim()) {
    return { valid: false, reason: "No GLB/GLTF asset path configured; using temporary procedural human rig." };
  }
  const lower = path.toLowerCase();
  if (!lower.endsWith(".glb") && !lower.endsWith(".gltf")) {
    return { valid: false, reason: "Unsupported character format. Expected .glb or .gltf." };
  }
  return { valid: true };
}

export class CharacterModelAdapter {
  private readonly morphAdapter = new MorphTargetAdapter();

  public createPlaceholderReport(): CharacterModelReport {
    return {
      loaded: true,
      source: "procedural_human_bust_placeholder",
      isPlaceholderRig: true,
      licenseNote: "Project-owned procedural geometry (no third-party model downloaded or purchased).",
      meshCount: 16,
      boneNames: ["Spine", "Shoulders", "Neck", "Head", "Jaw", "EyeLeft", "EyeRight", "BrowLeft", "BrowRight"],
      morphTargetNames: [
        "jawOpen",
        "eyeBlinkLeft",
        "eyeBlinkRight",
        "mouthSmileLeft",
        "mouthSmileRight",
        "mouthFunnel",
        "browInnerUp",
      ],
      hasARKitBlendshapes: true,
    };
  }

  public inspectSceneObjects(
    source: string,
    objects: Array<{ isBone?: boolean; isMesh?: boolean; name?: string; morphTargetDictionary?: Record<string, number> }>
  ): CharacterModelReport {
    const boneNames: string[] = [];
    const morphSet = new Set<string>();
    let meshCount = 0;

    for (const obj of objects) {
      if (obj.isBone && obj.name) boneNames.push(obj.name);
      if (obj.isMesh) {
        meshCount++;
        for (const t of this.morphAdapter.detectAvailableTargets(obj)) {
          morphSet.add(t);
        }
      }
    }

    const morphNames = Array.from(morphSet);
    return {
      loaded: meshCount > 0,
      source,
      isPlaceholderRig: false,
      licenseNote: "External authorized GLB/GLTF character asset (verify commercial license before release).",
      meshCount,
      boneNames,
      morphTargetNames: morphNames,
      hasARKitBlendshapes: this.morphAdapter.hasARKitSupport(morphNames),
    };
  }
}

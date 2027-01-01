/**
 * Direct Three.js GLB/GLTF Human Character Loader & Rig Binder.
 * Zero React Three Fiber dependency; zero server-side GPU dependency.
 *
 * Automatically:
 * - Loads any authorized .glb/.gltf human character asset
 * - Detects skeletal bones (Spine, Neck, Head, Jaw, Shoulders, Arms, Eyes)
 * - Detects ARKit / Oculus viseme facial morph targets
 * - Calculates triangle/mesh counts for browser performance auditing
 * - Binds AnimationMixer clips (if embedded) and clean disposal
 */
import * as THREE from "three";
import { GLTFLoader } from "three/examples/jsm/loaders/GLTFLoader.js";
import type { CharacterModelReport, FacialExpressionState, SkeletalPoseState, VisemeKey } from "../types/avatar.types";
import { MorphTargetAdapter, type MorphTargetMeshLike } from "./MorphTargetAdapter";

export interface LoadedGltfCharacter {
  root: THREE.Group;
  report: CharacterModelReport;
  triangleCount: number;
  mixer: THREE.AnimationMixer | null;
  clipNames: string[];
  morphMeshes: Array<THREE.Mesh & MorphTargetMeshLike>;
  bones: {
    spine?: THREE.Object3D;
    neck?: THREE.Object3D;
    head?: THREE.Object3D;
    jaw?: THREE.Object3D;
    leftShoulder?: THREE.Object3D;
    rightShoulder?: THREE.Object3D;
    leftEye?: THREE.Object3D;
    rightEye?: THREE.Object3D;
  };
  applyFrame: (expr: FacialExpressionState, pose: SkeletalPoseState, viseme: VisemeKey, dt: number) => void;
  dispose: () => void;
}

function findBoneByKeywords(root: THREE.Object3D, keywords: string[]): THREE.Object3D | undefined {
  let found: THREE.Object3D | undefined;
  root.traverse((obj) => {
    if (found) return;
    const name = obj.name.toLowerCase();
    if (keywords.some((kw) => name.includes(kw))) {
      if ((obj as THREE.Bone).isBone || obj.type === "Bone" || obj.type === "Object3D") {
        found = obj;
      }
    }
  });
  return found;
}

export async function loadGltfHumanCharacter(
  url: string,
  licenseNote = "Authorized external GLB/GLTF human character asset."
): Promise<LoadedGltfCharacter> {
  const loader = new GLTFLoader();
  const gltf = await loader.loadAsync(url);
  const root = gltf.scene;
  const morphAdapter = new MorphTargetAdapter();

  const boneNames: string[] = [];
  const morphSet = new Set<string>();
  const morphMeshes: Array<THREE.Mesh & MorphTargetMeshLike> = [];
  let meshCount = 0;
  let triangleCount = 0;

  root.traverse((obj) => {
    if ((obj as THREE.Bone).isBone && obj.name) {
      boneNames.push(obj.name);
    }
    if ((obj as THREE.Mesh).isMesh) {
      const mesh = obj as THREE.Mesh & MorphTargetMeshLike;
      meshCount++;
      const geo = mesh.geometry;
      if (geo) {
        triangleCount += geo.index
          ? geo.index.count / 3
          : geo.attributes.position
          ? geo.attributes.position.count / 3
          : 0;
      }
      const targets = morphAdapter.detectAvailableTargets(mesh);
      if (targets.length > 0) {
        morphMeshes.push(mesh);
        targets.forEach((t) => morphSet.add(t));
      }
    }
  });

  // Frame waist-up camera target automatically using bounding box
  const box = new THREE.Box3().setFromObject(root);
  const size = new THREE.Vector3();
  const center = new THREE.Vector3();
  box.getSize(size);
  box.getCenter(center);
  if (size.y > 0.01) {
    const scale = 1.65 / size.y;
    root.scale.setScalar(scale);
    root.position.set(-center.x * scale, -center.y * scale - 0.12, -center.z * scale);
  }

  const bones = {
    spine: findBoneByKeywords(root, ["spine2", "spine1", "spine", "chest"]),
    neck: findBoneByKeywords(root, ["neck"]),
    head: findBoneByKeywords(root, ["head"]),
    jaw: findBoneByKeywords(root, ["jaw", "chin"]),
    leftShoulder: findBoneByKeywords(root, ["leftshoulder", "shoulder_l", "l_shoulder"]),
    rightShoulder: findBoneByKeywords(root, ["rightshoulder", "shoulder_r", "r_shoulder"]),
    leftEye: findBoneByKeywords(root, ["lefteye", "eye_l", "l_eye"]),
    rightEye: findBoneByKeywords(root, ["righteye", "eye_r", "r_eye"]),
  };

  // Capture rest rotations so procedural motion adds cleanly without drift
  const rest = {
    neckX: bones.neck?.rotation.x ?? 0,
    headX: bones.head?.rotation.x ?? 0,
    headY: bones.head?.rotation.y ?? 0,
    headZ: bones.head?.rotation.z ?? 0,
    jawX: bones.jaw?.rotation.x ?? 0,
    spineX: bones.spine?.rotation.x ?? 0,
  };

  const clipNames = gltf.animations.map((a) => a.name);
  const mixer = gltf.animations.length > 0 ? new THREE.AnimationMixer(root) : null;
  if (mixer && gltf.animations[0]) {
    mixer.clipAction(gltf.animations[0]).play();
  }

  const morphNames = Array.from(morphSet);
  const report: CharacterModelReport = {
    loaded: meshCount > 0,
    source: url,
    isPlaceholderRig: false,
    licenseNote,
    meshCount,
    boneNames,
    morphTargetNames: morphNames,
    hasARKitBlendshapes: morphAdapter.hasARKitSupport(morphNames),
  };

  return {
    root,
    report,
    triangleCount: Math.round(triangleCount),
    mixer,
    clipNames,
    morphMeshes,
    bones,
    applyFrame(expr, pose, viseme, dt) {
      if (mixer) mixer.update(dt);
      if (bones.spine) bones.spine.rotation.x = rest.spineX + pose.spineBreath * 1.1;
      if (bones.neck) bones.neck.rotation.x = rest.neckX + pose.neckPitch;
      if (bones.head) {
        bones.head.rotation.x = rest.headX + pose.headPitch;
        bones.head.rotation.y = rest.headY + pose.headYaw;
        bones.head.rotation.z = rest.headZ + pose.headRoll;
      }
      if (bones.jaw) {
        bones.jaw.rotation.x = rest.jawX + expr.jawOpen * 0.28;
      }
      if (bones.leftEye) {
        bones.leftEye.rotation.y = expr.eyeGazeX * 0.22;
        bones.leftEye.rotation.x = expr.eyeGazeY * 0.16;
      }
      if (bones.rightEye) {
        bones.rightEye.rotation.y = expr.eyeGazeX * 0.22;
        bones.rightEye.rotation.x = expr.eyeGazeY * 0.16;
      }
      for (const m of morphMeshes) {
        morphAdapter.apply(m, expr, viseme);
      }
    },
    dispose() {
      if (mixer) mixer.stopAllAction();
      root.traverse((obj) => {
        if ((obj as THREE.Mesh).isMesh) {
          const mesh = obj as THREE.Mesh;
          mesh.geometry?.dispose();
          const mats = Array.isArray(mesh.material) ? mesh.material : [mesh.material];
          mats.forEach((mat) => mat?.dispose?.());
        }
      });
    },
  };
}

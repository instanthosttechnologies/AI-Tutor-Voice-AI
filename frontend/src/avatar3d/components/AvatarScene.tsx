"use client";

import React, { useEffect, useRef, useState } from "react";
import * as THREE from "three";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";
import { UserCircle2 } from "lucide-react";
import { isWebGLAvailable } from "../adapters/CharacterModelAdapter";
import { loadGltfHumanCharacter, type LoadedGltfCharacter } from "../adapters/GltfCharacterLoader";
import type { AvatarAnimationController } from "../engines/AvatarAnimationController";
import type {
  AvatarDiagnostics,
  CharacterModelReport,
  FacialExpressionState,
  LipSyncFrame,
} from "../types/avatar.types";

interface AvatarSceneProps {
  controller: AvatarAnimationController;
  modelUrl?: string | null;
  expressionIntensity?: number;
  manualExpression?: Partial<FacialExpressionState>;
  simulatedLipSync?: LipSyncFrame | null;
  heightClassName?: string;
  onDiagnostics?: (diag: Partial<AvatarDiagnostics>) => void;
  onModelReport?: (report: CharacterModelReport & { triangleCount?: number; clipNames?: string[] }) => void;
}

/**
 * Pure Three.js WebGL scene wrapper (zero React Three Fiber reconciler overhead).
 * Supports loading an authorized rigged GLB/GLTF human character via `modelUrl`.
 * Falls back cleanly to the clearly labeled temporary placeholder bust if `modelUrl`
 * is absent/fails, and to a static avatar card if WebGL is unavailable.
 */
export function AvatarScene({
  controller,
  modelUrl = null,
  expressionIntensity = 1.0,
  manualExpression,
  simulatedLipSync,
  heightClassName = "h-[380px]",
  onDiagnostics,
  onModelReport,
}: AvatarSceneProps) {
  const containerRef = useRef<HTMLDivElement>(null);
  const [webglOk, setWebglOk] = useState<boolean>(true);
  const [rendererInfo, setRendererInfo] = useState<string>("initializing");

  const propsRef = useRef({
    expressionIntensity,
    manualExpression,
    simulatedLipSync,
    onDiagnostics,
    onModelReport,
  });
  propsRef.current = {
    expressionIntensity,
    manualExpression,
    simulatedLipSync,
    onDiagnostics,
    onModelReport,
  };

  useEffect(() => {
    const ok = isWebGLAvailable();
    setWebglOk(ok);
    propsRef.current.onDiagnostics?.({ webglSupported: ok, fallbackActive: !ok });
    if (!ok || !containerRef.current) return;

    const container = containerRef.current;
    const width = container.clientWidth || 640;
    const height = container.clientHeight || 380;

    const scene = new THREE.Scene();
    const camera = new THREE.PerspectiveCamera(35, width / height, 0.1, 50);
    camera.position.set(0, 0.08, 2.25);

    const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true, powerPreference: "default" });
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 1.75));
    renderer.setSize(width, height);
    renderer.outputColorSpace = THREE.SRGBColorSpace;
    container.innerHTML = "";
    container.appendChild(renderer.domElement);

    try {
      const ctx = renderer.getContext();
      const dbg = ctx.getExtension("WEBGL_debug_renderer_info");
      const info = dbg
        ? String(ctx.getParameter(dbg.UNMASKED_RENDERER_WEBGL))
        : String(ctx.getParameter(ctx.RENDERER));
      setRendererInfo(info);
      propsRef.current.onDiagnostics?.({ rendererInfo: info, webglSupported: true, fallbackActive: false });
    } catch {
      setRendererInfo("webgl_active");
    }

    // Studio 3-point lighting tuned for natural human skin tones
    scene.add(new THREE.AmbientLight(0xffffff, 0.72));
    const keyLight = new THREE.DirectionalLight(0xfff7ed, 1.25);
    keyLight.position.set(2.2, 3.0, 3.5);
    scene.add(keyLight);
    const fillLight = new THREE.DirectionalLight(0xe0f2fe, 0.65);
    fillLight.position.set(-2.5, 1.4, 1.5);
    scene.add(fillLight);
    const rimLight = new THREE.DirectionalLight(0x7dd3fc, 0.7);
    rimLight.position.set(0, 2.0, -3.0);
    scene.add(rimLight);

    const controls = new OrbitControls(camera, renderer.domElement);
    controls.enablePan = false;
    controls.minDistance = 1.4;
    controls.maxDistance = 3.4;
    controls.minPolarAngle = Math.PI / 2.6;
    controls.maxPolarAngle = Math.PI / 1.85;
    controls.target.set(0, -0.05, 0);
    controls.update();

    // ---- Temporary Procedural Placeholder Rig (used when no GLB is supplied) ----
    const placeholderMaterials: THREE.Material[] = [];
    const makeMat = (params: THREE.MeshStandardMaterialParameters) => {
      const m = new THREE.MeshStandardMaterial(params);
      placeholderMaterials.push(m);
      return m;
    };
    const matSkin = makeMat({ color: "#d9a987", roughness: 0.62 });
    const matSkinDark = makeMat({ color: "#cfa07f", roughness: 0.62 });
    const matLid = makeMat({ color: "#c89674", roughness: 0.65 });
    const matHair = makeMat({ color: "#1f2937", roughness: 0.85 });
    const matShirt = makeMat({ color: "#1e3a5f", roughness: 0.78, metalness: 0.05 });
    const matCollar = makeMat({ color: "#e2e8f0", roughness: 0.65 });
    const matSclera = makeMat({ color: "#f8fafc", roughness: 0.25 });
    const matPupil = makeMat({ color: "#1e293b", roughness: 0.2 });
    const matLipUpper = makeMat({ color: "#a65b5b", roughness: 0.55 });
    const matLipLower = makeMat({ color: "#9e5252", roughness: 0.55 });
    const matMouthCav = new THREE.MeshBasicMaterial({ color: "#3b0f18" });
    placeholderMaterials.push(matMouthCav);

    const placeholderRoot = new THREE.Group();
    placeholderRoot.position.set(0, -0.05, 0);
    scene.add(placeholderRoot);

    const torsoGroup = new THREE.Group();
    torsoGroup.position.set(0, -0.82, 0);
    placeholderRoot.add(torsoGroup);

    const torsoMesh = new THREE.Mesh(new THREE.CylinderGeometry(0.38, 0.48, 0.72, 32), matShirt);
    torsoMesh.position.set(0, 0.12, 0);
    torsoGroup.add(torsoMesh);

    const shL = new THREE.Mesh(new THREE.SphereGeometry(0.24, 24, 24), matShirt);
    shL.position.set(-0.42, 0.34, 0);
    shL.scale.set(1.15, 0.72, 0.85);
    torsoGroup.add(shL);

    const shR = new THREE.Mesh(new THREE.SphereGeometry(0.24, 24, 24), matShirt);
    shR.position.set(0.42, 0.34, 0);
    shR.scale.set(1.15, 0.72, 0.85);
    torsoGroup.add(shR);

    const collar = new THREE.Mesh(new THREE.TorusGeometry(0.16, 0.032, 16, 32), matCollar);
    collar.position.set(0, 0.48, 0.04);
    collar.rotation.set(0.18, 0, 0);
    torsoGroup.add(collar);

    const neckGroup = new THREE.Group();
    neckGroup.position.set(0, -0.32, 0);
    placeholderRoot.add(neckGroup);

    const neckMesh = new THREE.Mesh(new THREE.CylinderGeometry(0.115, 0.135, 0.28, 24), matSkin);
    neckMesh.position.set(0, 0.1, 0);
    neckGroup.add(neckMesh);

    const headGroup = new THREE.Group();
    headGroup.position.set(0, 0.42, 0);
    neckGroup.add(headGroup);

    const cranium = new THREE.Mesh(new THREE.SphereGeometry(0.36, 40, 40), matSkin);
    cranium.scale.set(0.92, 1.12, 0.96);
    headGroup.add(cranium);

    const hair = new THREE.Mesh(
      new THREE.SphereGeometry(0.365, 32, 32, 0, Math.PI * 2, 0, Math.PI * 0.56),
      matHair
    );
    hair.position.set(0, 0.13, -0.02);
    hair.scale.set(0.96, 0.82, 0.98);
    headGroup.add(hair);

    const earGeo = new THREE.SphereGeometry(0.09, 16, 16);
    const earL = new THREE.Mesh(earGeo, matSkin);
    earL.position.set(-0.335, 0.02, -0.01);
    earL.scale.set(0.45, 0.9, 0.55);
    headGroup.add(earL);
    const earR = new THREE.Mesh(earGeo, matSkin);
    earR.position.set(0.335, 0.02, -0.01);
    earR.scale.set(0.45, 0.9, 0.55);
    headGroup.add(earR);

    const nose = new THREE.Mesh(new THREE.ConeGeometry(0.042, 0.13, 16), matSkinDark);
    nose.position.set(0, -0.02, 0.355);
    nose.rotation.set(0.18, 0, 0);
    headGroup.add(nose);

    const scleraGeo = new THREE.SphereGeometry(0.056, 20, 20);
    const eyeL = new THREE.Mesh(scleraGeo, matSclera);
    eyeL.position.set(-0.135, 0.075, 0.285);
    eyeL.scale.set(1.15, 0.78, 0.65);
    headGroup.add(eyeL);
    const eyeR = new THREE.Mesh(scleraGeo, matSclera);
    eyeR.position.set(0.135, 0.075, 0.285);
    eyeR.scale.set(1.15, 0.78, 0.65);
    headGroup.add(eyeR);

    const pupilGeo = new THREE.SphereGeometry(0.024, 16, 16);
    const pupilL = new THREE.Mesh(pupilGeo, matPupil);
    pupilL.position.set(-0.135, 0.075, 0.32);
    headGroup.add(pupilL);
    const pupilR = new THREE.Mesh(pupilGeo, matPupil);
    pupilR.position.set(0.135, 0.075, 0.32);
    headGroup.add(pupilR);

    const lidGeo = new THREE.BoxGeometry(0.11, 0.075, 0.06);
    const eyelidL = new THREE.Mesh(lidGeo, matLid);
    eyelidL.position.set(-0.135, 0.115, 0.305);
    eyelidL.scale.set(1.18, 0.08, 0.68);
    headGroup.add(eyelidL);
    const eyelidR = new THREE.Mesh(lidGeo, matLid);
    eyelidR.position.set(0.135, 0.115, 0.305);
    eyelidR.scale.set(1.18, 0.08, 0.68);
    headGroup.add(eyelidR);

    const browGeo = new THREE.BoxGeometry(0.115, 0.022, 0.025);
    const browL = new THREE.Mesh(browGeo, matHair);
    browL.position.set(-0.135, 0.185, 0.305);
    browL.rotation.set(0, 0, 0.05);
    headGroup.add(browL);
    const browR = new THREE.Mesh(browGeo, matHair);
    browR.position.set(0.135, 0.185, 0.305);
    browR.rotation.set(0, 0, -0.05);
    headGroup.add(browR);

    const mouthCav = new THREE.Mesh(new THREE.PlaneGeometry(0.13, 0.055), matMouthCav);
    mouthCav.position.set(0, -0.175, 0.312);
    headGroup.add(mouthCav);

    const upperLip = new THREE.Mesh(new THREE.BoxGeometry(0.135, 0.022, 0.025), matLipUpper);
    upperLip.position.set(0, -0.155, 0.322);
    headGroup.add(upperLip);

    const lowerLip = new THREE.Mesh(new THREE.BoxGeometry(0.125, 0.024, 0.025), matLipLower);
    lowerLip.position.set(0, -0.195, 0.322);
    headGroup.add(lowerLip);

    const jawGroup = new THREE.Group();
    jawGroup.position.set(0, -0.22, 0.16);
    const jawMesh = new THREE.Mesh(new THREE.SphereGeometry(0.19, 24, 24), matSkin);
    jawMesh.scale.set(0.92, 0.62, 0.72);
    jawGroup.add(jawMesh);
    headGroup.add(jawGroup);

    // Optional real GLB/GLTF character
    let loadedGltf: LoadedGltfCharacter | null = null;
    let cancelled = false;
    if (modelUrl) {
      loadGltfHumanCharacter(modelUrl)
        .then((char) => {
          if (cancelled) {
            char.dispose();
            return;
          }
          loadedGltf = char;
          placeholderRoot.visible = false;
          scene.add(char.root);
          propsRef.current.onModelReport?.({
            ...char.report,
            triangleCount: char.triangleCount,
            clipNames: char.clipNames,
          });
          propsRef.current.onDiagnostics?.({ modelStatus: char.report.source });
        })
        .catch((err) => {
          if (cancelled) return;
          placeholderRoot.visible = true;
          propsRef.current.onModelReport?.({
            loaded: false,
            source: modelUrl,
            isPlaceholderRig: true,
            licenseNote: "Fallback to placeholder rig after GLB load failure.",
            meshCount: 0,
            boneNames: [],
            morphTargetNames: [],
            hasARKitBlendshapes: false,
            error: String(err?.message ?? err),
          });
          propsRef.current.onDiagnostics?.({ modelStatus: "placeholder_fallback_after_glb_error" });
        });
    }

    let rafId = 0;
    let prevTs = performance.now();
    const startTs = prevTs;
    let diagFrames = 0;
    let diagElapsed = 0;

    const handleResize = () => {
      const w = container.clientWidth || 640;
      const h = container.clientHeight || 380;
      camera.aspect = w / h;
      camera.updateProjectionMatrix();
      renderer.setSize(w, h);
    };
    window.addEventListener("resize", handleResize);

    const animate = (nowTs: number) => {
      rafId = requestAnimationFrame(animate);
      const rawDt = Math.max(0.001, (nowTs - prevTs) / 1000);
      prevTs = nowTs;
      const dt = Math.min(0.05, rawDt);
      const elapsedS = (nowTs - startTs) / 1000;

      const {
        expressionIntensity: k,
        manualExpression: mExpr,
        simulatedLipSync: simLS,
        onDiagnostics: onDiag,
      } = propsRef.current;

      const out = controller.step(elapsedS, dt, k, simLS ?? undefined, mExpr);

      if (loadedGltf) {
        loadedGltf.applyFrame(out.expression, out.pose, out.lipSync.viseme, dt);
      } else {
        torsoGroup.position.y = -0.82 + out.pose.spineBreath;
        torsoGroup.scale.y = 1 + out.pose.spineBreath * 1.4;
        neckGroup.rotation.x = out.pose.neckPitch;
        headGroup.rotation.set(out.pose.headPitch, out.pose.headYaw, out.pose.headRoll);

        const open = out.expression.jawOpen;
        const smile = out.expression.mouthSmile;
        const funnel = out.expression.mouthFunnel;
        jawGroup.position.y = -0.22 - open * 0.065;
        mouthCav.scale.set(1.0 + smile * 0.25 - funnel * 0.38, Math.max(0.08, open * 1.55), 1);
        mouthCav.position.y = -0.175 - open * 0.025;
        upperLip.position.y = -0.155 + open * 0.015;
        upperLip.scale.x = 1.0 + smile * 0.22 - funnel * 0.32;
        lowerLip.position.y = -0.195 - open * 0.055;
        lowerLip.scale.x = 1.0 + smile * 0.18 - funnel * 0.35;

        const blinkL = Math.max(0.04, out.expression.blinkLeft);
        const blinkR = Math.max(0.04, out.expression.blinkRight);
        eyelidL.scale.y = blinkL * 1.25;
        eyelidL.position.y = 0.115 - blinkL * 0.04;
        eyelidR.scale.y = blinkR * 1.25;
        eyelidR.position.y = 0.115 - blinkR * 0.04;

        pupilL.position.x = -0.135 + out.expression.eyeGazeX * 0.028;
        pupilL.position.y = 0.075 + out.expression.eyeGazeY * 0.02;
        pupilR.position.x = 0.135 + out.expression.eyeGazeX * 0.028;
        pupilR.position.y = 0.075 + out.expression.eyeGazeY * 0.02;

        browL.position.y = 0.185 + out.expression.browRaise * 0.035;
        browL.rotation.z = 0.05 + out.expression.browRaise * 0.12;
        browR.position.y = 0.185 + out.expression.browRaise * 0.035;
        browR.rotation.z = -0.05 - out.expression.browRaise * 0.12;
      }

      controls.update();
      renderer.render(scene, camera);

      if (onDiag) {
        diagFrames += 1;
        diagElapsed += rawDt;
        if (diagElapsed >= 0.25) {
          onDiag({
            state: out.state,
            mode: out.lipSync.mode,
            fps: Math.round((diagFrames / diagElapsed) * 10) / 10,
            frameTimeMs: Math.round(rawDt * 1000 * 10) / 10,
            audioLevel: Math.round(out.lipSync.audioLevel * 100) / 100,
            mouthOpen: Math.round(out.expression.jawOpen * 100) / 100,
            activeViseme: out.lipSync.viseme,
          });
          diagFrames = 0;
          diagElapsed = 0;
        }
      }
    };

    rafId = requestAnimationFrame(animate);

    return () => {
      cancelled = true;
      cancelAnimationFrame(rafId);
      window.removeEventListener("resize", handleResize);
      controls.dispose();
      renderer.dispose();
      if (loadedGltf) {
        loadedGltf.dispose();
      }
      placeholderRoot.traverse((obj) => {
        if ((obj as THREE.Mesh).isMesh) {
          (obj as THREE.Mesh).geometry?.dispose();
        }
      });
      placeholderMaterials.forEach((m) => m.dispose());
      if (renderer.domElement.parentNode === container) {
        container.removeChild(renderer.domElement);
      }
    };
  }, [controller, modelUrl]);

  if (!webglOk) {
    return (
      <div
        className={`flex ${heightClassName} w-full flex-col items-center justify-center rounded-2xl border border-slate-200 bg-slate-100 text-slate-600`}
      >
        <UserCircle2 className="h-24 w-24 text-sky-500" />
        <p className="mt-3 text-sm font-medium">Static Avatar Fallback</p>
        <p className="mt-1 text-xs text-slate-500">WebGL is unavailable in this browser environment.</p>
      </div>
    );
  }

  return (
    <div
      className={`relative ${heightClassName} w-full overflow-hidden rounded-2xl`}
    >
      <div ref={containerRef} className="h-full w-full" />
      <div className="sr-only" data-testid="webgl-renderer-info">
        {rendererInfo}
      </div>
    </div>
  );
}

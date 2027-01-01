"use client";

import React, { useEffect, useRef, useState } from "react";
import * as THREE from "three";
import { Bot } from "lucide-react";
import { isWebGLAvailable } from "../adapters/CharacterModelAdapter";
import type { AvatarAnimationController } from "../engines/AvatarAnimationController";
import type { AvatarDiagnostics, LipSyncFrame } from "../types/avatar.types";

interface ReusedRealEstateRobot3DProps {
  controller: AvatarAnimationController;
  simulatedLipSync?: LipSyncFrame | null;
  className?: string;
  onDiagnostics?: (diag: Partial<AvatarDiagnostics>) => void;
}

/**
 * Direct port of the approved Real Estate Voice AI 3D Robot visual
 * (source: RealEstate_Voice_AI_English_Hindi_Development/frontend/src/components/RobotAvatar3D.tsx).
 *
 * Preserves the exact light-white (#FFFFFF/#F8FCFF) + sky-blue (#38BDF8/#0EA5E9) humanoid geometry,
 * three-point lighting, articulated head/arms/elbows/wrists/hands, glowing eyes, oscillating mouth
 * soundwave, and conversational gestures — adapted to AI Tutor's Step 03 AvatarAnimationController
 * with zero Real Estate business logic and zero duplicate animation loops.
 */
export function ReusedRealEstateRobot3D({
  controller,
  simulatedLipSync = null,
  className = "w-64 h-64",
  onDiagnostics,
}: ReusedRealEstateRobot3DProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const [hasWebGL, setHasWebGL] = useState<boolean>(true);

  const propsRef = useRef({ simulatedLipSync, onDiagnostics });
  propsRef.current = { simulatedLipSync, onDiagnostics };

  useEffect(() => {
    const ok = isWebGLAvailable();
    setHasWebGL(ok);
    propsRef.current.onDiagnostics?.({ webglSupported: ok, fallbackActive: !ok });
    if (!ok || !containerRef.current) return;

    const container = containerRef.current;
    const width = container.clientWidth || 256;
    const height = container.clientHeight || 256;

    // 1. Scene & Camera
    const scene = new THREE.Scene();
    const camera = new THREE.PerspectiveCamera(40, width / height, 0.1, 100);
    camera.position.set(0, 0.15, 3.5);

    // 2. WebGL Renderer
    const renderer = new THREE.WebGLRenderer({
      antialias: true,
      alpha: true,
      powerPreference: "high-performance",
    });
    renderer.setSize(width, height);
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    renderer.outputColorSpace = THREE.SRGBColorSpace;
    renderer.toneMapping = THREE.ACESFilmicToneMapping;
    renderer.toneMappingExposure = 1.15;
    container.innerHTML = "";
    container.appendChild(renderer.domElement);

    try {
      const ctx = renderer.getContext();
      const dbg = ctx.getExtension("WEBGL_debug_renderer_info");
      const info = dbg
        ? String(ctx.getParameter(dbg.UNMASKED_RENDERER_WEBGL))
        : String(ctx.getParameter(ctx.RENDERER));
      propsRef.current.onDiagnostics?.({ rendererInfo: info, webglSupported: true, fallbackActive: false });
    } catch {
      // ignore unavailable extension
    }

    // 3. Three-Point Studio Lighting (Key, Sky-Blue Rim, Soft Fill)
    scene.add(new THREE.AmbientLight(0xffffff, 1.25));
    const keyLight = new THREE.DirectionalLight(0xffffff, 2.5);
    keyLight.position.set(2.0, 3.0, 3.0);
    scene.add(keyLight);

    const rimLight = new THREE.DirectionalLight(0x38bdf8, 3.2);
    rimLight.position.set(-2.5, 2.0, -2.0);
    scene.add(rimLight);

    const fillLight = new THREE.DirectionalLight(0xe0f2fe, 1.35);
    fillLight.position.set(0, -2.0, 2.0);
    scene.add(fillLight);

    const pointLight = new THREE.PointLight(0x0ea5e9, 3.2, 6.0);
    pointLight.position.set(0, 0.3, 1.2);
    scene.add(pointLight);

    // 4. Approved Light White + Sky Blue Materials
    const materials: THREE.Material[] = [];
    const reg = <T extends THREE.Material>(m: T): T => {
      materials.push(m);
      return m;
    };
    const pureWhiteMat = reg(new THREE.MeshStandardMaterial({ color: 0xffffff, roughness: 0.18, metalness: 0.08 }));
    const mainBodyMat = reg(new THREE.MeshStandardMaterial({ color: 0xf8fcff, roughness: 0.22, metalness: 0.1 }));
    const softReflectiveMat = reg(new THREE.MeshStandardMaterial({ color: 0xf0f9ff, roughness: 0.15, metalness: 0.12 }));
    const lightSkyBlueMat = reg(new THREE.MeshStandardMaterial({ color: 0xe0f2fe, roughness: 0.25, metalness: 0.2 }));
    const jointSkyBlueMat = reg(new THREE.MeshStandardMaterial({ color: 0xbae6fd, roughness: 0.28, metalness: 0.3 }));
    const skyBlueAccentMat = reg(new THREE.MeshStandardMaterial({ color: 0x38bdf8, roughness: 0.2, metalness: 0.4 }));
    const glowingBlueDetailMat = reg(new THREE.MeshBasicMaterial({ color: 0x0ea5e9, transparent: true, opacity: 0.95 }));
    const skyBlueEyePupilMat = reg(new THREE.MeshBasicMaterial({ color: 0x38bdf8 }));
    const mouthMat = reg(new THREE.MeshBasicMaterial({ color: 0x0ea5e9, transparent: true, opacity: 0.95 }));

    // 5. Humanoid Robot Hierarchy
    const robotGroup = new THREE.Group();
    scene.add(robotGroup);

    const torsoGroup = new THREE.Group();
    torsoGroup.position.set(0, -0.22, 0);
    robotGroup.add(torsoGroup);

    const bodyMesh = new THREE.Mesh(new THREE.CylinderGeometry(0.38, 0.32, 0.68, 32), mainBodyMat);
    bodyMesh.position.y = -0.28;
    torsoGroup.add(bodyMesh);

    const chestPlateMesh = new THREE.Mesh(
      new THREE.CylinderGeometry(0.39, 0.34, 0.36, 32, 1, false, -Math.PI * 0.35, Math.PI * 0.7),
      pureWhiteMat
    );
    chestPlateMesh.position.set(0, -0.16, 0.01);
    torsoGroup.add(chestPlateMesh);

    const collarMesh = new THREE.Mesh(new THREE.CylinderGeometry(0.48, 0.42, 0.14, 32), lightSkyBlueMat);
    collarMesh.position.y = 0.04;
    torsoGroup.add(collarMesh);

    const chestLight = new THREE.Mesh(new THREE.CylinderGeometry(0.08, 0.08, 0.04, 24), glowingBlueDetailMat);
    chestLight.rotation.x = Math.PI / 2;
    chestLight.position.set(0, -0.2, 0.36);
    torsoGroup.add(chestLight);

    const chestRing = new THREE.Mesh(new THREE.TorusGeometry(0.1, 0.015, 16, 32), glowingBlueDetailMat);
    chestRing.position.set(0, -0.2, 0.37);
    torsoGroup.add(chestRing);

    const neckMesh = new THREE.Mesh(new THREE.CylinderGeometry(0.13, 0.15, 0.22, 24), lightSkyBlueMat);
    neckMesh.position.y = 0.18;
    torsoGroup.add(neckMesh);

    const pistonGeo = new THREE.CylinderGeometry(0.025, 0.025, 0.18, 12);
    const leftPiston = new THREE.Mesh(pistonGeo, jointSkyBlueMat);
    leftPiston.position.set(-0.11, 0.18, 0.04);
    torsoGroup.add(leftPiston);
    const rightPiston = new THREE.Mesh(pistonGeo, jointSkyBlueMat);
    rightPiston.position.set(0.11, 0.18, 0.04);
    torsoGroup.add(rightPiston);

    // Head
    const headGroup = new THREE.Group();
    headGroup.position.set(0, 0.52, 0);
    torsoGroup.add(headGroup);

    const helmetGeo = new THREE.SphereGeometry(0.48, 32, 28);
    helmetGeo.scale(1.05, 1.08, 1.02);
    headGroup.add(new THREE.Mesh(helmetGeo, pureWhiteMat));

    const faceGeo = new THREE.SphereGeometry(0.44, 32, 24, 0, Math.PI * 2, 0, Math.PI * 0.52);
    faceGeo.scale(0.96, 1.02, 0.98);
    const faceMesh = new THREE.Mesh(faceGeo, pureWhiteMat);
    faceMesh.position.set(0, -0.04, 0.07);
    headGroup.add(faceMesh);

    const foreheadGeo = new THREE.SphereGeometry(0.45, 32, 16, 0, Math.PI * 2, 0, Math.PI * 0.26);
    foreheadGeo.scale(0.98, 1.02, 0.99);
    const foreheadMesh = new THREE.Mesh(foreheadGeo, mainBodyMat);
    foreheadMesh.position.set(0, 0.02, 0.06);
    headGroup.add(foreheadMesh);

    const jawMesh = new THREE.Mesh(new THREE.BoxGeometry(0.24, 0.16, 0.24), softReflectiveMat);
    jawMesh.position.set(0, -0.38, 0.22);
    headGroup.add(jawMesh);

    // Ears
    const earGeo = new THREE.CylinderGeometry(0.11, 0.11, 0.07, 24);
    const earRingGeo = new THREE.TorusGeometry(0.08, 0.015, 16, 24);
    const leftEar = new THREE.Mesh(earGeo, skyBlueAccentMat);
    leftEar.rotation.z = Math.PI / 2;
    leftEar.position.set(-0.52, -0.02, 0);
    headGroup.add(leftEar);
    const leftEarRing = new THREE.Mesh(earRingGeo, glowingBlueDetailMat);
    leftEarRing.rotation.y = Math.PI / 2;
    leftEarRing.position.set(-0.55, -0.02, 0);
    headGroup.add(leftEarRing);

    const rightEar = new THREE.Mesh(earGeo, skyBlueAccentMat);
    rightEar.rotation.z = Math.PI / 2;
    rightEar.position.set(0.52, -0.02, 0);
    headGroup.add(rightEar);
    const rightEarRing = new THREE.Mesh(earRingGeo, glowingBlueDetailMat);
    rightEarRing.rotation.y = Math.PI / 2;
    rightEarRing.position.set(0.55, -0.02, 0);
    headGroup.add(rightEarRing);

    // Eyes
    const eyeOuterRingGeo = new THREE.TorusGeometry(0.09, 0.022, 16, 32);
    const eyePupilGeo = new THREE.SphereGeometry(0.065, 24, 24);

    const leftEyeGroup = new THREE.Group();
    leftEyeGroup.position.set(-0.2, 0.04, 0.44);
    leftEyeGroup.add(new THREE.Mesh(eyeOuterRingGeo, glowingBlueDetailMat));
    const leftPupil = new THREE.Mesh(eyePupilGeo, skyBlueEyePupilMat);
    leftPupil.position.z = -0.01;
    leftEyeGroup.add(leftPupil);
    headGroup.add(leftEyeGroup);

    const rightEyeGroup = new THREE.Group();
    rightEyeGroup.position.set(0.2, 0.04, 0.44);
    rightEyeGroup.add(new THREE.Mesh(eyeOuterRingGeo, glowingBlueDetailMat));
    const rightPupil = new THREE.Mesh(eyePupilGeo, skyBlueEyePupilMat);
    rightPupil.position.z = -0.01;
    rightEyeGroup.add(rightPupil);
    headGroup.add(rightEyeGroup);

    // Eyebrows
    const browGeo = new THREE.BoxGeometry(0.16, 0.025, 0.03);
    const leftBrow = new THREE.Mesh(browGeo, skyBlueAccentMat);
    leftBrow.position.set(-0.2, 0.17, 0.45);
    leftBrow.rotation.z = 0.08;
    headGroup.add(leftBrow);
    const rightBrow = new THREE.Mesh(browGeo, skyBlueAccentMat);
    rightBrow.position.set(0.2, 0.17, 0.45);
    rightBrow.rotation.z = -0.08;
    headGroup.add(rightBrow);

    // Mouth & Oscillating Digital Soundwave
    const mouthGeo = new THREE.CapsuleGeometry(0.028, 0.2, 8, 16);
    mouthGeo.rotateZ(Math.PI / 2);
    const mouthMesh = new THREE.Mesh(mouthGeo, mouthMat);
    mouthMesh.position.set(0, -0.21, 0.45);
    headGroup.add(mouthMesh);

    const wavePointCount = 36;
    const wavePositions = new Float32Array(wavePointCount * 3);
    for (let i = 0; i < wavePointCount; i++) {
      const norm = i / (wavePointCount - 1);
      wavePositions[i * 3] = (norm - 0.5) * 0.46;
      wavePositions[i * 3 + 1] = 0;
      wavePositions[i * 3 + 2] = 0.47;
    }
    const mouthWaveGeo = new THREE.BufferGeometry();
    mouthWaveGeo.setAttribute("position", new THREE.BufferAttribute(wavePositions, 3));
    const mouthWaveMat = reg(new THREE.LineBasicMaterial({ color: 0x0ea5e9, transparent: true, opacity: 0.9 }));
    const mouthWaveMesh = new THREE.Line(mouthWaveGeo, mouthWaveMat);
    mouthWaveMesh.position.set(0, -0.21, 0);
    headGroup.add(mouthWaveMesh);

    // Arms & Hands
    const upperArmGeo = new THREE.CapsuleGeometry(0.065, 0.24, 8, 16);
    const forearmGeo = new THREE.CapsuleGeometry(0.055, 0.22, 8, 16);
    const wristGeo = new THREE.CylinderGeometry(0.058, 0.058, 0.03, 16);
    const handGeo = new THREE.BoxGeometry(0.07, 0.09, 0.04);

    const buildArm = (side: -1 | 1) => {
      const shoulder = new THREE.Group();
      shoulder.position.set(side * 0.56, 0.02, 0);
      torsoGroup.add(shoulder);
      shoulder.add(new THREE.Mesh(new THREE.SphereGeometry(0.11, 16, 16), pureWhiteMat));
      shoulder.add(new THREE.Mesh(new THREE.TorusGeometry(0.09, 0.015, 16, 24), skyBlueAccentMat));
      const ua = new THREE.Mesh(upperArmGeo, mainBodyMat);
      ua.position.set(0, -0.16, 0);
      shoulder.add(ua);

      const elbow = new THREE.Group();
      elbow.position.set(0, -0.32, 0);
      shoulder.add(elbow);
      elbow.add(new THREE.Mesh(new THREE.SphereGeometry(0.065, 16, 16), jointSkyBlueMat));
      const fa = new THREE.Mesh(forearmGeo, pureWhiteMat);
      fa.position.set(0, -0.15, 0);
      elbow.add(fa);
      const wrist = new THREE.Mesh(wristGeo, lightSkyBlueMat);
      wrist.position.set(0, -0.24, 0);
      elbow.add(wrist);
      const hand = new THREE.Mesh(handGeo, pureWhiteMat);
      hand.position.set(0, -0.29, 0);
      elbow.add(hand);
      return { shoulder, elbow };
    };

    const leftArm = buildArm(-1);
    const rightArm = buildArm(1);

    // Subtle cursor look tracking
    let targetLookX = 0;
    let targetLookY = 0;
    let currentLookX = 0;
    let currentLookY = 0;
    const handleMouseMove = (event: MouseEvent) => {
      const rect = container.getBoundingClientRect();
      const x = ((event.clientX - rect.left) / (rect.width || 1)) * 2 - 1;
      const y = -(((event.clientY - rect.top) / (rect.height || 1)) * 2 - 1);
      targetLookX = Math.max(-0.6, Math.min(0.6, x * 0.35));
      targetLookY = Math.max(-0.4, Math.min(0.4, y * 0.25));
    };
    window.addEventListener("mousemove", handleMouseMove);

    let rafId = 0;
    let prevTs = performance.now();
    const startTs = prevTs;
    let diagFrames = 0;
    let diagElapsed = 0;

    const animate = (nowTs: number) => {
      rafId = requestAnimationFrame(animate);
      const rawDt = Math.max(0.001, (nowTs - prevTs) / 1000);
      prevTs = nowTs;
      const dt = Math.min(0.05, rawDt);
      const elapsed = (nowTs - startTs) / 1000;

      const { simulatedLipSync: simLS, onDiagnostics: onDiag } = propsRef.current;
      const out = controller.step(elapsed, dt, 1.0, simLS ?? undefined);
      const st = out.state;
      const audioLevel = out.lipSync.audioLevel;
      const mouthOpen = out.expression.jawOpen;
      const mouthWidth = out.lipSync.mouthWidth;

      if (st !== "PAUSED") {
        const lerpSpeed = 0.12;
        currentLookX += (targetLookX - currentLookX) * lerpSpeed;
        currentLookY += (targetLookY - currentLookY) * lerpSpeed;

        torsoGroup.position.y = -0.22 + Math.sin(elapsed * 2.2) * 0.02;

        let targetPitch = out.pose.headPitch + currentLookY * 0.45;
        let targetYaw = out.pose.headYaw + currentLookX * 0.65;
        let targetRoll = out.pose.headRoll;

        let lShX = 0;
        let lShZ = 0.12;
        let lElX = -0.22;
        let rShX = 0;
        let rShY = 0;
        let rShZ = -0.12;
        let rElX = -0.22;

        if (st === "LISTENING" || st === "INTERRUPTED") {
          targetPitch = 0.08 + Math.sin(elapsed * 1.5) * 0.02;
          lShZ = 0.18;
          rShZ = -0.18;
        } else if (st === "THINKING") {
          targetPitch = -0.14;
          targetYaw = 0.12;
          rShX = -0.75;
          rShY = -0.3;
          rElX = -1.25;
        } else if (st === "SPEAKING") {
          const cadence = Math.min(1.0, audioLevel * 2.5 + 0.35);
          lShX = -0.45 + Math.sin(elapsed * 3.8) * 0.18 * cadence;
          lShZ = 0.28 + Math.sin(elapsed * 2.4) * 0.1;
          lElX = -0.65 + Math.sin(elapsed * 4.2) * 0.14;
          rShX = -0.5 + Math.cos(elapsed * 3.4) * 0.2 * cadence;
          rShZ = -0.28 + Math.cos(elapsed * 2.6) * 0.1;
          rElX = -0.7 + Math.cos(elapsed * 3.8) * 0.14;
          targetPitch += Math.sin(elapsed * 6.5) * 0.04 * cadence;
          targetYaw += Math.sin(elapsed * 3.0) * 0.03;
        }

        headGroup.rotation.x += (targetPitch - headGroup.rotation.x) * lerpSpeed;
        headGroup.rotation.y += (targetYaw - headGroup.rotation.y) * lerpSpeed;
        headGroup.rotation.z += (targetRoll - headGroup.rotation.z) * lerpSpeed;

        leftArm.shoulder.rotation.x += (lShX - leftArm.shoulder.rotation.x) * lerpSpeed;
        leftArm.shoulder.rotation.z += (lShZ - leftArm.shoulder.rotation.z) * lerpSpeed;
        leftArm.elbow.rotation.x += (lElX - leftArm.elbow.rotation.x) * lerpSpeed;

        rightArm.shoulder.rotation.x += (rShX - rightArm.shoulder.rotation.x) * lerpSpeed;
        rightArm.shoulder.rotation.y += (rShY - rightArm.shoulder.rotation.y) * lerpSpeed;
        rightArm.shoulder.rotation.z += (rShZ - rightArm.shoulder.rotation.z) * lerpSpeed;
        rightArm.elbow.rotation.x += (rElX - rightArm.elbow.rotation.x) * lerpSpeed;

        // Mouth & digital soundwave (strictly audio-driven: closes during silence)
        const isAudiblySpeaking = st === "SPEAKING" && (mouthOpen >= 0.025 || audioLevel >= 0.025);
        if (isAudiblySpeaking) {
          mouthMesh.scale.set(
            Math.max(0.7, 0.75 + mouthWidth * 0.6),
            Math.max(0.2, mouthOpen * 3.4),
            1.0
          );
          const waveEnergy = Math.min(1.0, audioLevel * 2.6);
          const pos = mouthWaveGeo.attributes.position as THREE.BufferAttribute;
          const arr = pos.array as Float32Array;
          for (let i = 0; i < wavePointCount; i++) {
            const norm = i / (wavePointCount - 1);
            const bell = Math.sin(norm * Math.PI);
            arr[i * 3 + 1] =
              (Math.sin(norm * 18 + elapsed * 16) * 0.035 + Math.sin(norm * 32 - elapsed * 12) * 0.025) *
              waveEnergy *
              bell;
          }
          pos.needsUpdate = true;
        } else {
          mouthMesh.scale.set(0.8, 0.2, 1.0);
          const pos = mouthWaveGeo.attributes.position as THREE.BufferAttribute;
          const arr = pos.array as Float32Array;
          for (let i = 0; i < wavePointCount; i++) arr[i * 3 + 1] = 0;
          pos.needsUpdate = true;
        }

        // Natural blinking + audio glow on eyes
        const blinkScaleY = Math.max(0.12, 1 - out.expression.blinkLeft * 0.88);
        const eyeEnergy = isAudiblySpeaking ? 1.0 + audioLevel * 0.35 : 1.0;
        leftEyeGroup.scale.set(eyeEnergy, eyeEnergy * blinkScaleY, 1.0);
        rightEyeGroup.scale.set(eyeEnergy, eyeEnergy * blinkScaleY, 1.0);
      } else {
        // Paused: ensure mouth and soundwave rest cleanly closed
        mouthMesh.scale.set(0.8, 0.2, 1.0);
        const pos = mouthWaveGeo.attributes.position as THREE.BufferAttribute;
        const arr = pos.array as Float32Array;
        for (let i = 0; i < wavePointCount; i++) arr[i * 3 + 1] = 0;
        pos.needsUpdate = true;
      }

      // Localhost-only non-visual telemetry hook for automated lip-sync geometry acceptance
      if (
        typeof window !== "undefined" &&
        (window.location.hostname === "localhost" || window.location.hostname === "127.0.0.1")
      ) {
        const w = window as unknown as Record<string, unknown>;
        w.__JAI_ROBOT_DIAG__ = {
          ts: performance.now(),
          state: st,
          audioLevel,
          mouthOpen,
          mouthScaleX: mouthMesh.scale.x,
          mouthScaleY: mouthMesh.scale.y,
          mode: out.lipSync.mode,
          viseme: out.lipSync.viseme,
        };
      }

      renderer.render(scene, camera);

      if (onDiag) {
        diagFrames += 1;
        diagElapsed += rawDt;
        if (diagElapsed >= 0.25) {
          onDiag({
            state: st,
            mode: out.lipSync.mode,
            fps: Math.round((diagFrames / diagElapsed) * 10) / 10,
            frameTimeMs: Math.round(rawDt * 1000 * 10) / 10,
            audioLevel: Math.round(audioLevel * 100) / 100,
            mouthOpen: Math.round(mouthOpen * 100) / 100,
            activeViseme: out.lipSync.viseme,
          });
          diagFrames = 0;
          diagElapsed = 0;
        }
      }
    };

    rafId = requestAnimationFrame(animate);

    const resizeObserver = new ResizeObserver(() => {
      const w = container.clientWidth || 256;
      const h = container.clientHeight || 256;
      camera.aspect = w / h;
      camera.updateProjectionMatrix();
      renderer.setSize(w, h);
    });
    resizeObserver.observe(container);

    return () => {
      cancelAnimationFrame(rafId);
      window.removeEventListener("mousemove", handleMouseMove);
      resizeObserver.disconnect();
      renderer.dispose();
      scene.traverse((obj) => {
        if ((obj as THREE.Mesh).isMesh || (obj as THREE.Line).isLine) {
          (obj as THREE.Mesh).geometry?.dispose();
        }
      });
      materials.forEach((m) => m.dispose());
      if (container.contains(renderer.domElement)) {
        container.removeChild(renderer.domElement);
      }
    };
  }, [controller]);

  if (!hasWebGL) {
    return (
      <div className={`flex flex-col items-center justify-center rounded-2xl bg-sky-50 text-sky-600 ${className}`}>
        <Bot className="h-20 w-20" />
        <span className="mt-2 text-xs font-medium">Static Robot Fallback (WebGL unavailable)</span>
      </div>
    );
  }

  return (
    <div
      ref={containerRef}
      className={`relative flex items-center justify-center select-none overflow-hidden ${className}`}
      aria-label="Reused Real Estate 3D Voice AI Humanoid Robot"
    />
  );
}

"use client";

import React, { useRef } from "react";
import { useFrame } from "@react-three/fiber";
import * as THREE from "three";
import type { AvatarAnimationController } from "../engines/AvatarAnimationController";
import type { AvatarDiagnostics, FacialExpressionState, LipSyncFrame } from "../types/avatar.types";

interface HumanAvatar3DProps {
  controller: AvatarAnimationController;
  expressionIntensity?: number;
  manualExpression?: Partial<FacialExpressionState>;
  simulatedLipSync?: LipSyncFrame | null;
  onDiagnostics?: (diag: Partial<AvatarDiagnostics>) => void;
}

/**
 * Temporary procedural 3D human-proportioned tutor bust (NO robot aesthetic).
 * Exposes articulated torso breathing, shoulders, neck, head, jaw, lips, eyelids,
 * gaze-tracking eyes, and eyebrows while awaiting the design team's authorized GLB character.
 */
export function HumanAvatar3D({
  controller,
  expressionIntensity = 1.0,
  manualExpression,
  simulatedLipSync,
  onDiagnostics,
}: HumanAvatar3DProps) {
  const torsoRef = useRef<THREE.Group>(null);
  const headRef = useRef<THREE.Group>(null);
  const neckRef = useRef<THREE.Group>(null);
  const jawRef = useRef<THREE.Group>(null);
  const mouthCavRef = useRef<THREE.Mesh>(null);
  const upperLipRef = useRef<THREE.Mesh>(null);
  const lowerLipRef = useRef<THREE.Mesh>(null);
  const eyelidLRef = useRef<THREE.Mesh>(null);
  const eyelidRRef = useRef<THREE.Mesh>(null);
  const pupilLRef = useRef<THREE.Mesh>(null);
  const pupilRRef = useRef<THREE.Mesh>(null);
  const browLRef = useRef<THREE.Mesh>(null);
  const browRRef = useRef<THREE.Mesh>(null);

  const diagAccum = useRef({ frames: 0, elapsed: 0, lastFrameMs: 16.6 });

  useFrame((state, delta) => {
    const dt = Math.min(0.05, delta);
    const out = controller.step(
      state.clock.elapsedTime,
      dt,
      expressionIntensity,
      simulatedLipSync ?? undefined,
      manualExpression
    );

    // Skeletal posture & breathing
    if (torsoRef.current) {
      torsoRef.current.position.y = -0.82 + out.pose.spineBreath;
      torsoRef.current.scale.y = 1 + out.pose.spineBreath * 1.4;
    }
    if (neckRef.current) {
      neckRef.current.rotation.x = out.pose.neckPitch;
    }
    if (headRef.current) {
      headRef.current.rotation.set(out.pose.headPitch, out.pose.headYaw, out.pose.headRoll);
    }

    // Jaw & mouth articulation
    const open = out.expression.jawOpen;
    const smile = out.expression.mouthSmile;
    const funnel = out.expression.mouthFunnel;
    if (jawRef.current) {
      jawRef.current.position.y = -0.22 - open * 0.065;
    }
    if (mouthCavRef.current) {
      mouthCavRef.current.scale.set(1.0 + smile * 0.25 - funnel * 0.38, Math.max(0.08, open * 1.55), 1);
      mouthCavRef.current.position.y = -0.175 - open * 0.025;
    }
    if (upperLipRef.current) {
      upperLipRef.current.position.y = -0.155 + open * 0.015;
      upperLipRef.current.scale.x = 1.0 + smile * 0.22 - funnel * 0.32;
    }
    if (lowerLipRef.current) {
      lowerLipRef.current.position.y = -0.195 - open * 0.055;
      lowerLipRef.current.scale.x = 1.0 + smile * 0.18 - funnel * 0.35;
    }

    // Eyelids blinking
    const blinkL = Math.max(0.04, out.expression.blinkLeft);
    const blinkR = Math.max(0.04, out.expression.blinkRight);
    if (eyelidLRef.current) {
      eyelidLRef.current.scale.y = blinkL * 1.25;
      eyelidLRef.current.position.y = 0.115 - blinkL * 0.04;
    }
    if (eyelidRRef.current) {
      eyelidRRef.current.scale.y = blinkR * 1.25;
      eyelidRRef.current.position.y = 0.115 - blinkR * 0.04;
    }

    // Eye gaze
    if (pupilLRef.current) {
      pupilLRef.current.position.x = -0.135 + out.expression.eyeGazeX * 0.028;
      pupilLRef.current.position.y = 0.075 + out.expression.eyeGazeY * 0.02;
    }
    if (pupilRRef.current) {
      pupilRRef.current.position.x = 0.135 + out.expression.eyeGazeX * 0.028;
      pupilRRef.current.position.y = 0.075 + out.expression.eyeGazeY * 0.02;
    }

    // Eyebrows
    if (browLRef.current) {
      browLRef.current.position.y = 0.185 + out.expression.browRaise * 0.035;
      browLRef.current.rotation.z = 0.05 + out.expression.browRaise * 0.12;
    }
    if (browRRef.current) {
      browRRef.current.position.y = 0.185 + out.expression.browRaise * 0.035;
      browRRef.current.rotation.z = -0.05 - out.expression.browRaise * 0.12;
    }

    // Diagnostics throttled ~4x/sec to avoid React re-render overhead
    if (onDiagnostics) {
      diagAccum.current.frames += 1;
      diagAccum.current.elapsed += delta;
      diagAccum.current.lastFrameMs = delta * 1000;
      if (diagAccum.current.elapsed >= 0.25) {
        const fps = diagAccum.current.frames / diagAccum.current.elapsed;
        onDiagnostics({
          state: out.state,
          mode: out.lipSync.mode,
          fps: Math.round(fps * 10) / 10,
          frameTimeMs: Math.round(diagAccum.current.lastFrameMs * 10) / 10,
          audioLevel: Math.round(out.lipSync.audioLevel * 100) / 100,
          mouthOpen: Math.round(out.expression.jawOpen * 100) / 100,
          activeViseme: out.lipSync.viseme,
        });
        diagAccum.current.frames = 0;
        diagAccum.current.elapsed = 0;
      }
    }
  });

  const skinColor = "#d9a987";
  const hairColor = "#1f2937";
  const shirtColor = "#1e3a5f";
  const collarColor = "#e2e8f0";

  return (
    <group position={[0, -0.05, 0]}>
      {/* Shoulders & Torso (professional shirt bust) */}
      <group ref={torsoRef} position={[0, -0.82, 0]}>
        <mesh position={[0, 0.12, 0]}>
          <cylinderGeometry args={[0.38, 0.48, 0.72, 32]} />
          <meshStandardMaterial color={shirtColor} roughness={0.78} metalness={0.05} />
        </mesh>
        {/* Shoulders */}
        <mesh position={[-0.42, 0.34, 0]} scale={[1.15, 0.72, 0.85]}>
          <sphereGeometry args={[0.24, 24, 24]} />
          <meshStandardMaterial color={shirtColor} roughness={0.78} />
        </mesh>
        <mesh position={[0.42, 0.34, 0]} scale={[1.15, 0.72, 0.85]}>
          <sphereGeometry args={[0.24, 24, 24]} />
          <meshStandardMaterial color={shirtColor} roughness={0.78} />
        </mesh>
        {/* Collar */}
        <mesh position={[0, 0.48, 0.04]} rotation={[0.18, 0, 0]}>
          <torusGeometry args={[0.16, 0.032, 16, 32]} />
          <meshStandardMaterial color={collarColor} roughness={0.65} />
        </mesh>
      </group>

      {/* Neck */}
      <group ref={neckRef} position={[0, -0.32, 0]}>
        <mesh position={[0, 0.1, 0]}>
          <cylinderGeometry args={[0.115, 0.135, 0.28, 24]} />
          <meshStandardMaterial color={skinColor} roughness={0.68} />
        </mesh>

        {/* Articulated Head */}
        <group ref={headRef} position={[0, 0.42, 0]}>
          {/* Cranium */}
          <mesh scale={[0.92, 1.12, 0.96]}>
            <sphereGeometry args={[0.36, 40, 40]} />
            <meshStandardMaterial color={skinColor} roughness={0.62} />
          </mesh>

          {/* Hair cap */}
          <mesh position={[0, 0.13, -0.02]} scale={[0.96, 0.82, 0.98]}>
            <sphereGeometry args={[0.365, 32, 32, 0, Math.PI * 2, 0, Math.PI * 0.56]} />
            <meshStandardMaterial color={hairColor} roughness={0.85} />
          </mesh>

          {/* Ears */}
          <mesh position={[-0.335, 0.02, -0.01]} scale={[0.45, 0.9, 0.55]}>
            <sphereGeometry args={[0.09, 16, 16]} />
            <meshStandardMaterial color={skinColor} roughness={0.66} />
          </mesh>
          <mesh position={[0.335, 0.02, -0.01]} scale={[0.45, 0.9, 0.55]}>
            <sphereGeometry args={[0.09, 16, 16]} />
            <meshStandardMaterial color={skinColor} roughness={0.66} />
          </mesh>

          {/* Nose */}
          <mesh position={[0, -0.02, 0.355]} rotation={[0.18, 0, 0]}>
            <coneGeometry args={[0.042, 0.13, 16]} />
            <meshStandardMaterial color="#cfa07f" roughness={0.62} />
          </mesh>

          {/* Eyes (sclera + pupils + blinking eyelids) */}
          <mesh position={[-0.135, 0.075, 0.285]} scale={[1.15, 0.78, 0.65]}>
            <sphereGeometry args={[0.056, 20, 20]} />
            <meshStandardMaterial color="#f8fafc" roughness={0.25} />
          </mesh>
          <mesh position={[0.135, 0.075, 0.285]} scale={[1.15, 0.78, 0.65]}>
            <sphereGeometry args={[0.056, 20, 20]} />
            <meshStandardMaterial color="#f8fafc" roughness={0.25} />
          </mesh>
          <mesh ref={pupilLRef} position={[-0.135, 0.075, 0.32]}>
            <sphereGeometry args={[0.024, 16, 16]} />
            <meshStandardMaterial color="#1e293b" roughness={0.2} />
          </mesh>
          <mesh ref={pupilRRef} position={[0.135, 0.075, 0.32]}>
            <sphereGeometry args={[0.024, 16, 16]} />
            <meshStandardMaterial color="#1e293b" roughness={0.2} />
          </mesh>
          {/* Blinking upper eyelids */}
          <mesh ref={eyelidLRef} position={[-0.135, 0.115, 0.305]} scale={[1.18, 0.08, 0.68]}>
            <boxGeometry args={[0.11, 0.075, 0.06]} />
            <meshStandardMaterial color="#c89674" roughness={0.65} />
          </mesh>
          <mesh ref={eyelidRRef} position={[0.135, 0.115, 0.305]} scale={[1.18, 0.08, 0.68]}>
            <boxGeometry args={[0.11, 0.075, 0.06]} />
            <meshStandardMaterial color="#c89674" roughness={0.65} />
          </mesh>

          {/* Eyebrows */}
          <mesh ref={browLRef} position={[-0.135, 0.185, 0.305]} rotation={[0, 0, 0.05]}>
            <boxGeometry args={[0.115, 0.022, 0.025]} />
            <meshStandardMaterial color={hairColor} roughness={0.8} />
          </mesh>
          <mesh ref={browRRef} position={[0.135, 0.185, 0.305]} rotation={[0, 0, -0.05]}>
            <boxGeometry args={[0.115, 0.022, 0.025]} />
            <meshStandardMaterial color={hairColor} roughness={0.8} />
          </mesh>

          {/* Mouth cavity + articulated upper & lower lips */}
          <mesh ref={mouthCavRef} position={[0, -0.175, 0.312]}>
            <planeGeometry args={[0.13, 0.055]} />
            <meshBasicMaterial color="#3b0f18" />
          </mesh>
          <mesh ref={upperLipRef} position={[0, -0.155, 0.322]}>
            <boxGeometry args={[0.135, 0.022, 0.025]} />
            <meshStandardMaterial color="#a65b5b" roughness={0.55} />
          </mesh>
          <mesh ref={lowerLipRef} position={[0, -0.195, 0.322]}>
            <boxGeometry args={[0.125, 0.024, 0.025]} />
            <meshStandardMaterial color="#9e5252" roughness={0.55} />
          </mesh>

          {/* Articulated Jaw / Chin */}
          <group ref={jawRef} position={[0, -0.22, 0.16]}>
            <mesh scale={[0.92, 0.62, 0.72]}>
              <sphereGeometry args={[0.19, 24, 24]} />
              <meshStandardMaterial color={skinColor} roughness={0.62} />
            </mesh>
          </group>
        </group>
      </group>
    </group>
  );
}

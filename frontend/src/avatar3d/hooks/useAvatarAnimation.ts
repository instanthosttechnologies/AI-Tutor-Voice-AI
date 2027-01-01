"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { AvatarAnimationController } from "../engines/AvatarAnimationController";
import type { AvatarDiagnostics, AvatarLifecycleState, LipSyncMode } from "../types/avatar.types";

export function useAvatarAnimation() {
  const controller = useMemo(() => new AvatarAnimationController(), []);
  const [state, setState] = useState<AvatarLifecycleState>("IDLE");
  const [lipSyncMode, setLipSyncModeState] = useState<LipSyncMode>("amplitude_energy");
  const [diagnostics, setDiagnostics] = useState<AvatarDiagnostics>({
    state: "IDLE",
    mode: "amplitude_energy",
    fps: 0,
    frameTimeMs: 0,
    audioLevel: 0,
    mouthOpen: 0,
    activeViseme: "sil",
    modelStatus: "procedural_human_bust_placeholder",
    rendererInfo: "initializing",
    webglSupported: true,
    fallbackActive: false,
  });

  const transition = useCallback(
    (next: AvatarLifecycleState) => {
      const resolved = controller.transition(next);
      setState(resolved);
      return resolved;
    },
    [controller]
  );

  const setLipSyncMode = useCallback(
    (mode: LipSyncMode) => {
      controller.setLipSyncMode(mode);
      setLipSyncModeState(mode);
    },
    [controller]
  );

  const updateDiagnostics = useCallback((partial: Partial<AvatarDiagnostics>) => {
    setDiagnostics((prev) => ({ ...prev, ...partial }));
  }, []);

  useEffect(() => {
    return () => {
      controller.resetAll();
    };
  }, [controller]);

  return {
    controller,
    state,
    lipSyncMode,
    diagnostics,
    transition,
    setLipSyncMode,
    updateDiagnostics,
  };
}

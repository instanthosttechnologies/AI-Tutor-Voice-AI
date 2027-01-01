"use client";

import { useCallback, useEffect, useMemo, useRef } from "react";
import { AvatarAudioAdapter } from "../adapters/AvatarAudioAdapter";
import type { AudioVisemeEngine } from "../engines/AudioVisemeEngine";

export function useAvatarAudio(visemeEngine: AudioVisemeEngine) {
  const adapter = useMemo(() => new AvatarAudioAdapter(visemeEngine), [visemeEngine]);
  const audioRef = useRef<HTMLAudioElement | null>(null);

  const attach = useCallback(
    (el: HTMLAudioElement | null) => {
      audioRef.current = el;
      if (el) {
        adapter.attachAudioElement(el);
      }
    },
    [adapter]
  );

  const play = useCallback(() => adapter.play(), [adapter]);
  const pause = useCallback(() => adapter.pause(), [adapter]);
  const stop = useCallback(() => adapter.stopAndInterrupt(), [adapter]);

  useEffect(() => {
    return () => {
      adapter.dispose();
    };
  }, [adapter]);

  return { audioRef, attach, play, pause, stop };
}

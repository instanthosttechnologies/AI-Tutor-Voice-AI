/**
 * Browser Web Audio Adapter for 3D Human Avatar.
 * Supports local audio playback, pause/resume, immediate interruption, and clean disposal.
 */
import { AudioVisemeEngine } from "../engines/AudioVisemeEngine";

export class AvatarAudioAdapter {
  private context: AudioContext | null = null;
  private sourceNode: MediaElementAudioSourceNode | null = null;
  private audioEl: HTMLAudioElement | null = null;
  public readonly visemeEngine: AudioVisemeEngine;

  constructor(visemeEngine?: AudioVisemeEngine) {
    this.visemeEngine = visemeEngine ?? new AudioVisemeEngine();
  }

  public attachAudioElement(el: HTMLAudioElement): void {
    if (this.audioEl === el && this.context) return;
    this.dispose();
    this.audioEl = el;
    const AudioCtx = window.AudioContext || (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext;
    this.context = new AudioCtx();
    const analyser = this.visemeEngine.attachToContext(this.context);
    this.sourceNode = this.context.createMediaElementSource(el);
    this.sourceNode.connect(analyser);
    analyser.connect(this.context.destination);
  }

  public async play(): Promise<void> {
    if (this.context && this.context.state === "suspended") {
      await this.context.resume();
    }
    if (this.audioEl) {
      await this.audioEl.play();
    }
  }

  public pause(): void {
    if (this.audioEl) this.audioEl.pause();
  }

  public stopAndInterrupt(): void {
    if (this.audioEl) {
      this.audioEl.pause();
      this.audioEl.currentTime = 0;
    }
    this.visemeEngine.reset();
  }

  public dispose(): void {
    this.visemeEngine.disconnect();
    if (this.sourceNode) {
      try {
        this.sourceNode.disconnect();
      } catch {
        // ignore
      }
      this.sourceNode = null;
    }
    if (this.context) {
      this.context.close().catch(() => {});
      this.context = null;
    }
    this.audioEl = null;
  }
}

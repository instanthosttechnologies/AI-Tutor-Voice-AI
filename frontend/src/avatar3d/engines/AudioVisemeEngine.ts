/**
 * Audio & Viseme Lip-Sync Engine (Modes A & B) — Step 03 Functional Completion.
 *
 * Mode A (amplitude_energy): Direct reuse of AudioLipSyncEngine RMS + 200-3500 Hz vocal band physics.
 * Mode B (viseme_approx): Lightweight browser-side spectral heuristic mapping energy/formant balance
 *   into approximate visemes (sil, aa, ee, oh, oo, mbp, fv, l) with smooth transition blending.
 *
 * NOTE: Amazon Nova Sonic integration does NOT currently provide guaranteed phoneme timestamps.
 * Therefore Mode B is an approximate browser-side acoustic viseme estimator, NOT verified
 * phoneme-level forced alignment.
 */
import type { LipSyncFrame, LipSyncMode, VisemeKey } from "../types/avatar.types";

export interface LipSyncConfig {
  sensitivity?: number; // 0.3..2.0 multiplier
  silenceThreshold?: number; // RMS floor
  attack?: number; // 0..1 onset smoothing
  decay?: number; // 0..1 release smoothing
  visemeBlendRate?: number; // 0..1 per-frame viseme weight interpolation
}

export class AudioVisemeEngine {
  private audioContext: AudioContext | null = null;
  private analyser: AnalyserNode | null = null;
  private freqData: Uint8Array | null = null;
  private timeData: Uint8Array | null = null;

  private mode: LipSyncMode = "amplitude_energy";
  private currentMouthOpen = 0;
  private currentMouthWidth = 0.5;
  private currentLevel = 0;
  private isSpeaking = false;
  private currentViseme: VisemeKey = "sil";
  private visemeWeights: Record<VisemeKey, number> = {
    sil: 1, aa: 0, ee: 0, oh: 0, oo: 0, mbp: 0, fv: 0, l: 0,
  };

  private sensitivity = 1.0;
  private silenceThreshold = 0.025;
  private smoothingAttack = 0.72;
  private smoothingDecay = 0.24;
  private visemeBlendRate = 0.35;

  public configure(cfg: LipSyncConfig): void {
    if (cfg.sensitivity !== undefined) this.sensitivity = Math.max(0.3, Math.min(2.0, cfg.sensitivity));
    if (cfg.silenceThreshold !== undefined) this.silenceThreshold = Math.max(0.005, Math.min(0.25, cfg.silenceThreshold));
    if (cfg.attack !== undefined) this.smoothingAttack = Math.max(0.05, Math.min(1.0, cfg.attack));
    if (cfg.decay !== undefined) this.smoothingDecay = Math.max(0.02, Math.min(1.0, cfg.decay));
    if (cfg.visemeBlendRate !== undefined) this.visemeBlendRate = Math.max(0.05, Math.min(1.0, cfg.visemeBlendRate));
  }

  public setMode(mode: LipSyncMode): void {
    this.mode = mode;
  }

  public getMode(): LipSyncMode {
    return this.mode;
  }

  public getVisemeWeights(): Record<VisemeKey, number> {
    return { ...this.visemeWeights };
  }

  public attachToContext(context: AudioContext): AnalyserNode {
    this.audioContext = context;
    this.analyser = context.createAnalyser();
    this.analyser.fftSize = 512;
    this.analyser.smoothingTimeConstant = 0.4;
    this.freqData = new Uint8Array(this.analyser.frequencyBinCount);
    this.timeData = new Uint8Array(this.analyser.fftSize);
    return this.analyser;
  }

  /**
   * Pure sample evaluator (works in browser AND Node unit tests without AudioContext).
   */
  public evaluateFromLevels(
    audioLevel: number,
    lowEnergy: number,
    midEnergy: number,
    highEnergy: number,
    speakingAllowed: boolean = true
  ): LipSyncFrame {
    if (!speakingAllowed) {
      this.reset();
      return this.getFrame();
    }

    const scaledLevel = Math.min(1.0, Math.max(0, audioLevel * this.sensitivity));
    const avgVocal = ((lowEnergy + midEnergy + highEnergy) / 3.0) * this.sensitivity;
    const active = scaledLevel > this.silenceThreshold && avgVocal > this.silenceThreshold * 1.1;
    this.isSpeaking = active;

    if (!active) {
      this.decayToRest();
      return this.getFrame();
    }

    const targetOpen = Math.min(1.0, Math.pow(avgVocal * 1.8, 1.2));
    const totalEnergy = lowEnergy + midEnergy + highEnergy;
    const targetWidth =
      totalEnergy > 0
        ? Math.min(1.0, Math.max(0.2, ((midEnergy + highEnergy) / totalEnergy) * 1.15))
        : 0.5;

    if (targetOpen > this.currentMouthOpen) {
      this.currentMouthOpen += (targetOpen - this.currentMouthOpen) * this.smoothingAttack;
    } else {
      this.currentMouthOpen += (targetOpen - this.currentMouthOpen) * this.smoothingDecay;
    }
    this.currentMouthWidth += (targetWidth - this.currentMouthWidth) * 0.2;
    this.currentLevel = scaledLevel;

    const targetViseme =
      this.mode === "viseme_approx"
        ? estimateVisemeFromBands(this.currentMouthOpen, lowEnergy, midEnergy, highEnergy)
        : this.currentMouthOpen > 0.06
        ? "aa"
        : "sil";

    this.currentViseme = targetViseme;
    this.blendVisemeWeights(targetViseme);
    return this.getFrame();
  }

  private blendVisemeWeights(target: VisemeKey): void {
    const keys = Object.keys(this.visemeWeights) as VisemeKey[];
    for (const k of keys) {
      const goal = k === target ? 1 : 0;
      this.visemeWeights[k] += (goal - this.visemeWeights[k]) * this.visemeBlendRate;
    }
  }

  public update(speakingAllowed: boolean = true): LipSyncFrame {
    if (!speakingAllowed) {
      this.reset();
      return this.getFrame();
    }
    if (
      !this.analyser ||
      !this.audioContext ||
      this.audioContext.state !== "running" ||
      !this.freqData ||
      !this.timeData
    ) {
      this.decayToRest();
      return this.getFrame();
    }

    this.analyser.getByteFrequencyData(this.freqData as Uint8Array<ArrayBuffer>);
    this.analyser.getByteTimeDomainData(this.timeData as Uint8Array<ArrayBuffer>);

    let sumSq = 0;
    for (let i = 0; i < this.timeData.length; i++) {
      const norm = (this.timeData[i] - 128) / 128.0;
      sumSq += norm * norm;
    }
    const audioLevel = Math.min(1.0, Math.sqrt(sumSq / this.timeData.length) * 3.5);

    const sr = this.audioContext.sampleRate || 24000;
    const binWidth = sr / 2 / this.freqData.length;
    const b200 = Math.max(1, Math.floor(200 / binWidth));
    const b700 = Math.max(b200 + 1, Math.floor(700 / binWidth));
    const b1800 = Math.max(b700 + 1, Math.floor(1800 / binWidth));
    const b3500 = Math.min(this.freqData.length - 1, Math.ceil(3500 / binWidth));

    const avgBand = (start: number, end: number) => {
      let s = 0;
      let c = 0;
      for (let i = start; i <= end; i++) {
        s += this.freqData![i] / 255.0;
        c++;
      }
      return c > 0 ? s / c : 0;
    };

    const low = avgBand(b200, b700);
    const mid = avgBand(b700, b1800);
    const high = avgBand(b1800, b3500);

    return this.evaluateFromLevels(audioLevel, low, mid, high, true);
  }

  private decayToRest(): void {
    this.currentMouthOpen *= 0.65;
    if (this.currentMouthOpen < 0.01) this.currentMouthOpen = 0;
    this.currentLevel *= 0.65;
    if (this.currentLevel < 0.01) this.currentLevel = 0;
    this.currentMouthWidth += (0.5 - this.currentMouthWidth) * 0.15;
    this.isSpeaking = false;
    this.currentViseme = "sil";
    this.blendVisemeWeights("sil");
  }

  public reset(): void {
    this.currentMouthOpen = 0;
    this.currentMouthWidth = 0.5;
    this.currentLevel = 0;
    this.isSpeaking = false;
    this.currentViseme = "sil";
    this.visemeWeights = { sil: 1, aa: 0, ee: 0, oh: 0, oo: 0, mbp: 0, fv: 0, l: 0 };
  }

  public getFrame(): LipSyncFrame {
    return {
      mouthOpen: Math.max(0, Math.min(1, this.currentMouthOpen)),
      mouthWidth: Math.max(0, Math.min(1, this.currentMouthWidth)),
      audioLevel: Math.max(0, Math.min(1, this.currentLevel)),
      isSpeaking: this.isSpeaking,
      mode: this.mode,
      viseme: this.currentViseme,
    };
  }

  public disconnect(): void {
    this.reset();
    if (this.analyser) {
      try {
        this.analyser.disconnect();
      } catch {
        // ignore already-disconnected node
      }
      this.analyser = null;
    }
    this.audioContext = null;
    this.freqData = null;
    this.timeData = null;
  }
}

export function estimateVisemeFromBands(
  mouthOpen: number,
  low: number,
  mid: number,
  high: number
): VisemeKey {
  if (mouthOpen < 0.05) return "sil";
  const sum = low + mid + high;
  if (sum <= 0.001) return "mbp";
  const rLow = low / sum;
  const rMid = mid / sum;
  const rHigh = high / sum;

  if (rHigh > 0.45) return mouthOpen < 0.25 ? "fv" : "ee";
  if (rLow > 0.52) return mouthOpen > 0.42 ? "oh" : "oo";
  if (rMid > 0.42 && mouthOpen < 0.28) return "l";
  if (mouthOpen < 0.14) return "mbp";
  return "aa";
}

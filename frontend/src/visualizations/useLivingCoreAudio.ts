import { useState, useEffect, useRef } from 'react';
import { useBackend } from '@/adapters/backendContext';
import { SpeechLifecycleState } from '@/types/voice';
import { onAuraSpeechChange } from '@/utils/speech';

export interface UseLivingCoreAudioOptions {
  speechState?: SpeechLifecycleState | null;
  isRecording?: boolean;
  taskState?: string | null;
}

export interface LivingCoreAudioState {
  amplitude: number;
  effectiveSpeechState: SpeechLifecycleState | 'IDLE';
  isVoiceActive: boolean;
  waveBars: number[];
  rawEnergy: number;
}

/**
 * useLivingCoreAudio: High-Fidelity Audio-Reactive Harmonic Dynamics Hook
 *
 * Implements the Thin-Client Voice Contract:
 * - ZERO browser `getUserMedia` or in-browser speech APIs.
 * - Ingests authoritative backend WebSocket telemetry (SPEECH_STATE, voice.energy, SPEECH_ENERGY).
 * - Synthesizes organic multi-octave harmonic resonance curves matching natural human vocal prosody
 *   and synthesized speech cadence.
 * - Provides buttery-smooth 60 FPS interpolated amplitude and 5-band spectrum bars for canvas & UI.
 */
export function useLivingCoreAudio({
  speechState: propSpeechState,
  isRecording = false,
  taskState: _taskState,
}: UseLivingCoreAudioOptions = {}): LivingCoreAudioState {
  const backend = useBackend();

  // Authoritative real-time state from WebSocket events (0ms latency)
  const [eventSpeechState, setEventSpeechState] = useState<SpeechLifecycleState | null>(null);
  const [isLocalTtsSpeaking, setIsLocalTtsSpeaking] = useState<boolean>(false);
  const targetTelemetryEnergyRef = useRef<number | null>(null);
  const lastTelemetryTimeRef = useRef<number>(0);

  // Synchronize with local conversational TTS playback
  useEffect(() => {
    const unsub = onAuraSpeechChange((speaking) => {
      setIsLocalTtsSpeaking(speaking);
    });
    return () => unsub();
  }, []);

  // Smooth interpolated output values
  const [amplitude, setAmplitude] = useState<number>(0.12);
  const [waveBars, setWaveBars] = useState<number[]>([0.15, 0.22, 0.3, 0.22, 0.15]);
  const [rawEnergy, setRawEnergy] = useState<number>(0.0);

  // Internal animation refs
  const smoothAmpRef = useRef<number>(0.12);
  const timeRef = useRef<number>(0);
  const lastFrameTimeRef = useRef<number>(performance.now());
  const rafIdRef = useRef<number | null>(null);
  const lastStatePushTimeRef = useRef<number>(0);

  // 1. Subscribe to backend WebSocket event stream for real-time speech lifecycle & energy
  useEffect(() => {
    const unsubscribe = backend.subscribe_events((event: any) => {
      // Speech Lifecycle Events
      if (
        event.category === 'voice.state' ||
        event.category === 'speech.state' ||
        event.type === 'SPEECH_STATE'
      ) {
        const state = event.state || event.speechState || event.payload?.state;
        if (state) {
          setEventSpeechState(state as SpeechLifecycleState);
        }
      }

      // Audio Telemetry / Energy Events (if backend sends streaming RMS/energy)
      const energy =
        event.energy ??
        event.amplitude ??
        event.volume ??
        event.payload?.energy ??
        event.payload?.amplitude;

      if (typeof energy === 'number' && !isNaN(energy)) {
        targetTelemetryEnergyRef.current = Math.min(1.0, Math.max(0.0, energy));
        lastTelemetryTimeRef.current = performance.now();
      }
    });

    return () => unsubscribe();
  }, [backend]);

  // Determine effective real-time speech state
  const effectiveSpeechState: SpeechLifecycleState | 'IDLE' = (() => {
    if (isLocalTtsSpeaking) {
      return 'SPEAKING';
    }
    if (isRecording) {
      if (eventSpeechState === 'TRANSCRIBING' || eventSpeechState === 'SPEAKING') {
        return eventSpeechState;
      }
      return 'LISTENING';
    }
    return eventSpeechState || propSpeechState || 'IDLE';
  })();

  const isVoiceActive =
    effectiveSpeechState === 'LISTENING' || effectiveSpeechState === 'SPEAKING';

  // 2. High-Performance Audio Synthesis & Harmonic Interpolation Loop
  useEffect(() => {
    const tick = (now: number) => {
      const dt = Math.min(0.05, (now - lastFrameTimeRef.current) / 1000);
      lastFrameTimeRef.current = now;
      timeRef.current += dt;
      const t = timeRef.current;

      // Check if fresh backend telemetry energy arrived within last 350ms
      const hasRecentTelemetry =
        targetTelemetryEnergyRef.current !== null &&
        now - lastTelemetryTimeRef.current < 350;

      let targetAmp = 0.12;
      let instantRawEnergy = 0.0;

      if (effectiveSpeechState === 'LISTENING') {
        if (hasRecentTelemetry && targetTelemetryEnergyRef.current !== null) {
          // Drive directly by backend WASAPI/PortAudio telemetry with micro-formant shimmer
          const baseEnergy = targetTelemetryEnergyRef.current;
          const shimmer = Math.sin(t * 14.0) * 0.06;
          instantRawEnergy = baseEnergy;
          targetAmp = Math.min(0.95, Math.max(0.18, baseEnergy + shimmer));
        } else {
          // Air-gapped natural human vocal prosody simulation:
          // Syllabic cadence (3.8 Hz) + prosodic phrase swell (1.5 Hz) + vocal cord formant (8.4 Hz)
          const syllabic = (Math.sin(t * 3.8) + 1) * 0.5;
          const phrase = (Math.sin(t * 1.5) + 1) * 0.5;
          const formant = Math.sin(t * 8.4) * 0.10;
          const burstGate = Math.max(0, Math.sin(t * 2.1)); // Natural pauses between words

          instantRawEnergy = 0.3 + burstGate * (0.42 * syllabic + formant);
          targetAmp = Math.min(0.92, Math.max(0.18, instantRawEnergy + phrase * 0.08));
        }
      } else if (effectiveSpeechState === 'SPEAKING') {
        // Synthesized speech projection: melodic outward vocal cadence (2.8 Hz) + harmonic resonance
        const cadence = (Math.sin(t * 4.2) + Math.cos(t * 2.4) + 2) / 4;
        const resonance = Math.sin(t * 9.8) * 0.08;
        instantRawEnergy = 0.45 + 0.35 * cadence;
        targetAmp = Math.min(0.90, Math.max(0.24, instantRawEnergy + resonance));
      } else if (effectiveSpeechState === 'TRANSCRIBING') {
        // Cognitive ordering pulse (horizontal structured waves)
        instantRawEnergy = 0.25;
        targetAmp = 0.24 + Math.sin(t * 4.8) * 0.06;
      } else {
        // IDLE / Rest standby: calm meditative respiratory wave
        instantRawEnergy = 0.05;
        targetAmp = 0.10 + Math.sin(t * 1.3) * 0.035;
      }

      // Smooth exponential lerp for organic inertia (no step discontinuities)
      const lerpSpeed = isVoiceActive ? 0.18 : 0.08;
      smoothAmpRef.current += (targetAmp - smoothAmpRef.current) * lerpSpeed;
      const curAmp = smoothAmpRef.current;

      // Calculate 5-band frequency equalizer bars
      const b0 = Math.min(1, Math.max(0.12, curAmp * (0.65 + 0.35 * Math.sin(t * 3.1))));
      const b1 = Math.min(1, Math.max(0.18, curAmp * (0.78 + 0.22 * Math.cos(t * 4.3))));
      const b2 = Math.min(1, Math.max(0.25, curAmp * (0.92 + 0.08 * Math.sin(t * 5.7))));
      const b3 = Math.min(1, Math.max(0.18, curAmp * (0.72 + 0.28 * Math.sin(t * 4.9))));
      const b4 = Math.min(1, Math.max(0.12, curAmp * (0.58 + 0.42 * Math.cos(t * 7.1))));

      // Throttle React state updates to ~30 FPS to avoid main thread starvation
      if (now - lastStatePushTimeRef.current >= 32) {
        lastStatePushTimeRef.current = now;
        setAmplitude(Number(curAmp.toFixed(3)));
        setWaveBars([
          Number(b0.toFixed(2)),
          Number(b1.toFixed(2)),
          Number(b2.toFixed(2)),
          Number(b3.toFixed(2)),
          Number(b4.toFixed(2)),
        ]);
        setRawEnergy(Number(instantRawEnergy.toFixed(3)));
      }

      rafIdRef.current = requestAnimationFrame(tick);
    };

    rafIdRef.current = requestAnimationFrame(tick);

    return () => {
      if (rafIdRef.current !== null) {
        cancelAnimationFrame(rafIdRef.current);
      }
    };
  }, [effectiveSpeechState, isVoiceActive]);

  return {
    amplitude,
    effectiveSpeechState,
    isVoiceActive,
    waveBars,
    rawEnergy,
  };
}

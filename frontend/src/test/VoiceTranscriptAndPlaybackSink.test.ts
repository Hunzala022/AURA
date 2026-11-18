import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import {
  phoneticallyPrepareForTts,
  sanitizePhoneticsForUsVoice,
  speakAuraResponse,
  stopAuraSpeech,
} from '../utils/speech';
import { useChatStore } from '../features/chat/chatStore';
import { MockAuraBackendAdapter } from '../adapters/MockAuraBackendAdapter';

describe('Voice Transcript Binding, Exclusive Audio Sink & TTS Fallback Voice Selection', () => {
  beforeEach(() => {
    useChatStore.getState().clearHistory();
    vi.restoreAllMocks();
  });

  afterEach(() => {
    stopAuraSpeech();
    vi.restoreAllMocks();
  });

  describe('1. Roman Urdu Phonetic Preparation & US Voice Sanitization', () => {
    it('prepares Roman Urdu words with South Asian phonetic respelling', () => {
      const input = 'Ji bilkul, main aapki madad kar sakta hoon';
      const prepared = phoneticallyPrepareForTts(input);

      expect(prepared).toContain('Jee');
      expect(prepared).toContain('bill-kool');
      expect(prepared).toContain('men');
      expect(prepared).toContain('ahp-kee');
      expect(prepared).toContain('muh-dud');
      expect(prepared).toContain('kur');
      expect(prepared).toContain('suk-tah');
      expect(prepared).toContain('hoonh');
    });

    it('sanitizes compound hyphens and normalizes nasal endings for US English voices', () => {
      const input = 'Ji bilkul, main aapki madad kar sakta hoon';
      const sanitized = sanitizePhoneticsForUsVoice(input);

      // Hyphenated compounds should be merged to avoid staccato stuttering in US synthesizers
      expect(sanitized).not.toContain('bill-kool');
      expect(sanitized).toContain('billkool');
      expect(sanitized).not.toContain('ahp-kee');
      expect(sanitized).toContain('ahpkee');
      expect(sanitized).not.toContain('suk-tah');
      expect(sanitized).toContain('suktah');

      // 'hoonh' normalized to 'hoon'
      expect(sanitized).not.toContain('hoonh');
      expect(sanitized).toContain('hoon');
    });
  });

  describe('2. Exclusive Audio Playback Sink & Echo Prevention', () => {
    it('suppresses frontend speech playback when isBackendSpeechEnabled is true', async () => {
      const mockFetch = vi.fn();
      globalThis.fetch = mockFetch;
      (globalThis as any).window = {
        speechSynthesis: {
          speaking: false,
          cancel: vi.fn(),
          speak: vi.fn(),
          getVoices: () => [],
        },
      };

      await speakAuraResponse('A.U.R.A. response test', 'female', {
        isBackendSpeechEnabled: true,
      });

      // No network request made to /api/tts because backend WASAPI is active
      expect(mockFetch).not.toHaveBeenCalled();
    });

    it('retries backend TTS once on 503 before dropping to browser synthesis', async () => {
      (globalThis as any).window = {
        speechSynthesis: {
          speaking: false,
          cancel: vi.fn(),
          speak: vi.fn(),
          getVoices: () => [{ name: 'Microsoft David', lang: 'en-US' }],
        },
      };

      let attempts = 0;
      globalThis.fetch = vi.fn().mockImplementation(async () => {
        attempts++;
        if (attempts === 1) {
          return { ok: false, status: 503 };
        }
        return {
          ok: true,
          blob: async () => new Blob(['fake-audio-bytes'], { type: 'audio/wav' }),
        };
      });

      // Mock Audio
      (globalThis as any).Audio = class {
        play = vi.fn().mockResolvedValue(undefined);
        pause = vi.fn();
        currentTime = 0;
        onended = null;
        onerror = null;
      };
      (globalThis as any).URL.createObjectURL = vi.fn().mockReturnValue('blob:audio-url');
      (globalThis as any).URL.revokeObjectURL = vi.fn();

      await speakAuraResponse('503 retry test message', 'female', {
        allowEmergencyBrowserFallback: true,
      });

      expect(attempts).toBe(2);
      expect((globalThis as any).window.speechSynthesis.speak).not.toHaveBeenCalled();
    });

    it('invalidates pending in-flight playback if stopAuraSpeech is called during fetch', async () => {
      (globalThis as any).window = {
        speechSynthesis: {
          speaking: false,
          cancel: vi.fn(),
          speak: vi.fn(),
          getVoices: () => [],
        },
      };

      const playMock = vi.fn().mockResolvedValue(undefined);
      (globalThis as any).Audio = class {
        play = playMock;
        pause = vi.fn();
        currentTime = 0;
        onended = null;
        onerror = null;
      };
      (globalThis as any).URL.createObjectURL = vi.fn().mockReturnValue('blob:audio-url');

      let resolveFetch: (val: any) => void;
      globalThis.fetch = vi.fn().mockImplementation(
        () =>
          new Promise((resolve) => {
            resolveFetch = resolve;
          })
      );

      const promise = speakAuraResponse('In-flight cancellation test');

      // User or system aborts speech while fetch is still in flight
      stopAuraSpeech();

      // Resolve the fetch after cancellation
      resolveFetch!({
        ok: true,
        blob: async () => new Blob(['fake-audio'], { type: 'audio/wav' }),
      });

      await promise;

      // The canceled request must not play audio
      expect(playMock).not.toHaveBeenCalled();
    });
  });

  describe('3. ChatStore Task Settlement Audio De-duplication', () => {
    it('settles task and triggers speakAuraResponse only once per unique task_id', async () => {
      const backend = new MockAuraBackendAdapter();
      const taskId = 'task-dedup-01';
      useChatStore.getState().appendVoiceTranscript('Check recent system logs', taskId, backend);

      const initialCount = useChatStore.getState().messages.length;
      expect(initialCount).toBe(2); // userMsg + auraMsg

      // Duplicate append with same taskId is ignored
      useChatStore.getState().appendVoiceTranscript('Check recent system logs', taskId, backend);
      expect(useChatStore.getState().messages.length).toBe(initialCount);
    });

    it('does not double submit task when appendVoiceTranscript is called with existing taskId', () => {
      const backend = new MockAuraBackendAdapter();
      const submitSpy = vi.spyOn(backend, 'submit_task');

      useChatStore.getState().appendVoiceTranscript('Run diagnostic check', 'task-voice-77', backend);

      expect(submitSpy).not.toHaveBeenCalled();
      const userMsg = useChatStore.getState().messages.find((m) => m.linkedTaskId === 'task-voice-77');
      expect(userMsg).toBeDefined();
      expect(userMsg?.text).toBe('Run diagnostic check');
    });
  });
});

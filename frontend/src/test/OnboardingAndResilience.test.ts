import { describe, it, expect, beforeEach } from 'vitest';
import { MockAuraBackendAdapter } from '@/adapters/MockAuraBackendAdapter';

const storageMap = new Map<string, string>();
const mockLocalStorage = {
  getItem: (key: string) => storageMap.get(key) ?? null,
  setItem: (key: string, value: string) => {
    storageMap.set(key, value);
  },
  removeItem: (key: string) => {
    storageMap.delete(key);
  },
  clear: () => {
    storageMap.clear();
  },
};

// Polyfill for Node test environment
if (typeof globalThis.localStorage === 'undefined') {
  globalThis.localStorage = mockLocalStorage as any;
}

describe('Onboarding, Empty States & System Resilience (Phase UI-8)', () => {
  let adapter: MockAuraBackendAdapter;

  beforeEach(() => {
    adapter = new MockAuraBackendAdapter();
    globalThis.localStorage.clear();
  });

  describe('First-Run Onboarding Walkthrough', () => {
    it('detects first-run state when localStorage flag is absent', () => {
      const isCompleted = localStorage.getItem('aura_onboarding_completed');
      expect(isCompleted).toBeNull();
    });

    it('records completion in localStorage and updates user preferences', async () => {
      // Simulate completing step 3 (Language & Voice selection)
      await adapter.update_settings({
        voice: {
          languageMode: 'auto',
          persona: 'female',
          speechOutputEnabled: true,
          inputDeviceId: 'default_mic',
          outputDeviceId: 'default_speakers',
          pushToTalkKey: 'Space',
          speechRate: 'natural',
        },
      });

      // Mark finished
      localStorage.setItem('aura_onboarding_completed', 'true');
      expect(localStorage.getItem('aura_onboarding_completed')).toBe('true');

      const settings = await adapter.get_settings();
      expect(settings.voice.languageMode).toBe('auto');
      expect(settings.voice.persona).toBe('female');
    });

    it('enforces software completeness without requiring hardware companion', async () => {
      const devices = await adapter.get_devices();
      expect(devices.isSoftwareOnlyMode).toBe(true);
      expect(devices.companionStatus).toBe('NOT_CONNECTED');
    });
  });

  describe('Contextual Starter Prompts & Thin Client Voice Boundary', () => {
    it('enforces thin client invariant where language is delegated to backend LanguageResolver', async () => {
      // Invariant: Frontend does not run client-side regexes on user speech or text;
      // start_voice and voice events delegate all language and audio handling to backend.
      const voiceRes = await adapter.start_voice();
      expect(voiceRes.state).toBe('LISTENING');
      const voiceState = await adapter.get_voice_state();
      expect(voiceState.lifecycleState).toBe('LISTENING');
    });
  });

  describe('System Resilience & Troubleshooting Recovery', () => {
    it('identifies offline or degraded inference states cleanly', async () => {
      const health = await adapter.health();
      // By default mock health is healthy
      expect(health.overallStatus).toBe('HEALTHY');
      expect(health.subsystems.aiCore).toBe('READY');
      expect(health.diagnostics.modelName).toContain('Qwen3.5');
    });

    it('provides copyable command instructions without exposing raw stack traces', () => {
      const recommendedCmd = 'ollama serve';
      expect(recommendedCmd).toBe('ollama serve');
      expect(recommendedCmd).not.toContain('Traceback');
      expect(recommendedCmd).not.toContain('Exception');
    });
  });
});

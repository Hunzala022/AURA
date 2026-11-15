import { describe, it, expect } from 'vitest';
import { MockAuraBackendAdapter } from '../adapters/MockAuraBackendAdapter';

describe('Global Microphone Privacy Lifecycle & Mute Control', () => {
  it('initializes in armed and unmuted MIC_READY state', async () => {
    const adapter = new MockAuraBackendAdapter();
    const voice = await adapter.get_voice_state();

    expect(voice.lifecycleState).toBe('MIC_READY');
    expect(voice.isMuted).toBe(false);
  });

  it('unambiguously transitions to MIC_OFF when muted', async () => {
    const adapter = new MockAuraBackendAdapter();

    const mutedVoice = await adapter.set_voice_state({
      lifecycleState: 'MIC_OFF',
      isMuted: true,
    });

    expect(mutedVoice.lifecycleState).toBe('MIC_OFF');
    expect(mutedVoice.isMuted).toBe(true);
  });

  it('cycles across all 6 unambiguous privacy states', async () => {
    const adapter = new MockAuraBackendAdapter();
    const states = ['MIC_OFF', 'MIC_READY', 'LISTENING', 'TRANSCRIBING', 'PROCESSING', 'SPEAKING'] as const;

    for (const state of states) {
      const res = await adapter.set_voice_state({ lifecycleState: state });
      expect(res.lifecycleState).toBe(state);
    }
  });
});

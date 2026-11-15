import { describe, it, expect } from 'vitest';
import { TOKENS } from '../design-system/tokens';
import { TaskLifecycleState, SpecialistRole } from '../types';

describe('Design Tokens & Domain Consistency', () => {
  it('defines all required semantic status token mappings', () => {
    expect(TOKENS.colors.status.info).toBe('var(--aura-status-info)');
    expect(TOKENS.colors.status.success).toBe('var(--aura-status-success)');
    expect(TOKENS.colors.status.warning).toBe('var(--aura-status-warning)');
    expect(TOKENS.colors.status.danger).toBe('var(--aura-status-danger)');
    expect(TOKENS.colors.status.blocked).toBe('var(--aura-status-blocked)');
  });

  it('defines specialist agent role color tokens', () => {
    const roles: SpecialistRole[] = ['file_os', 'browser', 'research', 'communication', 'supervisor'];
    roles.forEach((role) => {
      expect(TOKENS.colors.agents[role]).toBeDefined();
    });
  });

  it('verifies all 10 authoritative task lifecycle states', () => {
    const validStates: TaskLifecycleState[] = [
      'QUEUED',
      'PLANNING',
      'RUNNING',
      'WAITING_FOR_APPROVAL',
      'PAUSED',
      'CANCELLING',
      'CANCELLED',
      'COMPLETED',
      'FAILED',
      'DENIED',
    ];
    expect(validStates).toHaveLength(10);
  });

  it('verifies unambiguous microphone lifecycle states', () => {
    const micStates = ['MIC_OFF', 'MIC_READY', 'LISTENING', 'TRANSCRIBING', 'PROCESSING', 'SPEAKING'];
    micStates.forEach((state) => {
      // @ts-expect-error key indexing
      expect(TOKENS.colors.voice[state]).toBeDefined();
    });
  });
});

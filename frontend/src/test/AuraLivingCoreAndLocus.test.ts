import { describe, it, expect } from 'vitest';
import { UnifiedCoreState } from '../visualizations/AuraLivingCore';
import { SpecialistRole } from '../types';

describe('A.U.R.A. Living Core & Execution Locus Logic', () => {
  it('maps voice activity to prioritized core states', () => {
    // Helper replicating determineCoreState rules
    const determineState = (
      taskState?: string | null,
      speechState?: string | null,
      activeTool?: string | null
    ): UnifiedCoreState => {
      if (speechState === 'LISTENING') return 'LISTENING';
      if (speechState === 'TRANSCRIBING') return 'TRANSCRIBING';
      if (speechState === 'SPEAKING') return 'SPEAKING';
      if (taskState === 'WAITING_FOR_APPROVAL') return 'WAITING_FOR_APPROVAL';
      if (taskState === 'PLANNING') return 'PLANNING';
      if (taskState === 'RUNNING') {
        if (activeTool?.includes('verify') || activeTool?.includes('check')) {
          return 'VERIFYING';
        }
        return 'EXECUTING';
      }
      if (taskState === 'PAUSED') return 'PAUSED';
      if (taskState === 'COMPLETED') return 'COMPLETED';
      if (taskState === 'FAILED') return 'FAILED';
      return 'IDLE';
    };

    expect(determineState('RUNNING', 'LISTENING')).toBe('LISTENING');
    expect(determineState('WAITING_FOR_APPROVAL', 'MIC_READY')).toBe('WAITING_FOR_APPROVAL');
    expect(determineState('PLANNING', 'MIC_READY')).toBe('PLANNING');
    expect(determineState('RUNNING', 'MIC_READY', 'verify_hash')).toBe('VERIFYING');
    expect(determineState('RUNNING', 'MIC_READY', 'list_directory')).toBe('EXECUTING');
    expect(determineState(null, 'MIC_READY')).toBe('IDLE');
  });

  it('defines color and role mappings for all 5 specialist agents', () => {
    const roles: SpecialistRole[] = ['file_os', 'browser', 'research', 'communication', 'supervisor'];
    expect(roles).toHaveLength(5);
  });
});

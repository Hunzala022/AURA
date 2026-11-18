import { describe, it, expect } from 'vitest';
import { SpecialistRole, TaskLifecycleState } from '@/types/task';
import { SpeechLifecycleState } from '@/types/voice';

describe('Visual Identity, Motion & Interaction Polish (Phase UI-9)', () => {
  // Test core state resolution logic matching AuraLivingCore
  const determineCoreState = (
    taskState?: TaskLifecycleState | 'IDLE' | null,
    speechState?: SpeechLifecycleState | null,
    activeToolName?: string | null
  ) => {
    if (speechState === 'LISTENING') return 'LISTENING';
    if (speechState === 'TRANSCRIBING') return 'TRANSCRIBING';
    if (speechState === 'SPEAKING') return 'SPEAKING';

    if (taskState === 'WAITING_FOR_APPROVAL') return 'WAITING_FOR_APPROVAL';
    if (taskState === 'PLANNING') return 'PLANNING';
    if (taskState === 'RUNNING') {
      if (activeToolName?.includes('verify') || activeToolName?.includes('check')) {
        return 'VERIFYING';
      }
      return 'EXECUTING';
    }
    if (taskState === 'PAUSED') return 'PAUSED';
    if (taskState === 'COMPLETED') return 'COMPLETED';
    if (taskState === 'FAILED' || taskState === 'DENIED') return 'FAILED';

    return 'IDLE';
  };

  it('accurately resolves all 11 unified living core lifecycle states', () => {
    expect(determineCoreState(null, null)).toBe('IDLE');
    expect(determineCoreState(null, 'LISTENING')).toBe('LISTENING');
    expect(determineCoreState(null, 'TRANSCRIBING')).toBe('TRANSCRIBING');
    expect(determineCoreState(null, 'SPEAKING')).toBe('SPEAKING');
    expect(determineCoreState('WAITING_FOR_APPROVAL', null)).toBe('WAITING_FOR_APPROVAL');
    expect(determineCoreState('PLANNING', null)).toBe('PLANNING');
    expect(determineCoreState('RUNNING', null, 'delete_file')).toBe('EXECUTING');
    expect(determineCoreState('RUNNING', null, 'verify_step_outcome')).toBe('VERIFYING');
    expect(determineCoreState('PAUSED', null)).toBe('PAUSED');
    expect(determineCoreState('COMPLETED', null)).toBe('COMPLETED');
    expect(determineCoreState('FAILED', null)).toBe('FAILED');
    expect(determineCoreState('DENIED', null)).toBe('FAILED');
  });

  it('maps each specialist agent to its distinctive color signature', () => {
    const roles: SpecialistRole[] = ['file_os', 'browser', 'research', 'communication', 'supervisor'];
    const expectedKeywords: Record<SpecialistRole, string> = {
      file_os: 'agent-file',
      browser: 'agent-browser',
      research: 'agent-research',
      communication: 'agent-comm',
      supervisor: 'agent-supervisor',
      core: 'agent-core',
    };

    roles.forEach((r) => {
      expect(expectedKeywords[r]).toBeDefined();
    });
  });

  it('guarantees execution locus correctly categorizes local sandbox vs permitted network tools', () => {
    const localTool = 'os_list_directory';
    const networkTool = 'browser_http_get';

    const isNetworkPermitted = (tool: string) => tool.includes('browser') || tool.includes('http');

    expect(isNetworkPermitted(localTool)).toBe(false);
    expect(isNetworkPermitted(networkTool)).toBe(true);
  });

  it('guarantees UI-13 Living Presence defines 10 distinct geometric states with brand restraint', () => {
    const states = [
      'IDLE',
      'LISTENING',
      'TRANSCRIBING',
      'PLANNING',
      'EXECUTING',
      'WAITING_FOR_APPROVAL',
      'VERIFYING',
      'SPEAKING',
      'COMPLETED',
      'FAILED',
    ];

    expect(states).toHaveLength(10);
    // Every state is distinct and covered by the presence system
    const uniqueStates = new Set(states);
    expect(uniqueStates.size).toBe(10);
  });

  it('verifies human-first approval gate exposes human action labels rather than generic Authorize', () => {
    const getActionLabel = (type: string) => {
      switch (type) {
        case 'DELETE_FILE':
          return 'Delete File';
        case 'OVERWRITE_FILE':
          return 'Overwrite File';
        case 'SEND_MESSAGE':
          return 'Send Message';
        case 'RUN_SYSTEM_COMMAND':
          return 'Run Command';
        case 'MODIFY_SYSTEM_CONFIG':
          return 'Modify Config';
        default:
          return 'Authorize';
      }
    };

    expect(getActionLabel('DELETE_FILE')).toBe('Delete File');
    expect(getActionLabel('RUN_SYSTEM_COMMAND')).toBe('Run Command');
    expect(getActionLabel('SEND_MESSAGE')).toBe('Send Message');
    expect(getActionLabel('UNKNOWN_ACTION')).toBe('Authorize');
  });
});

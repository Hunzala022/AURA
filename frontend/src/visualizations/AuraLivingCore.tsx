import React from 'react';
import { clsx } from 'clsx';
import { TaskLifecycleState, SpecialistRole } from '@/types/task';
import { SpeechLifecycleState } from '@/types/voice';
import { AuraLivingPresence, UnifiedPresenceState } from './AuraLivingPresence';

export type UnifiedCoreState =
  | 'IDLE'
  | 'LISTENING'
  | 'TRANSCRIBING'
  | 'PLANNING'
  | 'EXECUTING'
  | 'WAITING_FOR_APPROVAL'
  | 'VERIFYING'
  | 'SPEAKING'
  | 'PAUSED'
  | 'COMPLETED'
  | 'FAILED';

export interface AuraLivingCoreProps {
  taskState?: TaskLifecycleState | 'IDLE' | 'VERIFYING' | null;
  speechState?: SpeechLifecycleState | 'IDLE' | null;
  activeRole?: SpecialistRole | null;
  activeToolName?: string | null;
  progressPercent?: number;
  onClick?: () => void;
  className?: string;
  amplitude?: number;
  waveBars?: number[];
}

export const AuraLivingCore: React.FC<AuraLivingCoreProps> = ({
  taskState,
  speechState,
  activeRole,
  activeToolName,
  onClick,
  className,
  amplitude = 0.5,
  waveBars,
}) => {
  // Deduce the authoritative unified visual state
  const determineCoreState = (): UnifiedCoreState => {
    // 1. Voice overrides if active and no critical approval
    if (speechState === 'LISTENING') return 'LISTENING';
    if (speechState === 'TRANSCRIBING') return 'TRANSCRIBING';
    if (speechState === 'SPEAKING') return 'SPEAKING';

    // 2. Task lifecycle states
    if (taskState === 'WAITING_FOR_APPROVAL') return 'WAITING_FOR_APPROVAL';
    if (taskState === 'PLANNING') return 'PLANNING';
    if ((taskState as string) === 'VERIFYING') return 'VERIFYING';
    if (taskState === 'RUNNING') {
      // Check if current tool is verifying
      if (activeToolName?.toLowerCase().includes('verify') || activeToolName?.toLowerCase().includes('check')) {
        return 'VERIFYING';
      }
      return 'EXECUTING';
    }
    if (taskState === 'PAUSED') return 'PAUSED';
    if (taskState === 'COMPLETED') return 'COMPLETED';
    if (taskState === 'FAILED' || taskState === 'DENIED') return 'FAILED';

    return 'IDLE';
  };

  const coreState = determineCoreState();

  return (
    <div className={clsx('relative flex flex-col items-center justify-center', className)}>
      <AuraLivingPresence
        state={coreState as UnifiedPresenceState}
        activeSpecialist={activeRole}
        amplitude={amplitude}
        waveBars={waveBars}
        onClick={onClick}
      />
    </div>
  );
};

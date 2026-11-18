import React from 'react';
import { clsx } from 'clsx';
import {
  Clock,
  Activity,
  AlertTriangle,
  PauseCircle,
  XCircle,
  CheckCircle2,
  Shield,
  ShieldAlert,
  Mic,
  MicOff,
  Radio,
  Volume2,
  Cpu,
} from 'lucide-react';
import { TaskLifecycleState } from '@/types/task';
import { SpeechLifecycleState } from '@/types/voice';

export interface TaskStatePillProps {
  state: TaskLifecycleState;
  className?: string;
}

export const TaskStatePill: React.FC<TaskStatePillProps> = ({ state, className }) => {
  const config: Record<
    TaskLifecycleState,
    { label: string; icon: React.ReactNode; colorClasses: string }
  > = {
    QUEUED: {
      label: 'Queued',
      icon: <Clock className="w-3 h-3" />,
      colorClasses: 'bg-surface-sunken text-text-muted border-border-subtle',
    },
    PLANNING: {
      label: 'Planning',
      icon: <Cpu className="w-3 h-3 animate-pulse" />,
      colorClasses: 'bg-status-info-bg text-status-info border-status-info-border',
    },
    RUNNING: {
      label: 'Running',
      icon: <Activity className="w-3 h-3 animate-spin" />,
      colorClasses: 'bg-accent-subtle text-accent-primary border-accent-primary/30',
    },
    WAITING_FOR_APPROVAL: {
      label: 'Approval Required',
      icon: <AlertTriangle className="w-3 h-3 text-status-warning" />,
      colorClasses: 'bg-status-warning-bg text-status-warning border-status-warning-border font-semibold',
    },
    PAUSED: {
      label: 'Paused',
      icon: <PauseCircle className="w-3 h-3" />,
      colorClasses: 'bg-surface-sunken text-text-muted border-border-medium',
    },
    CANCELLING: {
      label: 'Cancelling...',
      icon: <Clock className="w-3 h-3 animate-pulse" />,
      colorClasses: 'bg-status-danger-bg text-status-danger border-status-danger-border',
    },
    CANCELLED: {
      label: 'Cancelled',
      icon: <XCircle className="w-3 h-3" />,
      colorClasses: 'bg-surface-sunken text-text-disabled border-border-subtle',
    },
    COMPLETED: {
      label: 'Completed',
      icon: <CheckCircle2 className="w-3 h-3" />,
      colorClasses: 'bg-status-success-bg text-status-success border-status-success-border',
    },
    FAILED: {
      label: 'Failed',
      icon: <XCircle className="w-3 h-3" />,
      colorClasses: 'bg-status-danger-bg text-status-danger border-status-danger-border',
    },
    DENIED: {
      label: 'Denied by User',
      icon: <ShieldAlert className="w-3 h-3" />,
      colorClasses: 'bg-status-blocked-bg text-status-blocked border-status-blocked-border',
    },
  };

  const item = config[state] || config.QUEUED;

  return (
    <span
      className={clsx(
        'inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-xs font-medium border select-none',
        item.colorClasses,
        className
      )}
      role="status"
      aria-label={`Task state: ${item.label}`}
    >
      <span aria-hidden="true">{item.icon}</span>
      <span>{item.label}</span>
    </span>
  );
};

export interface VoiceStatePillProps {
  state: SpeechLifecycleState;
  className?: string;
}

export const VoiceStatePill: React.FC<VoiceStatePillProps> = ({ state, className }) => {
  const config: Record<
    SpeechLifecycleState,
    { label: string; icon: React.ReactNode; colorClasses: string }
  > = {
    MIC_OFF: {
      label: 'Mic Off',
      icon: <MicOff className="w-3 h-3" />,
      colorClasses: 'bg-surface-sunken text-text-disabled border-border-subtle',
    },
    MIC_READY: {
      label: 'Mic Ready',
      icon: <Mic className="w-3 h-3 text-accent-primary" />,
      colorClasses: 'bg-surface-raised text-text-secondary border-border-subtle',
    },
    LISTENING: {
      label: 'Listening...',
      icon: <Radio className="w-3 h-3 text-status-success animate-pulse" />,
      colorClasses: 'bg-status-success-bg text-status-success border-status-success-border font-semibold',
    },
    TRANSCRIBING: {
      label: 'Transcribing',
      icon: <Activity className="w-3 h-3 text-status-info animate-spin" />,
      colorClasses: 'bg-status-info-bg text-status-info border-status-info-border',
    },
    PROCESSING: {
      label: 'Processing',
      icon: <Cpu className="w-3 h-3 text-status-warning animate-pulse" />,
      colorClasses: 'bg-status-warning-bg text-status-warning border-status-warning-border',
    },
    SPEAKING: {
      label: 'Speaking',
      icon: <Volume2 className="w-3 h-3 text-accent-primary animate-bounce" />,
      colorClasses: 'bg-accent-subtle text-accent-primary border-accent-primary/30',
    },
    IDLE: {
      label: 'Idle',
      icon: <MicOff className="w-3 h-3" />,
      colorClasses: 'bg-surface-sunken text-text-disabled border-border-subtle',
    },
  };

  const item = config[state] || config.MIC_OFF;

  return (
    <span
      className={clsx(
        'inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-medium border select-none transition-colors',
        item.colorClasses,
        className
      )}
      role="status"
      aria-label={`Microphone status: ${item.label}`}
    >
      <span aria-hidden="true">{item.icon}</span>
      <span>{item.label}</span>
    </span>
  );
};

export interface BoundaryPillProps {
  isNetworkPermitted: boolean;
  activeToolName?: string;
  className?: string;
}

export const BoundaryPill: React.FC<BoundaryPillProps> = ({
  isNetworkPermitted,
  activeToolName,
  className,
}) => {
  if (isNetworkPermitted) {
    return (
      <span
        className={clsx(
          'inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-xs font-sans font-medium border select-none',
          'bg-status-warning-bg text-status-warning border-status-warning-border',
          className
        )}
        title={activeToolName ? `Network tool engaged: ${activeToolName}` : 'Network tool permitted'}
      >
        <Radio className="w-3 h-3" aria-hidden="true" />
        <span>Network active</span>
      </span>
    );
  }

  return (
    <span
      className={clsx(
        'inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-xs font-sans font-medium border select-none',
        'bg-status-success-bg text-status-success border-status-success-border',
        className
      )}
      title="AI inference and memory stay local to this workstation. Approved tools connect to network only when permitted."
    >
      <Shield className="w-3 h-3 text-[#43A077]" aria-hidden="true" />
      <span>Local intelligence</span>
    </span>
  );
};

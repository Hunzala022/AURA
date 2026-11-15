import React from 'react';
import { clsx } from 'clsx';
import { TaskLifecycleState } from '@/types/task';
import { Shield, Activity, AlertTriangle, CheckCircle2, XCircle, Cpu } from 'lucide-react';

export interface AuraCorePlaceholderProps {
  state: TaskLifecycleState | 'IDLE';
  activeRole?: string;
  className?: string;
}

export const AuraCorePlaceholder: React.FC<AuraCorePlaceholderProps> = ({
  state,
  activeRole,
  className,
}) => {
  const stateConfig: Record<
    TaskLifecycleState | 'IDLE',
    { ringColor: string; glowColor: string; label: string; icon: React.ReactNode; pulse: boolean }
  > = {
    IDLE: {
      ringColor: 'border-accent-primary/40',
      glowColor: 'shadow-[0_0_24px_rgba(59,130,246,0.2)]',
      label: 'A.U.R.A. STANDBY',
      icon: <Shield className="w-8 h-8 text-accent-primary" />,
      pulse: false,
    },
    QUEUED: {
      ringColor: 'border-text-muted/40',
      glowColor: 'shadow-[0_0_20px_rgba(155,168,192,0.15)]',
      label: 'TASK QUEUED',
      icon: <Cpu className="w-8 h-8 text-text-muted animate-pulse" />,
      pulse: true,
    },
    PLANNING: {
      ringColor: 'border-status-info/60',
      glowColor: 'shadow-[0_0_28px_rgba(56,189,248,0.25)]',
      label: 'SYNTHESIZING PLAN',
      icon: <Cpu className="w-8 h-8 text-status-info animate-spin" />,
      pulse: true,
    },
    RUNNING: {
      ringColor: 'border-accent-primary',
      glowColor: 'shadow-[0_0_36px_rgba(59,130,246,0.35)]',
      label: activeRole ? `EXECUTING (${activeRole.toUpperCase()})` : 'EXECUTING TOOLS',
      icon: <Activity className="w-8 h-8 text-accent-primary animate-pulse" />,
      pulse: true,
    },
    WAITING_FOR_APPROVAL: {
      ringColor: 'border-status-warning',
      glowColor: 'shadow-[0_0_36px_rgba(245,158,11,0.35)]',
      label: 'APPROVAL REQUIRED',
      icon: <AlertTriangle className="w-8 h-8 text-status-warning animate-bounce" />,
      pulse: true,
    },
    PAUSED: {
      ringColor: 'border-text-muted/60',
      glowColor: 'shadow-[0_0_20px_rgba(100,116,139,0.2)]',
      label: 'PAUSED AT CHECKPOINT',
      icon: <Shield className="w-8 h-8 text-text-muted" />,
      pulse: false,
    },
    CANCELLING: {
      ringColor: 'border-status-danger/60',
      glowColor: 'shadow-[0_0_24px_rgba(239,68,68,0.2)]',
      label: 'CANCELLING SAFELY...',
      icon: <Activity className="w-8 h-8 text-status-danger animate-spin" />,
      pulse: true,
    },
    CANCELLED: {
      ringColor: 'border-border-subtle',
      glowColor: '',
      label: 'TASK CANCELLED',
      icon: <XCircle className="w-8 h-8 text-text-disabled" />,
      pulse: false,
    },
    COMPLETED: {
      ringColor: 'border-status-success',
      glowColor: 'shadow-[0_0_32px_rgba(16,185,129,0.3)]',
      label: 'VERIFIED & COMPLETE',
      icon: <CheckCircle2 className="w-8 h-8 text-status-success" />,
      pulse: false,
    },
    FAILED: {
      ringColor: 'border-status-danger',
      glowColor: 'shadow-[0_0_32px_rgba(239,68,68,0.35)]',
      label: 'EXECUTION FAILED',
      icon: <XCircle className="w-8 h-8 text-status-danger" />,
      pulse: false,
    },
    DENIED: {
      ringColor: 'border-status-blocked',
      glowColor: 'shadow-[0_0_28px_rgba(147,51,234,0.3)]',
      label: 'ACTION DENIED BY USER',
      icon: <Shield className="w-8 h-8 text-status-blocked" />,
      pulse: false,
    },
  };

  const current = stateConfig[state] || stateConfig.IDLE;

  return (
    <div
      className={clsx(
        'relative flex flex-col items-center justify-center p-8 select-none',
        className
      )}
      role="region"
      aria-label={`A.U.R.A. Core status: ${current.label}`}
    >
      {/* Outer Pulse Rings */}
      <div
        className={clsx(
          'relative w-36 h-36 rounded-full border-2 flex items-center justify-center transition-all duration-300',
          current.ringColor,
          current.glowColor,
          current.pulse && 'animate-pulse'
        )}
      >
        {/* Inner geometric accent */}
        <div className="w-28 h-28 rounded-full border border-border-subtle flex items-center justify-center bg-surface-sunken/60 backdrop-blur-xs">
          <div className="w-20 h-20 rounded-full border border-border-medium flex items-center justify-center bg-surface-base">
            {current.icon}
          </div>
        </div>
      </div>

      {/* State Label */}
      <div className="mt-4 flex flex-col items-center gap-1">
        <span className="font-mono text-xs tracking-wider uppercase font-semibold text-text-primary">
          {current.label}
        </span>
        <span className="text-[11px] text-text-muted">
          Air-gapped Unified Responsive Agent
        </span>
      </div>
    </div>
  );
};

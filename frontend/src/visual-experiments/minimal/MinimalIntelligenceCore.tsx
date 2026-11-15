import React from 'react';
import { UnifiedState, SpecialistRole } from '../directionTypes';
import { clsx } from 'clsx';
import {
  ShieldCheck,
  Radio,
  Activity,
  Cpu,
  Lock,
  Volume2,
  CheckCircle2,
  XCircle,
  AlertTriangle,
} from 'lucide-react';

interface MinimalIntelligenceCoreProps {
  state: UnifiedState;
  activeSpecialist?: SpecialistRole;
  amplitude?: number;
  className?: string;
}

export const MinimalIntelligenceCore: React.FC<MinimalIntelligenceCoreProps> = ({
  state,
  activeSpecialist = 'file_os',
  amplitude = 0.5,
  className,
}) => {
  const stateConfig: Record<
    UnifiedState,
    {
      title: string;
      caption: string;
      lineColor: string;
      statusBadge: string;
      icon: React.ReactNode;
    }
  > = {
    IDLE: {
      title: 'Ready',
      caption: 'Local model loaded and awaiting instruction',
      lineColor: '#52525B', // Zinc 600
      statusBadge: 'STANDBY',
      icon: <ShieldCheck className="w-3.5 h-3.5 text-zinc-400" />,
    },
    LISTENING: {
      title: 'Listening',
      caption: 'Capturing speech in English or Roman Urdu',
      lineColor: '#10B981', // Emerald
      statusBadge: 'MIC ACTIVE',
      icon: <Radio className="w-3.5 h-3.5 text-emerald-400 animate-pulse" />,
    },
    TRANSCRIBING: {
      title: 'Transcribing',
      caption: 'Processing audio stream to Latin tokens',
      lineColor: '#22D3EE', // Cyan
      statusBadge: 'TRANSCRIBING',
      icon: <Activity className="w-3.5 h-3.5 text-cyan-400 animate-spin" />,
    },
    PLANNING: {
      title: 'Formulating Plan',
      caption: 'Synthesizing verified atomic steps under deterministic policy',
      lineColor: '#A855F7', // Purple
      statusBadge: 'REASONING',
      icon: <Cpu className="w-3.5 h-3.5 text-purple-400" />,
    },
    EXECUTING: {
      title: `Executing: ${activeSpecialist === 'file_os' ? 'File & OS' : activeSpecialist.toUpperCase()}`,
      caption: 'Applying deterministic tool operation to local workstation',
      lineColor: '#38BDF8', // Sky
      statusBadge: 'RUNNING',
      icon: <Activity className="w-3.5 h-3.5 text-sky-400 animate-pulse" />,
    },
    WAITING_FOR_APPROVAL: {
      title: 'Authorization Required',
      caption: 'Execution halted at high-risk safety boundary',
      lineColor: '#F59E0B', // Amber
      statusBadge: 'DECISION GATE',
      icon: <AlertTriangle className="w-3.5 h-3.5 text-amber-400" />,
    },
    VERIFYING: {
      title: 'Verifying Outcome',
      caption: 'Checking filesystem evidence against local host table',
      lineColor: '#10B981', // Emerald
      statusBadge: 'VERIFYING',
      icon: <Lock className="w-3.5 h-3.5 text-emerald-400" />,
    },
    SPEAKING: {
      title: 'Speaking',
      caption: 'Synthesizing voice response through local speakers',
      lineColor: '#60A5FA', // Blue
      statusBadge: 'SPEAKING',
      icon: <Volume2 className="w-3.5 h-3.5 text-blue-400" />,
    },
    COMPLETED: {
      title: 'Completed & Verified',
      caption: 'All steps verified with concrete outcome evidence',
      lineColor: '#10B981', // Emerald
      statusBadge: 'VERIFIED',
      icon: <CheckCircle2 className="w-3.5 h-3.5 text-emerald-400" />,
    },
    FAILED: {
      title: 'Execution Interrupted',
      caption: 'Operation safely stopped by safety policy',
      lineColor: '#EF4444', // Red
      statusBadge: 'STOPPED',
      icon: <XCircle className="w-3.5 h-3.5 text-red-400" />,
    },
  };

  const current = stateConfig[state];

  return (
    <div
      className={clsx(
        'w-full max-w-xl mx-auto py-4 px-5 rounded-2xl bg-zinc-950/80 border border-zinc-800/90 shadow-sm transition-all',
        className
      )}
    >
      {/* Precision Hairline Indicator */}
      <div className="relative w-full h-1 bg-zinc-900 rounded-full overflow-hidden mb-3">
        <div
          className={clsx(
            'h-full transition-all duration-500 rounded-full',
            state === 'LISTENING' && 'animate-pulse',
            state === 'EXECUTING' && 'w-3/4 animate-pulse',
            state === 'PLANNING' && 'w-1/2',
            state === 'WAITING_FOR_APPROVAL' && 'w-full bg-amber-500',
            state === 'COMPLETED' && 'w-full bg-emerald-500',
            state === 'FAILED' && 'w-full bg-red-500',
            state === 'IDLE' && 'w-1/4 bg-zinc-700'
          )}
          style={{
            backgroundColor: current.lineColor,
            opacity: state === 'LISTENING' || state === 'SPEAKING' ? Math.max(0.4, amplitude) : 1,
          }}
        />
      </div>

      {/* Typographic Status Row */}
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2.5">
          <div className="p-1 rounded bg-zinc-900 border border-zinc-800">
            {current.icon}
          </div>
          <div>
            <h4 className="text-xs font-semibold text-zinc-100">{current.title}</h4>
            <p className="text-[11px] text-zinc-400 leading-tight">{current.caption}</p>
          </div>
        </div>

        <div className="flex items-center gap-2">
          <span
            className="text-[10px] font-mono font-bold tracking-wider px-2 py-0.5 rounded border"
            style={{
              color: current.lineColor,
              borderColor: `${current.lineColor}40`,
              backgroundColor: `${current.lineColor}10`,
            }}
          >
            {current.statusBadge}
          </span>
          <span className="text-[9px] font-mono text-zinc-400 uppercase hidden sm:inline">
            DIRECTION C: MINIMAL
          </span>
        </div>
      </div>
    </div>
  );
};

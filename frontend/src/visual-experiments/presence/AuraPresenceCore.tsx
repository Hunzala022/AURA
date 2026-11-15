import React from 'react';
import { UnifiedState, SpecialistRole } from '../directionTypes';
import { clsx } from 'clsx';
import {
  FolderOpen,
  Globe,
  BookOpen,
  MessageSquare,
  ShieldAlert,
  ShieldCheck,
  CheckCircle2,
  AlertTriangle,
  Radio,
  Activity,
  Cpu,
  Volume2,
  Lock,
  XCircle,
} from 'lucide-react';

interface AuraPresenceCoreProps {
  state: UnifiedState;
  activeSpecialist?: SpecialistRole;
  amplitude?: number; // 0 to 1 for voice responsiveness
  className?: string;
  onSelectState?: (st: UnifiedState) => void;
}

export const AuraPresenceCore: React.FC<AuraPresenceCoreProps> = ({
  state,
  activeSpecialist = 'file_os',
  amplitude = 0.5,
  className,
}) => {
  // Specialist definitions positioned in a spatial pentagon constellation
  const specialists: Array<{
    id: SpecialistRole;
    label: string;
    icon: React.ReactNode;
    color: string;
    glow: string;
    coords: { x: number; y: number };
  }> = [
    {
      id: 'file_os',
      label: 'File & OS',
      icon: <FolderOpen className="w-4 h-4" />,
      color: '#06B6D4', // Cyan
      glow: 'rgba(6, 182, 212, 0.4)',
      coords: { x: 50, y: 15 }, // Top
    },
    {
      id: 'browser',
      label: 'Browser',
      icon: <Globe className="w-4 h-4" />,
      color: '#3B82F6', // Blue
      glow: 'rgba(59, 130, 246, 0.4)',
      coords: { x: 85, y: 40 }, // Right-top
    },
    {
      id: 'research',
      label: 'Research',
      icon: <BookOpen className="w-4 h-4" />,
      color: '#8B5CF6', // Purple
      glow: 'rgba(139, 92, 246, 0.4)',
      coords: { x: 72, y: 82 }, // Right-bottom
    },
    {
      id: 'communication',
      label: 'Communication',
      icon: <MessageSquare className="w-4 h-4" />,
      color: '#EC4899', // Pink
      glow: 'rgba(236, 72, 153, 0.4)',
      coords: { x: 28, y: 82 }, // Left-bottom
    },
    {
      id: 'supervisor',
      label: 'Supervisor',
      icon: <ShieldAlert className="w-4 h-4" />,
      color: '#F59E0B', // Amber
      coords: { x: 15, y: 40 }, // Left-top
      glow: 'rgba(245, 158, 11, 0.4)',
    },
  ];

  // State metadata
  const stateMeta: Record<
    UnifiedState,
    {
      label: string;
      subtext: string;
      fieldColor: string;
      fieldGlow: string;
      coreIcon: React.ReactNode;
    }
  > = {
    IDLE: {
      label: 'PRESENCE RESTING',
      subtext: 'Air-gapped local intelligence ready',
      fieldColor: '#38BDF8',
      fieldGlow: 'rgba(56, 189, 248, 0.15)',
      coreIcon: <ShieldCheck className="w-6 h-6 text-sky-400" />,
    },
    LISTENING: {
      label: 'INTAKE FIELD ACTIVE',
      subtext: 'Absorbing voice input in English / Roman Urdu',
      fieldColor: '#10B981',
      fieldGlow: 'rgba(16, 185, 129, 0.35)',
      coreIcon: <Radio className="w-6 h-6 text-emerald-400 animate-pulse" />,
    },
    TRANSCRIBING: {
      label: 'STRUCTURING ACOUSTIC DATA',
      subtext: 'Converting speech stream into local text tokens',
      fieldColor: '#06B6D4',
      fieldGlow: 'rgba(6, 182, 212, 0.3)',
      coreIcon: <Activity className="w-6 h-6 text-cyan-400 animate-spin" />,
    },
    PLANNING: {
      label: 'SYNTHESIZING TRAJECTORY',
      subtext: 'Qwen3.5-4B reasoning over deterministic policies',
      fieldColor: '#8B5CF6',
      fieldGlow: 'rgba(139, 92, 246, 0.35)',
      coreIcon: <Cpu className="w-6 h-6 text-purple-400 animate-pulse" />,
    },
    EXECUTING: {
      label: 'SPECIALIST TRAJECTORY ACTIVE',
      subtext: `Handoff to ${activeSpecialist === 'file_os' ? 'File & OS Specialist' : activeSpecialist.toUpperCase()}`,
      fieldColor: '#06B6D4',
      fieldGlow: 'rgba(6, 182, 212, 0.4)',
      coreIcon: <Activity className="w-6 h-6 text-cyan-400" />,
    },
    WAITING_FOR_APPROVAL: {
      label: 'HUMAN DECISION REQUIRED',
      subtext: 'Trajectory suspended at high-risk authorization gate',
      fieldColor: '#F59E0B',
      fieldGlow: 'rgba(245, 158, 11, 0.45)',
      coreIcon: <AlertTriangle className="w-6 h-6 text-amber-400 animate-bounce" />,
    },
    VERIFYING: {
      label: 'CLOSING VERIFICATION LOOP',
      subtext: 'Confirming filesystem evidence against local state table',
      fieldColor: '#10B981',
      fieldGlow: 'rgba(16, 185, 129, 0.35)',
      coreIcon: <Lock className="w-6 h-6 text-emerald-400" />,
    },
    SPEAKING: {
      label: 'RADIATING VOICE HARMONICS',
      subtext: 'Local neural TTS synthesizing verbal response',
      fieldColor: '#3B82F6',
      fieldGlow: 'rgba(59, 130, 246, 0.35)',
      coreIcon: <Volume2 className="w-6 h-6 text-blue-400 animate-pulse" />,
    },
    COMPLETED: {
      label: 'VERIFIED & HARMONIZED',
      subtext: 'All atomic operations verified with concrete outcomes',
      fieldColor: '#10B981',
      fieldGlow: 'rgba(16, 185, 129, 0.25)',
      coreIcon: <CheckCircle2 className="w-6 h-6 text-emerald-400" />,
    },
    FAILED: {
      label: 'TRAJECTORY INTERRUPTED',
      subtext: 'Controlled unwinding after safety policy trigger',
      fieldColor: '#EF4444',
      fieldGlow: 'rgba(239, 68, 68, 0.25)',
      coreIcon: <XCircle className="w-6 h-6 text-red-400" />,
    },
  };

  const meta = stateMeta[state];
  const activeLocus = specialists.find((s) => s.id === activeSpecialist) || specialists[0];

  return (
    <div
      className={clsx(
        'relative flex flex-col items-center justify-center p-6 select-none transition-all',
        className
      )}
    >
      {/* Visual Spatial Field Canvas */}
      <div className="relative w-80 h-80 flex items-center justify-center">
        {/* SVG Spatial Trajectories & Constellation Mesh */}
        <svg
          className="absolute inset-0 w-full h-full pointer-events-none"
          viewBox="0 0 100 100"
          preserveAspectRatio="none"
        >
          {/* Subtle Constellation Web Connecting All Specialists */}
          <polygon
            points={specialists.map((s) => `${s.coords.x},${s.coords.y}`).join(' ')}
            fill="none"
            stroke="rgba(255,255,255,0.06)"
            strokeWidth="0.4"
            strokeDasharray="1.5,1.5"
          />

          {/* Core-to-Loci Filaments */}
          {specialists.map((s) => {
            const isTarget = s.id === activeSpecialist && (state === 'EXECUTING' || state === 'VERIFYING' || state === 'WAITING_FOR_APPROVAL');
            return (
              <line
                key={`filament-${s.id}`}
                x1="50"
                y1="50"
                x2={s.coords.x}
                y2={s.coords.y}
                stroke={isTarget ? s.color : 'rgba(255,255,255,0.1)'}
                strokeWidth={isTarget ? '1.2' : '0.5'}
                strokeDasharray={isTarget ? 'none' : '2,2'}
                className={clsx(isTarget && 'transition-all duration-300')}
              />
            );
          })}

          {/* Active Energy Trajectory Vector (Executing state) */}
          {state === 'EXECUTING' && (
            <g className="animate-pulse">
              <line
                x1="50"
                y1="50"
                x2={activeLocus.coords.x}
                y2={activeLocus.coords.y}
                stroke={activeLocus.color}
                strokeWidth="1.8"
                strokeLinecap="round"
              />
              <circle
                cx={50 + (activeLocus.coords.x - 50) * 0.65}
                cy={50 + (activeLocus.coords.y - 50) * 0.65}
                r="1.6"
                fill={activeLocus.color}
                className="animate-ping"
              />
            </g>
          )}

          {/* Verification Return Loop (Verifying state) */}
          {state === 'VERIFYING' && (
            <path
              d={`M ${activeLocus.coords.x} ${activeLocus.coords.y} Q 58 42 50 50`}
              fill="none"
              stroke="#10B981"
              strokeWidth="1.6"
              strokeDasharray="2,1"
              className="animate-pulse"
            />
          )}

          {/* Amber Boundary Barrier (Waiting for Approval) */}
          {state === 'WAITING_FOR_APPROVAL' && (
            <g>
              {/* Interruption Gate Bar */}
              <line
                x1={50 + (activeLocus.coords.x - 50) * 0.5 - 6}
                y1={50 + (activeLocus.coords.y - 50) * 0.5 + 4}
                x2={50 + (activeLocus.coords.x - 50) * 0.5 + 6}
                y2={50 + (activeLocus.coords.y - 50) * 0.5 - 4}
                stroke="#F59E0B"
                strokeWidth="2.5"
                strokeLinecap="round"
              />
              <circle
                cx={50 + (activeLocus.coords.x - 50) * 0.5}
                cy={50 + (activeLocus.coords.y - 50) * 0.5}
                r="3"
                fill="none"
                stroke="#F59E0B"
                strokeWidth="0.8"
                className="animate-ping"
              />
            </g>
          )}

          {/* Acoustic Waveforms / Energy Rings */}
          {state === 'LISTENING' && (
            <g className="animate-pulse opacity-60">
              <circle cx="50" cy="50" r={16 + amplitude * 6} fill="none" stroke="#10B981" strokeWidth="0.8" strokeDasharray="1,1" />
              <circle cx="50" cy="50" r={22 + amplitude * 8} fill="none" stroke="#10B981" strokeWidth="0.5" strokeDasharray="2,2" />
            </g>
          )}

          {/* Radiating Voice Waves */}
          {state === 'SPEAKING' && (
            <g className="opacity-70">
              <circle cx="50" cy="50" r="18" fill="none" stroke="#3B82F6" strokeWidth="0.9" className="animate-ping" />
              <circle cx="50" cy="50" r="26" fill="none" stroke="#3B82F6" strokeWidth="0.6" strokeDasharray="3,3" />
            </g>
          )}
        </svg>

        {/* Ambient Fluid Glow Core */}
        <div
          className="absolute w-36 h-36 rounded-full transition-all duration-700 blur-2xl"
          style={{
            backgroundColor: meta.fieldColor,
            opacity: state === 'IDLE' ? 0.12 : 0.28,
            transform: state === 'PLANNING' ? 'scale(1.2)' : 'scale(1.0)',
          }}
        />

        {/* Dynamic Central Presence Vessel */}
        <div
          className={clsx(
            'relative z-10 w-24 h-24 rounded-full flex items-center justify-center transition-all duration-500',
            'border shadow-2xl backdrop-blur-md',
            state === 'IDLE' && 'bg-slate-900/80 border-slate-700/60 shadow-[0_0_24px_rgba(56,189,248,0.15)]',
            state === 'LISTENING' && 'bg-emerald-950/80 border-emerald-500/80 shadow-[0_0_36px_rgba(16,185,129,0.35)]',
            state === 'TRANSCRIBING' && 'bg-cyan-950/80 border-cyan-500/80 shadow-[0_0_30px_rgba(6,182,212,0.35)]',
            state === 'PLANNING' && 'bg-purple-950/80 border-purple-500/80 shadow-[0_0_36px_rgba(139,92,246,0.4)]',
            state === 'EXECUTING' && 'bg-cyan-950/90 border-cyan-400 shadow-[0_0_40px_rgba(6,182,212,0.4)]',
            state === 'WAITING_FOR_APPROVAL' && 'bg-amber-950/90 border-amber-500 shadow-[0_0_45px_rgba(245,158,11,0.45)]',
            state === 'VERIFYING' && 'bg-emerald-950/90 border-emerald-400 shadow-[0_0_32px_rgba(16,185,129,0.35)]',
            state === 'SPEAKING' && 'bg-blue-950/90 border-blue-400 shadow-[0_0_36px_rgba(59,130,246,0.35)]',
            state === 'COMPLETED' && 'bg-emerald-950/90 border-emerald-400 shadow-[0_0_36px_rgba(16,185,129,0.3)]',
            state === 'FAILED' && 'bg-red-950/90 border-red-500/70 shadow-[0_0_30px_rgba(239,68,68,0.3)]'
          )}
        >
          {meta.coreIcon}
        </div>

        {/* Specialist Loci Satellites */}
        {specialists.map((s) => {
          const isActive = s.id === activeSpecialist && (state === 'EXECUTING' || state === 'VERIFYING' || state === 'WAITING_FOR_APPROVAL');
          return (
            <div
              key={s.id}
              className={clsx(
                'absolute z-20 flex flex-col items-center justify-center transition-all duration-300',
                isActive ? 'scale-110' : 'opacity-60 hover:opacity-100 hover:scale-105'
              )}
              style={{
                left: `${s.coords.x}%`,
                top: `${s.coords.y}%`,
                transform: 'translate(-50%, -50%)',
              }}
              title={`${s.label} (${isActive ? 'Active' : 'Standby'})`}
            >
              <div
                className={clsx(
                  'w-8 h-8 rounded-full flex items-center justify-center backdrop-blur-md border transition-all',
                  isActive
                    ? 'border-2 shadow-lg'
                    : 'bg-slate-900/80 border-slate-700/60 text-slate-400'
                )}
                style={{
                  backgroundColor: isActive ? 'rgba(15, 23, 42, 0.95)' : undefined,
                  borderColor: isActive ? s.color : undefined,
                  color: isActive ? s.color : undefined,
                  boxShadow: isActive ? `0 0 16px ${s.glow}` : undefined,
                }}
              >
                {s.icon}
              </div>
              <span
                className={clsx(
                  'mt-1 text-[9px] font-mono tracking-wider uppercase transition-colors whitespace-nowrap',
                  isActive ? 'font-bold' : 'text-slate-400'
                )}
                style={{ color: isActive ? s.color : undefined }}
              >
                {s.label}
              </span>
            </div>
          );
        })}
      </div>

      {/* State Typography & Narrative Anchor */}
      <div className="mt-4 flex flex-col items-center text-center space-y-1">
        <span
          className="text-xs font-mono font-bold tracking-widest uppercase transition-colors"
          style={{ color: meta.fieldColor }}
        >
          {meta.label}
        </span>
        <p className="text-xs text-slate-400 max-w-xs leading-snug">
          {meta.subtext}
        </p>
      </div>
    </div>
  );
};

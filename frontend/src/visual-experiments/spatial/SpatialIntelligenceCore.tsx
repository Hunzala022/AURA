import React from 'react';
import { UnifiedState, SpecialistRole } from '../directionTypes';
import { clsx } from 'clsx';
import {
  FolderOpen,
  Globe,
  BookOpen,
  MessageSquare,
  ShieldAlert,
  Radio,
  Activity,
  Cpu,
  Lock,
  Volume2,
  CheckCircle2,
  XCircle,
  AlertTriangle,
  Compass,
} from 'lucide-react';

interface SpatialIntelligenceCoreProps {
  state: UnifiedState;
  activeSpecialist?: SpecialistRole;
  amplitude?: number;
  className?: string;
}

export const SpatialIntelligenceCore: React.FC<SpatialIntelligenceCoreProps> = ({
  state,
  activeSpecialist = 'file_os',
  amplitude = 0.5,
  className,
}) => {
  const specialists: Array<{ id: SpecialistRole; label: string; icon: React.ReactNode; color: string }> = [
    { id: 'file_os', label: 'File & OS', icon: <FolderOpen className="w-3.5 h-3.5" />, color: '#38BDF8' },
    { id: 'browser', label: 'Browser', icon: <Globe className="w-3.5 h-3.5" />, color: '#6366F1' },
    { id: 'research', label: 'Research', icon: <BookOpen className="w-3.5 h-3.5" />, color: '#A855F7' },
    { id: 'communication', label: 'Communication', icon: <MessageSquare className="w-3.5 h-3.5" />, color: '#F43F5E' },
    { id: 'supervisor', label: 'Supervisor', icon: <ShieldAlert className="w-3.5 h-3.5" />, color: '#F59E0B' },
  ];

  const stateThemes: Record<
    UnifiedState,
    {
      title: string;
      desc: string;
      accent: string;
      secondary: string;
      gradient: string;
      icon: React.ReactNode;
    }
  > = {
    IDLE: {
      title: 'AMBIENT HORIZON QUIET',
      desc: 'Local intelligence resting across workspace topography',
      accent: '#6366F1',
      secondary: '#38BDF8',
      gradient: 'from-indigo-950/40 via-slate-900/40 to-slate-950',
      icon: <Compass className="w-5 h-5 text-indigo-400" />,
    },
    LISTENING: {
      title: 'ACOUSTIC RESONANCE FIELD',
      desc: 'Ambient mesh capturing voice amplitude locally',
      accent: '#10B981',
      secondary: '#34D399',
      gradient: 'from-emerald-950/40 via-teal-950/30 to-slate-950',
      icon: <Radio className="w-5 h-5 text-emerald-400 animate-pulse" />,
    },
    TRANSCRIBING: {
      title: 'TOPOGRAPHIC TOKENIZATION',
      desc: 'Aligning acoustic resonance into structured Latin text',
      accent: '#06B6D4',
      secondary: '#38BDF8',
      gradient: 'from-cyan-950/40 via-sky-950/30 to-slate-950',
      icon: <Activity className="w-5 h-5 text-cyan-400 animate-spin" />,
    },
    PLANNING: {
      title: 'SYNAPTIC DEPTH COGNITION',
      desc: 'Deep multi-layer plan formulation across local policies',
      accent: '#8B5CF6',
      secondary: '#A855F7',
      gradient: 'from-purple-950/40 via-indigo-950/30 to-slate-950',
      icon: <Cpu className="w-5 h-5 text-purple-400 animate-pulse" />,
    },
    EXECUTING: {
      title: 'DIRECTIONAL VECTOR EXECUTION',
      desc: `Specialist stream projecting into ${activeSpecialist.replace('_', ' ').toUpperCase()}`,
      accent: '#0EA5E9',
      secondary: '#38BDF8',
      gradient: 'from-sky-950/50 via-cyan-950/30 to-slate-950',
      icon: <Activity className="w-5 h-5 text-sky-400" />,
    },
    WAITING_FOR_APPROVAL: {
      title: 'LATERAL SAFETY SHEAR',
      desc: 'Spatial flow partitioned until explicit human authorization',
      accent: '#F59E0B',
      secondary: '#D97706',
      gradient: 'from-amber-950/50 via-orange-950/30 to-slate-950',
      icon: <AlertTriangle className="w-5 h-5 text-amber-400 animate-bounce" />,
    },
    VERIFYING: {
      title: 'DUAL-PHASE EVIDENCE CLOSURE',
      desc: 'Interlocking resonance wave validating filesystem proof',
      accent: '#10B981',
      secondary: '#059669',
      gradient: 'from-emerald-950/40 via-slate-900/40 to-slate-950',
      icon: <Lock className="w-5 h-5 text-emerald-400" />,
    },
    SPEAKING: {
      title: 'OUTWARD SOUND PRESSURE WAVE',
      desc: 'Rhythmic verbal synthesis radiating across workspace',
      accent: '#3B82F6',
      secondary: '#60A5FA',
      gradient: 'from-blue-950/40 via-indigo-950/30 to-slate-950',
      icon: <Volume2 className="w-5 h-5 text-blue-400 animate-pulse" />,
    },
    COMPLETED: {
      title: 'SPATIAL EQUILIBRIUM RESTORED',
      desc: 'All operations closed with host verification certificates',
      accent: '#10B981',
      secondary: '#34D399',
      gradient: 'from-emerald-950/30 via-slate-900/30 to-slate-950',
      icon: <CheckCircle2 className="w-5 h-5 text-emerald-400" />,
    },
    FAILED: {
      title: 'TOPOGRAPHIC DISSIPATION',
      desc: 'Non-cohesive vector handled cleanly by safety runtime',
      accent: '#EF4444',
      secondary: '#DC2626',
      gradient: 'from-red-950/40 via-slate-900/30 to-slate-950',
      icon: <XCircle className="w-5 h-5 text-red-400" />,
    },
  };

  const currentTheme = stateThemes[state];

  return (
    <div
      className={clsx(
        'w-full rounded-3xl p-6 border transition-all duration-700 relative overflow-hidden backdrop-blur-xl',
        'bg-gradient-to-b',
        currentTheme.gradient,
        className
      )}
      style={{
        borderColor: `${currentTheme.accent}33`,
        boxShadow: `0 8px 32px -4px ${currentTheme.accent}20`,
      }}
    >
      {/* Top Ambient Horizon Bar */}
      <div className="flex items-center justify-between pb-4 border-b border-white/10">
        <div className="flex items-center gap-3">
          <div
            className="p-2 rounded-xl backdrop-blur-md border transition-colors"
            style={{
              backgroundColor: `${currentTheme.accent}15`,
              borderColor: `${currentTheme.accent}40`,
            }}
          >
            {currentTheme.icon}
          </div>
          <div>
            <div className="flex items-center gap-2">
              <span
                className="text-xs font-mono font-bold tracking-widest uppercase"
                style={{ color: currentTheme.accent }}
              >
                {currentTheme.title}
              </span>
              <span className="text-[10px] font-mono text-slate-400 bg-white/5 px-2 py-0.5 rounded border border-white/10">
                DIRECTION B: SPATIAL
              </span>
            </div>
            <p className="text-xs text-slate-300 mt-0.5">{currentTheme.desc}</p>
          </div>
        </div>

        {/* Lateral Specialist Compass Bar */}
        <div className="hidden md:flex items-center gap-1.5 p-1 rounded-2xl bg-black/40 border border-white/10 backdrop-blur-md">
          {specialists.map((s) => {
            const isActive = s.id === activeSpecialist && (state === 'EXECUTING' || state === 'VERIFYING' || state === 'WAITING_FOR_APPROVAL');
            return (
              <div
                key={s.id}
                className={clsx(
                  'flex items-center gap-1 px-2.5 py-1 rounded-xl text-[11px] font-mono transition-all',
                  isActive
                    ? 'font-bold shadow-md'
                    : 'text-slate-400 hover:text-slate-200 opacity-60'
                )}
                style={{
                  backgroundColor: isActive ? `${s.color}25` : 'transparent',
                  color: isActive ? s.color : undefined,
                  border: isActive ? `1px solid ${s.color}60` : '1px solid transparent',
                }}
              >
                {s.icon}
                <span>{s.label}</span>
              </div>
            );
          })}
        </div>
      </div>

      {/* Topographical Waveform Mesh (Non-orb, ambient canvas) */}
      <div className="relative h-28 my-4 flex items-center justify-center overflow-hidden">
        <svg
          className="w-full h-full"
          viewBox="0 0 800 120"
          preserveAspectRatio="none"
          fill="none"
        >
          {/* Topographic Contour 1 */}
          <path
            d={
              state === 'LISTENING'
                ? `M 0 60 Q 200 ${30 - amplitude * 25} 400 60 T 800 60`
                : state === 'PLANNING'
                ? 'M 0 60 Q 150 20 300 60 T 600 60 T 800 60'
                : state === 'WAITING_FOR_APPROVAL'
                ? 'M 0 60 H 380 M 420 60 H 800' // Broken line representing gate
                : 'M 0 60 Q 200 45 400 60 T 800 60'
            }
            stroke={currentTheme.accent}
            strokeWidth={state === 'WAITING_FOR_APPROVAL' ? '3' : '1.8'}
            strokeOpacity="0.8"
            className="transition-all duration-500"
          />

          {/* Topographic Contour 2 */}
          <path
            d={
              state === 'LISTENING'
                ? `M 0 70 Q 200 ${85 + amplitude * 20} 400 70 T 800 70`
                : state === 'PLANNING'
                ? 'M 0 70 Q 200 95 400 70 T 800 70'
                : 'M 0 70 Q 200 78 400 70 T 800 70'
            }
            stroke={currentTheme.secondary}
            strokeWidth="1.2"
            strokeOpacity="0.5"
            strokeDasharray={state === 'TRANSCRIBING' ? '4,4' : 'none'}
            className="transition-all duration-700"
          />

          {/* Lateral Amber Shear Gate */}
          {state === 'WAITING_FOR_APPROVAL' && (
            <g className="animate-pulse">
              <line x1="400" y1="10" x2="400" y2="110" stroke="#F59E0B" strokeWidth="3" strokeDasharray="4,3" />
              <circle cx="400" cy="60" r="8" fill="#F59E0B" fillOpacity="0.3" stroke="#F59E0B" strokeWidth="2" />
            </g>
          )}

          {/* Vector Flow Particle (Executing) */}
          {state === 'EXECUTING' && (
            <circle cx="400" cy="60" r="4" fill={currentTheme.accent} className="animate-ping" />
          )}
        </svg>

        {/* Dynamic Center Node Indicator */}
        <div
          className="absolute z-10 px-4 py-1.5 rounded-full border backdrop-blur-md text-[11px] font-mono font-semibold transition-all duration-500"
          style={{
            backgroundColor: `${currentTheme.accent}15`,
            borderColor: `${currentTheme.accent}50`,
            color: currentTheme.accent,
            boxShadow: `0 0 20px ${currentTheme.accent}30`,
          }}
        >
          {state === 'WAITING_FOR_APPROVAL' ? 'GATE HALTED' : state}
        </div>
      </div>
    </div>
  );
};

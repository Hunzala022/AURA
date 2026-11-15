import React, { useState } from 'react';
import { DirectionId, ExperimentTab, UnifiedState, SpecialistRole } from './directionTypes';
import { PresenceHome } from './presence/PresenceHome';
import { PresenceChat } from './presence/PresenceChat';
import { PresenceTaskApproval } from './presence/PresenceTaskApproval';
import { AuraPresenceCore } from './presence/AuraPresenceCore';

import { SpatialHome } from './spatial/SpatialHome';
import { SpatialChat } from './spatial/SpatialChat';
import { SpatialTaskApproval } from './spatial/SpatialTaskApproval';
import { SpatialIntelligenceCore } from './spatial/SpatialIntelligenceCore';

import { MinimalHome } from './minimal/MinimalHome';
import { MinimalChat } from './minimal/MinimalChat';
import { MinimalTaskApproval } from './minimal/MinimalTaskApproval';
import { MinimalIntelligenceCore } from './minimal/MinimalIntelligenceCore';

import { useUiStore } from '@/store/uiStore';
import {
  Sparkles,
  Compass,
  Minus,
  Home,
  MessageSquare,
  ShieldAlert,
  Activity,
  ArrowLeft,
  Sliders,
} from 'lucide-react';
import { clsx } from 'clsx';

export const DirectionGallery: React.FC = () => {
  const { setCurrentRoute } = useUiStore();
  const [direction, setDirection] = useState<DirectionId>('presence');
  const [tab, setTab] = useState<ExperimentTab>('home');
  const [simState, setSimState] = useState<UnifiedState>('IDLE');
  const [simSpecialist, setSimSpecialist] = useState<SpecialistRole>('file_os');

  const statesList: UnifiedState[] = [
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

  const specialistsList: SpecialistRole[] = [
    'file_os',
    'browser',
    'research',
    'communication',
    'supervisor',
  ];

  return (
    <div className="flex flex-col min-h-screen bg-slate-950 text-slate-100 antialiased select-none font-sans">
      {/* 1. Global Visual Direction Switcher Bar */}
      <header className="sticky top-0 z-50 bg-slate-950/90 backdrop-blur-xl border-b border-slate-800 px-6 py-3 flex flex-wrap items-center justify-between gap-4">
        <div className="flex items-center gap-4">
          <button
            onClick={() => setCurrentRoute('home')}
            className="flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-slate-900 hover:bg-slate-800 text-slate-300 text-xs font-mono transition-colors border border-slate-800"
          >
            <ArrowLeft className="w-3.5 h-3.5" />
            <span>Return to Main App</span>
          </button>

          <div className="flex items-center gap-2">
            <span className="font-bold text-xs tracking-wider text-slate-200 uppercase font-mono">
              UI-11 VISUAL DIRECTION GALLERY
            </span>
            <span className="text-[10px] font-mono text-cyan-400 bg-cyan-950/60 border border-cyan-500/30 px-2 py-0.5 rounded-full">
              LABORATORY
            </span>
          </div>
        </div>

        {/* Direction Switcher Pill Group */}
        <div className="flex items-center p-1 rounded-2xl bg-slate-900 border border-slate-800">
          <button
            onClick={() => setDirection('presence')}
            className={clsx(
              'flex items-center gap-2 px-3.5 py-1.5 rounded-xl text-xs font-medium transition-all cursor-pointer',
              direction === 'presence'
                ? 'bg-cyan-500/20 text-cyan-300 border border-cyan-500/40 font-bold shadow-sm'
                : 'text-slate-400 hover:text-slate-200'
            )}
          >
            <Sparkles className="w-3.5 h-3.5 text-cyan-400" />
            <span>Direction A: AURA Presence</span>
          </button>

          <button
            onClick={() => setDirection('spatial')}
            className={clsx(
              'flex items-center gap-2 px-3.5 py-1.5 rounded-xl text-xs font-medium transition-all cursor-pointer',
              direction === 'spatial'
                ? 'bg-indigo-500/20 text-indigo-300 border border-indigo-500/40 font-bold shadow-sm'
                : 'text-slate-400 hover:text-slate-200'
            )}
          >
            <Compass className="w-3.5 h-3.5 text-indigo-400" />
            <span>Direction B: Spatial</span>
          </button>

          <button
            onClick={() => setDirection('minimal')}
            className={clsx(
              'flex items-center gap-2 px-3.5 py-1.5 rounded-xl text-xs font-medium transition-all cursor-pointer',
              direction === 'minimal'
                ? 'bg-zinc-100 text-zinc-950 font-bold shadow-sm'
                : 'text-slate-400 hover:text-slate-200'
            )}
          >
            <Minus className="w-3.5 h-3.5" />
            <span>Direction C: Minimal</span>
          </button>
        </div>

        {/* Screen/View Tabs */}
        <div className="flex items-center gap-1 bg-slate-900/60 p-1 rounded-xl border border-slate-800/80 text-xs font-mono">
          <button
            onClick={() => setTab('home')}
            className={clsx(
              'flex items-center gap-1.5 px-3 py-1 rounded-lg transition-colors cursor-pointer',
              tab === 'home'
                ? 'bg-slate-800 text-slate-100 font-semibold'
                : 'text-slate-400 hover:text-slate-200'
            )}
          >
            <Home className="w-3.5 h-3.5" />
            <span>Home</span>
          </button>

          <button
            onClick={() => setTab('chat')}
            className={clsx(
              'flex items-center gap-1.5 px-3 py-1 rounded-lg transition-colors cursor-pointer',
              tab === 'chat'
                ? 'bg-slate-800 text-slate-100 font-semibold'
                : 'text-slate-400 hover:text-slate-200'
            )}
          >
            <MessageSquare className="w-3.5 h-3.5" />
            <span>Chat</span>
          </button>

          <button
            onClick={() => setTab('task_approval')}
            className={clsx(
              'flex items-center gap-1.5 px-3 py-1 rounded-lg transition-colors cursor-pointer',
              tab === 'task_approval'
                ? 'bg-slate-800 text-slate-100 font-semibold'
                : 'text-slate-400 hover:text-slate-200'
            )}
          >
            <ShieldAlert className="w-3.5 h-3.5" />
            <span>Approval</span>
          </button>

          <button
            onClick={() => setTab('core_states')}
            className={clsx(
              'flex items-center gap-1.5 px-3 py-1 rounded-lg transition-colors cursor-pointer',
              tab === 'core_states'
                ? 'bg-slate-800 text-cyan-400 font-semibold'
                : 'text-slate-400 hover:text-slate-200'
            )}
          >
            <Activity className="w-3.5 h-3.5" />
            <span>Core States</span>
          </button>
        </div>
      </header>

      {/* 2. Interactive State Simulator Sub-Bar (When viewing Core States) */}
      {tab === 'core_states' && (
        <div className="bg-slate-900 border-b border-slate-800 px-6 py-2.5 flex flex-wrap items-center justify-between gap-3 text-xs font-mono">
          <div className="flex items-center gap-2">
            <Sliders className="w-3.5 h-3.5 text-cyan-400" />
            <span className="text-slate-400 uppercase font-bold">Simulate Core State:</span>
          </div>

          <div className="flex flex-wrap items-center gap-1.5">
            {statesList.map((st) => (
              <button
                key={st}
                onClick={() => setSimState(st)}
                className={clsx(
                  'px-2.5 py-1 rounded-lg transition-colors text-[11px] cursor-pointer',
                  simState === st
                    ? 'bg-cyan-500 text-slate-950 font-bold shadow-sm'
                    : 'bg-slate-800/80 text-slate-400 hover:text-slate-200'
                )}
              >
                {st}
              </button>
            ))}
          </div>

          <div className="flex items-center gap-1.5 border-l border-slate-800 pl-3">
            <span className="text-slate-500 text-[10px]">ROLE:</span>
            {specialistsList.map((sp) => (
              <button
                key={sp}
                onClick={() => setSimSpecialist(sp)}
                className={clsx(
                  'px-2 py-0.5 rounded text-[10px] cursor-pointer',
                  simSpecialist === sp
                    ? 'bg-indigo-600 text-white font-bold'
                    : 'text-slate-400 hover:text-slate-200'
                )}
              >
                {sp}
              </button>
            ))}
          </div>
        </div>
      )}

      {/* 3. Main Stage Content */}
      <main className="flex-1 p-6 overflow-y-auto">
        {/* Direction A: AURA Presence */}
        {direction === 'presence' && (
          <div>
            {tab === 'home' && (
              <PresenceHome
                onNavigateToChat={() => setTab('chat')}
                onNavigateToApproval={() => setTab('task_approval')}
              />
            )}
            {tab === 'chat' && <PresenceChat />}
            {tab === 'task_approval' && <PresenceTaskApproval />}
            {tab === 'core_states' && (
              <div className="max-w-xl mx-auto py-8">
                <div className="text-center mb-6">
                  <span className="text-xs font-mono text-cyan-400 font-bold uppercase tracking-widest block">
                    DIRECTION A: LIVING PRESENCE SIMULATOR
                  </span>
                  <h3 className="text-lg font-bold text-slate-100">
                    Spatial Living Field & Specialist Loci Trajectory
                  </h3>
                </div>
                <AuraPresenceCore
                  state={simState}
                  activeSpecialist={simSpecialist}
                  amplitude={0.7}
                />
              </div>
            )}
          </div>
        )}

        {/* Direction B: Spatial Intelligence */}
        {direction === 'spatial' && (
          <div>
            {tab === 'home' && (
              <SpatialHome
                onNavigateToChat={() => setTab('chat')}
                onNavigateToApproval={() => setTab('task_approval')}
              />
            )}
            {tab === 'chat' && <SpatialChat />}
            {tab === 'task_approval' && <SpatialTaskApproval />}
            {tab === 'core_states' && (
              <div className="max-w-3xl mx-auto py-8 space-y-6">
                <div className="text-center">
                  <span className="text-xs font-mono text-indigo-400 font-bold uppercase tracking-widest block">
                    DIRECTION B: SPATIAL INTELLIGENCE SIMULATOR
                  </span>
                  <h3 className="text-lg font-bold text-slate-100">
                    Ambient Resonance Horizon & Topographical Flow
                  </h3>
                </div>
                <SpatialIntelligenceCore
                  state={simState}
                  activeSpecialist={simSpecialist}
                  amplitude={0.7}
                />
              </div>
            )}
          </div>
        )}

        {/* Direction C: Minimal Intelligence */}
        {direction === 'minimal' && (
          <div>
            {tab === 'home' && (
              <MinimalHome
                onNavigateToChat={() => setTab('chat')}
                onNavigateToApproval={() => setTab('task_approval')}
              />
            )}
            {tab === 'chat' && <MinimalChat />}
            {tab === 'task_approval' && <MinimalTaskApproval />}
            {tab === 'core_states' && (
              <div className="max-w-xl mx-auto py-12 space-y-6">
                <div className="text-center">
                  <span className="text-xs font-mono text-zinc-400 font-bold uppercase tracking-widest block">
                    DIRECTION C: MINIMAL INTELLIGENCE SIMULATOR
                  </span>
                  <h3 className="text-lg font-bold text-zinc-100">
                    Quiet Competence & Spectral Precision
                  </h3>
                </div>
                <MinimalIntelligenceCore
                  state={simState}
                  activeSpecialist={simSpecialist}
                  amplitude={0.7}
                />
              </div>
            )}
          </div>
        )}
      </main>
    </div>
  );
};

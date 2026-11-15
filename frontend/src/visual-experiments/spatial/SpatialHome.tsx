import React, { useState } from 'react';
import { SpatialIntelligenceCore } from './SpatialIntelligenceCore';
import { UnifiedState, SpecialistRole } from '../directionTypes';
import {
  Mic,
  Paperclip,
  ArrowRight,
  FolderOpen,
  CheckCircle2,
  AlertTriangle,
  Clock,
  Layers,
} from 'lucide-react';

interface SpatialHomeProps {
  onNavigateToChat?: () => void;
  onNavigateToApproval?: () => void;
}

export const SpatialHome: React.FC<SpatialHomeProps> = ({
  onNavigateToChat,
  onNavigateToApproval,
}) => {
  const [coreState, setCoreState] = useState<UnifiedState>('EXECUTING');
  const [specialist] = useState<SpecialistRole>('file_os');
  const [prompt, setPrompt] = useState('');

  return (
    <div className="flex flex-col min-h-[calc(100vh-12rem)] max-w-5xl mx-auto px-4 py-4 space-y-6 text-slate-100 animate-fade-in">
      {/* 1. Ambient Resonance Horizon */}
      <SpatialIntelligenceCore
        state={coreState}
        activeSpecialist={specialist}
      />

      {/* 2. Hero: The Active Work Canvas (Task is the Center of Gravity) */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
        {/* Main Contextual Canvas (2 cols) */}
        <div className="lg:col-span-2 p-6 rounded-3xl bg-slate-900/50 border border-slate-800/80 backdrop-blur-xl shadow-xl space-y-4">
          <div className="flex items-center justify-between pb-3 border-b border-slate-800">
            <div className="flex items-center gap-2.5">
              <div className="w-8 h-8 rounded-xl bg-sky-500/10 border border-sky-500/30 text-sky-400 flex items-center justify-center">
                <FolderOpen className="w-4 h-4" />
              </div>
              <div>
                <span className="text-[10px] font-mono text-sky-400 font-bold uppercase tracking-wider block">
                  ACTIVE WORKSPACE STREAM
                </span>
                <h3 className="text-sm font-bold text-slate-100">
                  Organizing Downloads into Quarterly Archives
                </h3>
              </div>
            </div>
            <span className="text-xs font-mono text-slate-400">Step 2 of 3</span>
          </div>

          {/* Contextual Flow Roadmap */}
          <div className="grid grid-cols-3 gap-3">
            <div className="p-3.5 rounded-2xl bg-slate-950/60 border border-slate-800 space-y-1">
              <span className="text-[10px] font-mono text-emerald-400 flex items-center gap-1">
                <CheckCircle2 className="w-3 h-3" /> Step 1: Scanned
              </span>
              <p className="text-xs text-slate-300">12 unorganized files located</p>
            </div>

            <div className="p-3.5 rounded-2xl bg-sky-950/40 border border-sky-500/40 space-y-1 ring-1 ring-sky-500/20">
              <span className="text-[10px] font-mono text-sky-400 flex items-center gap-1 font-bold">
                <Clock className="w-3 h-3 animate-spin" /> Step 2: Sorting
              </span>
              <p className="text-xs text-slate-200">Creating 2026/Q1 & moving</p>
            </div>

            <div className="p-3.5 rounded-2xl bg-slate-950/40 border border-slate-800/60 space-y-1 opacity-60">
              <span className="text-[10px] font-mono text-slate-500">Step 3: Verification</span>
              <p className="text-xs text-slate-400">NTFS hash audit pending</p>
            </div>
          </div>

          {/* High-Risk Gate Interrupt Banner if Approval State */}
          {coreState === 'WAITING_FOR_APPROVAL' ? (
            <div
              onClick={onNavigateToApproval}
              className="p-4 rounded-2xl bg-amber-950/40 border border-amber-500/50 flex items-center justify-between cursor-pointer hover:bg-amber-950/60 transition-all shadow-lg"
            >
              <div className="flex items-center gap-3">
                <AlertTriangle className="w-5 h-5 text-amber-400 shrink-0" />
                <div className="space-y-0.5">
                  <span className="text-[10px] font-mono font-bold text-amber-400 uppercase">
                    AUTHORIZATION GATE INTERRUPTED
                  </span>
                  <p className="text-xs text-slate-200">
                    Delete File: <code className="text-amber-200 font-mono">old_database_backup_2025.zip</code>
                  </p>
                </div>
              </div>
              <button className="px-3 py-1.5 rounded-xl bg-amber-500 text-slate-950 font-mono font-bold text-xs">
                DECIDE →
              </button>
            </div>
          ) : (
            <div className="flex items-center justify-between pt-2 text-xs text-slate-400 font-mono">
              <span>Target: C:\Users\User\Downloads</span>
              <button
                onClick={onNavigateToChat}
                className="text-sky-400 hover:text-sky-300 flex items-center gap-1 transition-colors"
              >
                Inspect Full Journey <ArrowRight className="w-3.5 h-3.5" />
              </button>
            </div>
          )}
        </div>

        {/* Ambient Telemetry Column (1 col) */}
        <div className="p-6 rounded-3xl bg-slate-900/40 border border-slate-800/80 backdrop-blur-xl flex flex-col justify-between space-y-4">
          <div className="space-y-3">
            <div className="flex items-center gap-2 text-xs font-mono font-bold text-slate-300">
              <Layers className="w-4 h-4 text-indigo-400" />
              <span>SPATIAL CONTEXT</span>
            </div>

            <div className="space-y-2 text-xs font-mono">
              <div className="p-2.5 rounded-xl bg-slate-950/70 border border-slate-800/80">
                <span className="text-[10px] text-slate-500 block">EXECUTION SANDBOX</span>
                <span className="text-emerald-400 font-semibold">Local Python Process</span>
              </div>

              <div className="p-2.5 rounded-xl bg-slate-950/70 border border-slate-800/80">
                <span className="text-[10px] text-slate-500 block">MODEL REASONING</span>
                <span className="text-indigo-300">Qwen3.5-4B (28.4 tok/s)</span>
              </div>

              <div className="p-2.5 rounded-xl bg-slate-950/70 border border-slate-800/80">
                <span className="text-[10px] text-slate-500 block">AIRGAP BOUNDARY</span>
                <span className="text-slate-300">Zero Cloud Network Outbound</span>
              </div>
            </div>
          </div>

          <div className="p-3 rounded-2xl bg-indigo-950/20 border border-indigo-500/20 text-[11px] text-slate-400 space-y-1">
            <span className="text-indigo-400 font-bold block font-mono">ROMAN URDU READY</span>
            <p className="text-[11px] leading-relaxed">
              "Downloads check kro aur recent files organize krdo" jaisi natural awaaz samajhta hai.
            </p>
          </div>
        </div>
      </div>

      {/* 3. Fluid Integrated Input Stream */}
      <div className="max-w-3xl mx-auto w-full">
        <form
          onSubmit={(e) => {
            e.preventDefault();
            if (prompt.trim() && onNavigateToChat) onNavigateToChat();
          }}
          className="flex items-center bg-slate-900/80 border border-slate-700/80 rounded-2xl p-2.5 shadow-xl backdrop-blur-md focus-within:border-sky-500 focus-within:ring-2 focus-within:ring-sky-500/20 transition-all"
        >
          <button type="button" className="p-2 text-slate-400 hover:text-slate-200 transition-colors">
            <Paperclip className="w-4 h-4" />
          </button>
          <input
            type="text"
            value={prompt}
            onChange={(e) => setPrompt(e.target.value)}
            placeholder="Type your direction in Roman Urdu or English..."
            className="flex-1 bg-transparent px-3 py-1.5 text-sm text-slate-100 placeholder-slate-500 focus:outline-none"
          />
          <button
            type="button"
            onClick={() => setCoreState(coreState === 'LISTENING' ? 'IDLE' : 'LISTENING')}
            className={`p-2 rounded-xl transition-colors mr-1.5 ${
              coreState === 'LISTENING'
                ? 'bg-emerald-500 text-slate-950 font-bold animate-pulse'
                : 'text-slate-400 hover:text-slate-200 hover:bg-slate-800'
            }`}
          >
            <Mic className="w-4 h-4" />
          </button>
          <button
            type="submit"
            className="px-4 py-2 rounded-xl bg-sky-600 hover:bg-sky-500 text-white font-mono font-bold text-xs tracking-wider transition-colors"
          >
            DISPATCH →
          </button>
        </form>
      </div>
    </div>
  );
};

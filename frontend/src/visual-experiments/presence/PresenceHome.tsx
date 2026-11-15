import React, { useState } from 'react';
import { AuraPresenceCore } from './AuraPresenceCore';
import { UnifiedState, SpecialistRole } from '../directionTypes';
import {
  Mic,
  Paperclip,
  ArrowRight,
  ShieldCheck,
  Clock,
  Sparkles,
  ChevronDown,
  ChevronUp,
  Cpu,
  AlertTriangle,
} from 'lucide-react';

interface PresenceHomeProps {
  onNavigateToChat?: () => void;
  onNavigateToApproval?: () => void;
}

export const PresenceHome: React.FC<PresenceHomeProps> = ({
  onNavigateToChat,
  onNavigateToApproval,
}) => {
  const [coreState, setCoreState] = useState<UnifiedState>('EXECUTING');
  const [specialist] = useState<SpecialistRole>('file_os');
  const [prompt, setPrompt] = useState('');
  const [isDiagnosticsOpen, setIsDiagnosticsOpen] = useState(false);

  return (
    <div className="flex flex-col items-center justify-between min-h-[calc(100vh-12rem)] max-w-4xl mx-auto px-4 py-6 space-y-6 animate-fade-in text-slate-100">
      {/* 1. Header Minimal Horizon */}
      <div className="w-full flex items-center justify-between text-xs text-slate-400 pb-2 border-b border-slate-800/80">
        <div className="flex items-center gap-2">
          <span className="font-mono tracking-wider text-slate-300 font-semibold">A.U.R.A. PRESENCE</span>
          <span className="text-[10px] bg-slate-800/90 text-cyan-400 px-2 py-0.5 rounded-full border border-cyan-500/30">
            AIR-GAPPED LOCAL
          </span>
        </div>
        <div className="flex items-center gap-4 text-[11px] font-mono">
          <span className="flex items-center gap-1.5 text-emerald-400">
            <span className="w-2 h-2 rounded-full bg-emerald-400 animate-pulse" />
            Control Plane Ready
          </span>
          <span className="text-slate-500">•</span>
          <span className="text-slate-400">Qwen3.5-4B (Q8_0)</span>
        </div>
      </div>

      {/* 2. Primary Hero: AURA Presence Living Field */}
      <div className="flex flex-col items-center justify-center py-2">
        <AuraPresenceCore
          state={coreState}
          activeSpecialist={specialist}
          amplitude={0.6}
        />
      </div>

      {/* 3. Secondary Focus: Active Execution Locus or Urgent Attention */}
      <div className="w-full max-w-2xl">
        {coreState === 'WAITING_FOR_APPROVAL' ? (
          <div
            onClick={onNavigateToApproval}
            className="p-4 rounded-2xl bg-amber-950/40 border border-amber-500/40 flex items-center justify-between cursor-pointer hover:bg-amber-950/60 transition-all shadow-lg group"
          >
            <div className="flex items-center gap-3">
              <div className="p-2.5 rounded-xl bg-amber-500/10 border border-amber-500/30 text-amber-400">
                <AlertTriangle className="w-5 h-5" />
              </div>
              <div>
                <p className="text-xs font-semibold text-amber-300 font-mono tracking-wide">
                  HIGH-RISK ACTION INTERRUPTED
                </p>
                <p className="text-sm font-medium text-slate-200">
                  Delete File: <span className="font-mono text-xs text-amber-200">old_database_backup_2025.zip</span>
                </p>
              </div>
            </div>
            <button
              onClick={onNavigateToApproval}
              className="px-3.5 py-1.5 rounded-lg bg-amber-500 text-slate-950 text-xs font-bold font-mono tracking-wider hover:bg-amber-400 transition-colors"
            >
              REVIEW NOW →
            </button>
          </div>
        ) : (
          <div className="p-4 rounded-2xl bg-slate-900/60 border border-slate-800 flex items-center justify-between backdrop-blur-md shadow-sm">
            <div className="flex items-center gap-3">
              <div className="p-2 rounded-lg bg-cyan-500/10 text-cyan-400 border border-cyan-500/20">
                <Clock className="w-4 h-4 animate-spin" />
              </div>
              <div className="space-y-0.5">
                <div className="flex items-center gap-2">
                  <span className="text-[10px] font-mono font-semibold uppercase text-cyan-400">
                    Active Journey • Step 2 of 3
                  </span>
                  <span className="text-[10px] text-slate-500 font-mono">Elapsed: 1m 14s</span>
                </div>
                <p className="text-xs font-medium text-slate-200">
                  Organizing Downloads into quarterly directories: <span className="font-mono text-[11px] text-slate-400">create_directories</span>
                </p>
              </div>
            </div>
            <button
              onClick={onNavigateToChat}
              className="text-xs font-mono text-cyan-400 hover:text-cyan-300 transition-colors flex items-center gap-1"
            >
              Open Journey <ArrowRight className="w-3.5 h-3.5" />
            </button>
          </div>
        )}
      </div>

      {/* 4. Natural Multilingual Command Input Bar */}
      <div className="w-full max-w-2xl space-y-2">
        <form
          onSubmit={(e) => {
            e.preventDefault();
            if (prompt.trim() && onNavigateToChat) onNavigateToChat();
          }}
          className="relative flex items-center bg-slate-900/90 border border-slate-700/80 rounded-2xl p-2 shadow-xl focus-within:border-cyan-500/70 focus-within:ring-2 focus-within:ring-cyan-500/20 transition-all"
        >
          <button
            type="button"
            className="p-2 text-slate-400 hover:text-slate-200 hover:bg-slate-800 rounded-xl transition-colors"
            title="Attach local file"
          >
            <Paperclip className="w-4 h-4" />
          </button>

          <input
            type="text"
            value={prompt}
            onChange={(e) => setPrompt(e.target.value)}
            placeholder="Ask A.U.R.A. anything in English or Roman Urdu (e.g. 'Downloads folder check kro')..."
            className="flex-1 bg-transparent px-3 py-2 text-sm text-slate-100 placeholder-slate-500 focus:outline-none"
          />

          <button
            type="button"
            onClick={() => setCoreState(coreState === 'LISTENING' ? 'IDLE' : 'LISTENING')}
            className={`p-2 rounded-xl transition-colors mr-1.5 ${
              coreState === 'LISTENING'
                ? 'bg-emerald-500 text-slate-950 font-bold animate-pulse'
                : 'text-slate-400 hover:text-slate-200 hover:bg-slate-800'
            }`}
            title="Push to talk"
          >
            <Mic className="w-4 h-4" />
          </button>

          <button
            type="submit"
            className="px-3.5 py-2 rounded-xl bg-cyan-600 hover:bg-cyan-500 text-white text-xs font-bold font-mono tracking-wider flex items-center gap-1.5 transition-colors shadow-sm"
          >
            EXECUTE <ArrowRight className="w-3.5 h-3.5" />
          </button>
        </form>

        <div className="flex items-center justify-between px-2 text-[11px] text-slate-400 font-mono">
          <span>Auto-detects: English • Roman Urdu</span>
          <span>Zero cloud audio streaming • Host local only</span>
        </div>
      </div>

      {/* 5. Tertiary Horizon: 3 Quiet Status Chips */}
      <div className="w-full max-w-2xl pt-2">
        <div className="grid grid-cols-3 gap-3">
          <div className="p-3 rounded-xl bg-slate-900/40 border border-slate-800/80 flex items-center gap-2.5">
            <ShieldCheck className="w-4 h-4 text-emerald-400 shrink-0" />
            <div className="truncate">
              <span className="text-[10px] font-mono text-slate-500 uppercase block">Host System</span>
              <span className="text-xs font-semibold text-slate-200">Healthy & Air-gapped</span>
            </div>
          </div>

          <div className="p-3 rounded-xl bg-slate-900/40 border border-slate-800/80 flex items-center gap-2.5">
            <Clock className="w-4 h-4 text-cyan-400 shrink-0" />
            <div className="truncate">
              <span className="text-[10px] font-mono text-slate-500 uppercase block">Work Progression</span>
              <span className="text-xs font-semibold text-slate-200">1 In-Flight Task</span>
            </div>
          </div>

          <div className="p-3 rounded-xl bg-slate-900/40 border border-slate-800/80 flex items-center gap-2.5">
            <Sparkles className="w-4 h-4 text-purple-400 shrink-0" />
            <div className="truncate">
              <span className="text-[10px] font-mono text-slate-500 uppercase block">Local Privacy</span>
              <span className="text-xs font-semibold text-slate-200">100% On-Device AI</span>
            </div>
          </div>
        </div>

        {/* Collapsible Power Diagnostics Link */}
        <div className="mt-3 flex justify-center">
          <button
            onClick={() => setIsDiagnosticsOpen(!isDiagnosticsOpen)}
            className="text-[11px] font-mono text-slate-500 hover:text-slate-300 flex items-center gap-1 transition-colors"
          >
            <Cpu className="w-3.5 h-3.5" />
            {isDiagnosticsOpen ? 'Hide Host Hardware Diagnostics' : 'Show Host Hardware Diagnostics'}
            {isDiagnosticsOpen ? <ChevronUp className="w-3 h-3" /> : <ChevronDown className="w-3 h-3" />}
          </button>
        </div>

        {isDiagnosticsOpen && (
          <div className="mt-3 p-4 rounded-xl bg-slate-950 border border-slate-800 grid grid-cols-4 gap-4 text-xs font-mono animate-fade-in">
            <div>
              <span className="text-slate-500 text-[10px] block">CPU UTILIZATION</span>
              <span className="text-slate-200 font-bold">18.4%</span>
            </div>
            <div>
              <span className="text-slate-500 text-[10px] block">RAM CONSUMED</span>
              <span className="text-slate-200 font-bold">8.2 / 16.0 GB</span>
            </div>
            <div>
              <span className="text-slate-500 text-[10px] block">VRAM ALLOCATED</span>
              <span className="text-slate-200 font-bold">5.1 / 8.0 GB</span>
            </div>
            <div>
              <span className="text-slate-500 text-[10px] block">LOCAL TOKENS/SEC</span>
              <span className="text-emerald-400 font-bold">28.4 tok/s</span>
            </div>
          </div>
        )}
      </div>
    </div>
  );
};

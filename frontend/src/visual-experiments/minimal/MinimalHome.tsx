import React, { useState } from 'react';
import { MinimalIntelligenceCore } from './MinimalIntelligenceCore';
import { UnifiedState, SpecialistRole } from '../directionTypes';
import {
  Mic,
  Paperclip,
  ArrowRight,
  Clock,
  AlertTriangle,
} from 'lucide-react';

interface MinimalHomeProps {
  onNavigateToChat?: () => void;
  onNavigateToApproval?: () => void;
}

export const MinimalHome: React.FC<MinimalHomeProps> = ({
  onNavigateToChat,
  onNavigateToApproval,
}) => {
  const [coreState, setCoreState] = useState<UnifiedState>('EXECUTING');
  const [specialist] = useState<SpecialistRole>('file_os');
  const [prompt, setPrompt] = useState('');

  return (
    <div className="flex flex-col justify-between min-h-[calc(100vh-12rem)] max-w-3xl mx-auto px-4 py-8 space-y-8 text-zinc-100 animate-fade-in font-sans">
      {/* 1. Header Minimal Typographic Line */}
      <div className="flex items-center justify-between pb-4 border-b border-zinc-800/80 text-xs text-zinc-400">
        <div className="flex items-center gap-2">
          <span className="font-semibold tracking-tight text-zinc-100">A.U.R.A.</span>
          <span className="text-zinc-600">/</span>
          <span className="text-zinc-400">Local Intelligence</span>
        </div>
        <div className="flex items-center gap-3 text-[11px] font-mono">
          <span className="text-zinc-400">Air-gapped</span>
          <span className="text-zinc-600">•</span>
          <span className="text-emerald-400">Host Ready</span>
        </div>
      </div>

      {/* 2. Hero Typographic Greeting & Precision Indicator */}
      <div className="space-y-6 text-center">
        <div className="space-y-2">
          <h1 className="text-2xl sm:text-3xl font-semibold text-zinc-100 tracking-tight">
            How can A.U.R.A. assist your workstation?
          </h1>
          <p className="text-xs text-zinc-400 max-w-md mx-auto leading-relaxed">
            Local reasoning over files, research, and actions under deterministic execution policies.
          </p>
        </div>

        {/* Minimal Spectral Precision Indicator */}
        <MinimalIntelligenceCore
          state={coreState}
          activeSpecialist={specialist}
        />
      </div>

      {/* 3. Active Task / Attention Requirement */}
      <div className="max-w-xl mx-auto w-full">
        {coreState === 'WAITING_FOR_APPROVAL' ? (
          <div
            onClick={onNavigateToApproval}
            className="p-4 rounded-xl bg-amber-500/5 border border-amber-500/30 flex items-center justify-between cursor-pointer hover:bg-amber-500/10 transition-all"
          >
            <div className="flex items-center gap-3">
              <AlertTriangle className="w-4 h-4 text-amber-400 shrink-0" />
              <div>
                <span className="text-[10px] font-mono font-bold text-amber-400 uppercase tracking-wider block">
                  Action Requires Authorization
                </span>
                <p className="text-xs text-zinc-200">
                  Delete File: <code className="font-mono text-zinc-300">old_database_backup_2025.zip</code>
                </p>
              </div>
            </div>
            <button className="text-xs font-semibold text-amber-400 hover:text-amber-300 transition-colors">
              Review →
            </button>
          </div>
        ) : (
          <div className="p-4 rounded-xl bg-zinc-900/60 border border-zinc-800 flex items-center justify-between">
            <div className="flex items-center gap-3">
              <Clock className="w-4 h-4 text-zinc-400 animate-spin shrink-0" />
              <div className="space-y-0.5">
                <span className="text-[10px] font-mono text-zinc-400 uppercase block">Active Task</span>
                <p className="text-xs text-zinc-200">
                  Organizing Downloads into quarterly directories (Step 2 of 3)
                </p>
              </div>
            </div>
            <button
              onClick={onNavigateToChat}
              className="text-xs text-zinc-400 hover:text-zinc-200 flex items-center gap-1 transition-colors"
            >
              Details <ArrowRight className="w-3.5 h-3.5" />
            </button>
          </div>
        )}
      </div>

      {/* 4. Minimalist Command Input Bar */}
      <div className="max-w-xl mx-auto w-full space-y-2">
        <form
          onSubmit={(e) => {
            e.preventDefault();
            if (prompt.trim() && onNavigateToChat) onNavigateToChat();
          }}
          className="flex items-center bg-zinc-900/90 border border-zinc-700/80 rounded-xl p-1.5 shadow-sm focus-within:border-zinc-500 transition-all"
        >
          <button type="button" className="p-2 text-zinc-400 hover:text-zinc-200 transition-colors">
            <Paperclip className="w-4 h-4" />
          </button>
          <input
            type="text"
            value={prompt}
            onChange={(e) => setPrompt(e.target.value)}
            placeholder="Type in English or Roman Urdu (e.g. 'Downloads folder check kro')..."
            className="flex-1 bg-transparent px-2.5 py-1 text-sm text-zinc-100 placeholder-zinc-500 focus:outline-none"
          />
          <button
            type="button"
            onClick={() => setCoreState(coreState === 'LISTENING' ? 'IDLE' : 'LISTENING')}
            className={`p-2 rounded-lg transition-colors mr-1 ${
              coreState === 'LISTENING' ? 'text-emerald-400 bg-emerald-500/10' : 'text-zinc-400 hover:text-zinc-200'
            }`}
          >
            <Mic className="w-4 h-4" />
          </button>
          <button
            type="submit"
            className="px-3.5 py-1.5 bg-zinc-100 hover:bg-white text-zinc-950 rounded-lg text-xs font-semibold tracking-tight transition-colors"
          >
            Run
          </button>
        </form>

        <div className="flex items-center justify-between px-1 text-[11px] text-zinc-400">
          <span>Accepts Roman Urdu & English naturally</span>
          <span>Zero telemetry</span>
        </div>
      </div>

      {/* 5. Minimal Editorial Footnote */}
      <div className="pt-4 border-t border-zinc-900 flex items-center justify-between text-xs text-zinc-400 font-mono">
        <span>Host: Windows 11</span>
        <span>Local Model: Qwen3.5-4B</span>
        <span>Status: All Subsystems Verified</span>
      </div>
    </div>
  );
};

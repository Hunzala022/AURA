import React, { useState } from 'react';
import {
  CheckCircle2,
  Clock,
  Send,
  Paperclip,
  Mic,
  AlertTriangle,
  Layers,
  ChevronDown,
  ChevronUp,
} from 'lucide-react';

export const SpatialChat: React.FC = () => {
  const [showMeta, setShowMeta] = useState(false);
  const [decision, setDecision] = useState<'pending' | 'approved' | 'denied'>('pending');

  return (
    <div className="flex flex-col h-[calc(100vh-10rem)] max-w-4xl mx-auto px-4 py-4 space-y-4 text-slate-100">
      {/* Horizon Context Bar */}
      <div className="flex items-center justify-between pb-3 border-b border-white/10 text-xs">
        <div className="flex items-center gap-2">
          <Layers className="w-4 h-4 text-sky-400" />
          <span className="font-mono font-bold text-slate-200">SPATIAL CONVERSATION HORIZON</span>
          <span className="text-[10px] bg-sky-950 text-sky-400 px-2 py-0.5 rounded-full border border-sky-500/30">
            AMBIENT FLOW
          </span>
        </div>
        <span className="text-[11px] font-mono text-slate-400">NTFS Volume • Qwen3.5 Local</span>
      </div>

      {/* Stream Canvas */}
      <div className="flex-1 overflow-y-auto space-y-5 pr-2">
        {/* User Prompt */}
        <div className="flex justify-end">
          <div className="max-w-lg p-4 rounded-3xl rounded-tr-md bg-gradient-to-r from-slate-900 to-indigo-950/80 border border-indigo-500/30 shadow-lg space-y-1">
            <p className="text-sm text-slate-100 leading-relaxed">
              Downloads folder scan karo, puraane database backup archive ko erase krdo aur report generate krdo.
            </p>
            <div className="flex items-center justify-end gap-2 text-[10px] font-mono text-indigo-300">
              <span>Bilingual Roman Urdu</span>
              <span>•</span>
              <span>10:43 AM</span>
            </div>
          </div>
        </div>

        {/* A.U.R.A. Spatial Stream Response */}
        <div className="space-y-4">
          <div className="flex items-center gap-2">
            <span className="w-2.5 h-2.5 rounded-full bg-sky-400 animate-pulse" />
            <span className="text-xs font-mono font-bold text-sky-400 uppercase tracking-wider">A.U.R.A. Agent Stream</span>
            <span className="text-[10px] font-mono text-slate-500">10:43 AM</span>
          </div>

          <div className="pl-5 space-y-3">
            <p className="text-sm text-slate-200 leading-relaxed">
              Task ko samajh liya gaya hai. Downloads directory ko analyze krte hue 12 files identify hui hain aur execution pipeline shuru ki ja rahi hai.
            </p>

            {/* Spatial Flow Cards */}
            <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
              <div className="p-3.5 rounded-2xl bg-slate-900/60 border border-slate-800 space-y-1">
                <span className="text-[10px] font-mono text-emerald-400 flex items-center gap-1">
                  <CheckCircle2 className="w-3.5 h-3.5" /> Scanned NTFS Tree
                </span>
                <p className="text-xs text-slate-300">12 items verified. 2.44 GB storage occupied.</p>
              </div>

              <div className="p-3.5 rounded-2xl bg-slate-900/60 border border-slate-800 space-y-1">
                <span className="text-[10px] font-mono text-sky-400 flex items-center gap-1 font-semibold">
                  <Clock className="w-3.5 h-3.5 animate-spin" /> Batch Reorganizing
                </span>
                <p className="text-xs text-slate-300">Quarterly folders structured under 2026/Q1.</p>
              </div>
            </div>

            {/* Embedded Spatial High-Risk Decision Gate */}
            {decision === 'pending' ? (
              <div className="p-5 rounded-3xl bg-gradient-to-r from-amber-950/40 via-slate-900/70 to-slate-950 border border-amber-500/50 shadow-xl space-y-3">
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-2">
                    <AlertTriangle className="w-4 h-4 text-amber-400" />
                    <span className="text-xs font-mono font-bold text-amber-400 uppercase tracking-wider">
                      DECISION GATE: DESTRUCTIVE ACTION
                    </span>
                  </div>
                  <span className="text-[10px] font-mono bg-amber-500/20 text-amber-300 px-2 py-0.5 rounded border border-amber-500/30">
                    RECYCLE BIN BYPASS
                  </span>
                </div>

                <div className="space-y-1">
                  <p className="text-sm font-bold text-slate-100">
                    A.U.R.A. will delete <span className="font-mono text-xs text-amber-200">old_database_backup_2025.zip</span>
                  </p>
                  <p className="text-xs text-slate-300">
                    File Location: <code className="text-xs font-mono text-slate-200">C:\Users\User\Downloads\old_database_backup_2025.zip</code>
                  </p>
                  <p className="text-xs text-amber-300 font-medium">
                    Permanent action. 2.44 GB space will be reclaimed immediately.
                  </p>
                </div>

                {/* Technical Drawer */}
                <div>
                  <button
                    onClick={() => setShowMeta(!showMeta)}
                    className="text-[11px] font-mono text-slate-400 hover:text-slate-200 flex items-center gap-1"
                  >
                    {showMeta ? <ChevronUp className="w-3 h-3" /> : <ChevronDown className="w-3 h-3" />}
                    {showMeta ? 'Hide Policy Blueprint' : 'Show Deterministic Policy Blueprint'}
                  </button>
                  {showMeta && (
                    <div className="mt-2 p-3 rounded-xl bg-slate-950 border border-slate-800 text-[11px] font-mono text-slate-400 space-y-1">
                      <div>Policy Rule: <span className="text-slate-200">HARD_CONFIRMATION_REQUIRED_ON_DELETE</span></div>
                      <div>Specialist: <span className="text-sky-400">File & OS Specialist</span></div>
                    </div>
                  )}
                </div>

                {/* Actions */}
                <div className="flex items-center gap-3 pt-1">
                  <button
                    onClick={() => setDecision('approved')}
                    className="px-4 py-2 rounded-xl bg-amber-500 hover:bg-amber-400 text-slate-950 font-mono font-bold text-xs tracking-wider transition-colors shadow-md"
                  >
                    CONFIRM & EXECUTE
                  </button>
                  <button
                    onClick={() => setDecision('denied')}
                    className="px-4 py-2 rounded-xl bg-slate-800 hover:bg-slate-700 text-slate-300 font-mono text-xs tracking-wider transition-colors"
                  >
                    DENY ACTION
                  </button>
                </div>
              </div>
            ) : decision === 'approved' ? (
              <div className="p-3.5 rounded-2xl bg-emerald-950/30 border border-emerald-500/30 text-xs font-mono text-emerald-400 flex items-center gap-2">
                <CheckCircle2 className="w-4 h-4" />
                <span>Authorized. Database backup erased cleanly and verified on NTFS volume.</span>
              </div>
            ) : (
              <div className="p-3.5 rounded-2xl bg-slate-900 border border-slate-800 text-xs font-mono text-slate-400">
                Action denied. Archive untouched.
              </div>
            )}
          </div>
        </div>
      </div>

      {/* Multimodal Input */}
      <div className="pt-2">
        <div className="flex items-center bg-slate-900/80 border border-slate-800 rounded-2xl p-2.5 shadow-lg backdrop-blur-md">
          <button className="p-2 text-slate-400 hover:text-slate-200 transition-colors">
            <Paperclip className="w-4 h-4" />
          </button>
          <input
            type="text"
            placeholder="Direct A.U.R.A. in Roman Urdu or English..."
            className="flex-1 bg-transparent px-3 py-1 text-sm text-slate-100 placeholder-slate-500 focus:outline-none"
          />
          <button className="p-2 text-slate-400 hover:text-slate-200 transition-colors mr-1">
            <Mic className="w-4 h-4" />
          </button>
          <button className="p-2.5 bg-sky-600 hover:bg-sky-500 text-white rounded-xl transition-colors">
            <Send className="w-4 h-4" />
          </button>
        </div>
      </div>
    </div>
  );
};

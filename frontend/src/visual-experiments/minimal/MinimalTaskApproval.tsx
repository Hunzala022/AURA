import React, { useState } from 'react';
import { SAMPLE_JOURNEY_STEPS } from '../directionTypes';
import {
  AlertTriangle,
  ChevronDown,
  ChevronUp,
} from 'lucide-react';

export const MinimalTaskApproval: React.FC = () => {
  const [showTech, setShowTech] = useState(false);
  const [decision, setDecision] = useState<'pending' | 'approved' | 'denied'>('pending');

  return (
    <div className="max-w-2xl mx-auto px-4 py-6 space-y-8 text-zinc-100 font-sans animate-fade-in">
      {/* Header */}
      <div className="flex items-center justify-between pb-4 border-b border-zinc-800 text-xs text-zinc-400">
        <div>
          <h2 className="text-sm font-semibold text-zinc-100">Tasks & Decisions</h2>
          <p className="text-xs text-zinc-400 mt-0.5">Verified execution history and explicit authorization gates</p>
        </div>
        <span className="font-mono text-[11px] text-zinc-400">DIRECTION C: MINIMAL</span>
      </div>

      {/* 1. Decisive Human Approval Card */}
      <div className="p-5 rounded-xl bg-zinc-900 border border-zinc-800 space-y-4">
        <div className="flex items-start justify-between">
          <div className="space-y-1">
            <span className="text-[10px] font-mono font-bold uppercase tracking-wider text-amber-400 block">
              Authorization Required
            </span>
            <h3 className="text-base font-semibold text-zinc-100">
              Delete <code className="font-mono text-zinc-200">old_database_backup_2025.zip</code>
            </h3>
          </div>
          <span className="text-[11px] font-mono text-zinc-400 bg-zinc-800 px-2 py-0.5 rounded">
            2.44 GB
          </span>
        </div>

        <div className="space-y-2 text-xs text-zinc-300 leading-relaxed">
          <p>
            A.U.R.A. will permanently delete this archive from your local disk to reclaim storage space.
          </p>
          <div className="p-3 rounded-lg bg-amber-500/10 border border-amber-500/20 text-amber-300 text-xs flex items-center gap-2">
            <AlertTriangle className="w-4 h-4 shrink-0" />
            <span>This action cannot be undone. The file will bypass the Windows Recycle Bin.</span>
          </div>
        </div>

        {/* Technical Drawer */}
        <div className="pt-1">
          <button
            onClick={() => setShowTech(!showTech)}
            className="text-[11px] text-zinc-400 hover:text-zinc-200 flex items-center gap-1 font-mono transition-colors"
          >
            {showTech ? <ChevronUp className="w-3 h-3" /> : <ChevronDown className="w-3 h-3" />}
            {showTech ? 'Hide technical specifications' : 'Show technical specifications'}
          </button>

          {showTech && (
            <div className="mt-3 p-3.5 rounded-lg bg-zinc-950 border border-zinc-800 text-[11px] font-mono text-zinc-400 space-y-1 animate-fade-in">
              <div>Path: C:\Users\User\Downloads\old_database_backup_2025.zip</div>
              <div>Authority: Deterministic Python Subprocess Sandbox</div>
              <div>Risk Tier: High • Irreversible</div>
            </div>
          )}
        </div>

        {/* Buttons */}
        <div className="flex items-center justify-between pt-3 border-t border-zinc-800">
          <span className="text-[11px] text-zinc-400">
            {decision === 'pending'
              ? 'Awaiting your confirmation'
              : decision === 'approved'
              ? 'Status: Deletion Authorized'
              : 'Status: Deletion Cancelled'}
          </span>
          <div className="flex items-center gap-3">
            <button
              onClick={() => setDecision('denied')}
              className="px-4 py-2 rounded-lg bg-zinc-800 hover:bg-zinc-700 text-zinc-300 text-xs transition-colors"
            >
              Cancel
            </button>
            <button
              onClick={() => setDecision('approved')}
              className="px-5 py-2 rounded-lg bg-zinc-100 hover:bg-white text-zinc-950 text-xs font-semibold tracking-tight transition-colors shadow-sm"
            >
              Authorize Deletion
            </button>
          </div>
        </div>
      </div>

      {/* 2. Typographic Verified Journey Ledger */}
      <div className="space-y-3">
        <div className="flex items-center justify-between text-xs text-zinc-400">
          <span className="font-semibold uppercase tracking-wider text-zinc-300 text-[10px]">
            Verified Execution Journey: Downloads Organization
          </span>
          <span className="font-mono text-emerald-400 text-[11px]">All 5 phases verified</span>
        </div>

        <div className="p-4 rounded-xl bg-zinc-900/60 border border-zinc-800 divide-y divide-zinc-800/80">
          {SAMPLE_JOURNEY_STEPS.map((step, idx) => (
            <div key={idx} className="py-2.5 first:pt-0 last:pb-0 flex items-start justify-between text-xs font-mono">
              <div className="space-y-0.5">
                <div className="flex items-center gap-2">
                  <span className="text-emerald-400">✓</span>
                  <span className="text-zinc-500 font-semibold">{step.phase}</span>
                  <span className="text-zinc-200 font-sans font-medium">{step.label}</span>
                </div>
                <p className="text-[11px] text-zinc-400 font-sans pl-5">{step.detail}</p>
                {step.evidence && (
                  <p className="text-[10px] text-emerald-400 font-mono pl-5">Proof: {step.evidence}</p>
                )}
              </div>
              <span className="text-[10px] text-zinc-500">{step.timestamp}</span>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
};

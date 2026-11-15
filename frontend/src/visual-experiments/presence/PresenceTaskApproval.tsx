import React, { useState } from 'react';
import { SAMPLE_JOURNEY_STEPS, SAMPLE_APPROVAL_PAYLOAD } from '../directionTypes';
import {
  CheckCircle2,
  AlertTriangle,
  ChevronDown,
  ChevronUp,
} from 'lucide-react';

export const PresenceTaskApproval: React.FC = () => {
  const [showTech, setShowTech] = useState(false);
  const [decision, setDecision] = useState<'pending' | 'approved' | 'denied'>('pending');

  return (
    <div className="max-w-4xl mx-auto px-4 py-4 space-y-6 text-slate-100 animate-fade-in">
      {/* View Header */}
      <div className="flex items-center justify-between pb-3 border-b border-slate-800">
        <div>
          <h2 className="text-base font-bold text-slate-100 flex items-center gap-2">
            <span className="w-2.5 h-2.5 rounded-full bg-cyan-400" />
            Verified Execution Journey & Decision Gates
          </h2>
          <p className="text-xs text-slate-400 mt-0.5">
            Transparent deterministic progression with post-action verification and explicit human authorization
          </p>
        </div>
        <span className="text-[11px] font-mono text-cyan-400 bg-cyan-950/40 border border-cyan-500/30 px-2.5 py-1 rounded-full">
          DIRECTION A: AURA PRESENCE
        </span>
      </div>

      {/* 1. Dedicated High-Risk Approval Gate */}
      <div className="p-6 rounded-2xl bg-gradient-to-b from-amber-950/20 via-slate-900/60 to-slate-900/80 border border-amber-500/40 shadow-xl space-y-4">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-xl bg-amber-500/10 border border-amber-500/40 text-amber-400 flex items-center justify-center">
              <AlertTriangle className="w-5 h-5" />
            </div>
            <div>
              <span className="text-[10px] font-mono font-bold uppercase tracking-wider text-amber-400 block">
                SAFETY GATE • HUMAN AUTHORIZATION REQUIRED
              </span>
              <h3 className="text-sm font-bold text-slate-100">{SAMPLE_APPROVAL_PAYLOAD.title}</h3>
            </div>
          </div>
          <span className="text-xs font-mono text-amber-300 font-semibold bg-amber-500/10 px-3 py-1 rounded-full border border-amber-500/30">
            {SAMPLE_APPROVAL_PAYLOAD.actionType}
          </span>
        </div>

        {/* Clear Human Context */}
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4 pt-2">
          <div className="p-3.5 rounded-xl bg-slate-950/60 border border-slate-800 space-y-1">
            <span className="text-[10px] font-mono text-slate-500 uppercase block">What A.U.R.A. Wants to Do</span>
            <p className="text-xs text-slate-200 font-medium">Permanently delete deprecated database snapshot</p>
          </div>

          <div className="p-3.5 rounded-xl bg-slate-950/60 border border-slate-800 space-y-1">
            <span className="text-[10px] font-mono text-slate-500 uppercase block">Target File & Size</span>
            <p className="text-xs font-mono text-amber-200 truncate" title={SAMPLE_APPROVAL_PAYLOAD.target}>
              old_database_backup_2025.zip (2.44 GB)
            </p>
          </div>

          <div className="p-3.5 rounded-xl bg-slate-950/60 border border-slate-800 space-y-1">
            <span className="text-[10px] font-mono text-slate-500 uppercase block">Irreversibility Notice</span>
            <p className="text-xs text-amber-300 font-medium">Recycle Bin bypassed. Unrecoverable.</p>
          </div>
        </div>

        {/* Progressive Disclosure of Technical Policy Details */}
        <div className="pt-1">
          <button
            onClick={() => setShowTech(!showTech)}
            className="text-xs font-mono text-slate-400 hover:text-slate-200 flex items-center gap-1.5 transition-colors"
          >
            {showTech ? <ChevronUp className="w-3.5 h-3.5" /> : <ChevronDown className="w-3.5 h-3.5" />}
            {showTech ? 'Hide Technical Verification Metadata' : 'Show Technical Verification Metadata'}
          </button>

          {showTech && (
            <div className="mt-3 p-4 rounded-xl bg-slate-950 border border-slate-800 grid grid-cols-2 gap-3 text-xs font-mono text-slate-400 animate-fade-in">
              <div>
                <span className="text-slate-600 block text-[10px]">POLICY GATE IDENTIFIER</span>
                <span className="text-slate-300">{SAMPLE_APPROVAL_PAYLOAD.technicalDetails.policyRule}</span>
              </div>
              <div>
                <span className="text-slate-600 block text-[10px]">SPECIALIST ASSIGNED</span>
                <span className="text-cyan-400">File & OS Specialist (Deterministic)</span>
              </div>
              <div>
                <span className="text-slate-600 block text-[10px]">EXACT ABSOLUTE PATH</span>
                <span className="text-slate-300 truncate block">{SAMPLE_APPROVAL_PAYLOAD.technicalDetails.targetPath}</span>
              </div>
              <div>
                <span className="text-slate-600 block text-[10px]">EXECUTION AUTHORITY</span>
                <span className="text-slate-300">{SAMPLE_APPROVAL_PAYLOAD.technicalDetails.executionAuthority}</span>
              </div>
            </div>
          )}
        </div>

        {/* Action Controls */}
        <div className="flex items-center justify-between pt-3 border-t border-slate-800/80">
          <p className="text-xs text-slate-400">
            {decision === 'pending'
              ? 'A.U.R.A. will execute this file removal immediately upon your authorization.'
              : decision === 'approved'
              ? 'Status: Authorized. Deletion routine executed.'
              : 'Status: Denied by user. File retained.'}
          </p>
          <div className="flex items-center gap-3">
            <button
              onClick={() => setDecision('denied')}
              className="px-4 py-2 rounded-xl bg-slate-800 hover:bg-slate-700 text-slate-300 text-xs font-mono tracking-wider transition-colors"
            >
              DENY
            </button>
            <button
              onClick={() => setDecision('approved')}
              className="px-5 py-2 rounded-xl bg-amber-500 hover:bg-amber-400 text-slate-950 text-xs font-bold font-mono tracking-wider transition-colors shadow-lg shadow-amber-500/20"
            >
              AUTHORIZE & EXECUTE
            </button>
          </div>
        </div>
      </div>

      {/* 2. The 5-Phase Verified Execution Journey */}
      <div className="p-6 rounded-2xl bg-slate-900/60 border border-slate-800 space-y-4">
        <div className="flex items-center justify-between">
          <span className="text-xs font-mono font-semibold text-slate-400 uppercase tracking-wider">
            Verified Execution Journey: Downloads Organization
          </span>
          <span className="text-xs font-mono text-emerald-400 flex items-center gap-1.5">
            <CheckCircle2 className="w-3.5 h-3.5" /> 5 of 5 Phases Verified
          </span>
        </div>

        {/* Linear Journey Road */}
        <div className="relative pl-6 space-y-6 before:absolute before:left-2 before:top-2 before:bottom-2 before:w-0.5 before:bg-slate-800">
          {SAMPLE_JOURNEY_STEPS.map((step, idx) => (
            <div key={idx} className="relative group">
              {/* Node indicator */}
              <div className="absolute -left-6 top-0.5 w-4 h-4 rounded-full bg-slate-950 border-2 border-emerald-400 flex items-center justify-center">
                <div className="w-1.5 h-1.5 rounded-full bg-emerald-400" />
              </div>

              <div className="space-y-1">
                <div className="flex items-center gap-2">
                  <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-slate-800 text-cyan-400 border border-cyan-500/20">
                    {step.phase}
                  </span>
                  <h4 className="text-xs font-bold text-slate-200">{step.label}</h4>
                  <span className="text-[10px] font-mono text-slate-500">{step.timestamp}</span>
                </div>
                <p className="text-xs text-slate-400">{step.detail}</p>
                {step.evidence && (
                  <div className="p-2 rounded bg-slate-950/70 border border-emerald-500/20 text-[11px] font-mono text-emerald-400 flex items-center gap-2">
                    <CheckCircle2 className="w-3.5 h-3.5 shrink-0" />
                    <span>Evidence: {step.evidence}</span>
                  </div>
                )}
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
};

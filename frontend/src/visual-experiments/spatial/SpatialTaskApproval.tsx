import React, { useState } from 'react';
import { SAMPLE_JOURNEY_STEPS, SAMPLE_APPROVAL_PAYLOAD } from '../directionTypes';
import {
  CheckCircle2,
  AlertTriangle,
  ChevronDown,
  ChevronUp,
  Layers,
} from 'lucide-react';

export const SpatialTaskApproval: React.FC = () => {
  const [showTech, setShowTech] = useState(false);
  const [decision, setDecision] = useState<'pending' | 'approved' | 'denied'>('pending');

  return (
    <div className="max-w-5xl mx-auto px-4 py-4 space-y-6 text-slate-100 animate-fade-in">
      {/* Header */}
      <div className="flex items-center justify-between pb-3 border-b border-white/10">
        <div>
          <h2 className="text-base font-bold text-slate-100 flex items-center gap-2">
            <Layers className="w-5 h-5 text-sky-400" />
            Spatial Task Topography & Authorization Gates
          </h2>
          <p className="text-xs text-slate-400 mt-0.5">
            Non-dashboard workflow representation where contextual actions and verification evidence flow organically
          </p>
        </div>
        <span className="text-[11px] font-mono text-sky-400 bg-sky-950/40 border border-sky-500/30 px-2.5 py-1 rounded-full">
          DIRECTION B: SPATIAL INTELLIGENCE
        </span>
      </div>

      {/* 1. Spatial Gate Card */}
      <div className="p-6 rounded-3xl bg-gradient-to-r from-amber-950/30 via-slate-900/60 to-slate-950 border border-amber-500/50 shadow-2xl space-y-4">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-2xl bg-amber-500/10 border border-amber-500/30 text-amber-400 flex items-center justify-center">
              <AlertTriangle className="w-5 h-5" />
            </div>
            <div>
              <span className="text-[10px] font-mono font-bold text-amber-400 uppercase tracking-widest block">
                SPATIAL BOUNDARY HALT
              </span>
              <h3 className="text-sm font-bold text-slate-100">{SAMPLE_APPROVAL_PAYLOAD.title}</h3>
            </div>
          </div>
          <span className="text-xs font-mono text-amber-300 bg-amber-500/10 px-3 py-1 rounded-full border border-amber-500/30 font-semibold">
            {SAMPLE_APPROVAL_PAYLOAD.actionType}
          </span>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-3 gap-4 pt-1">
          <div className="p-4 rounded-2xl bg-slate-950/70 border border-slate-800 space-y-1">
            <span className="text-[10px] font-mono text-slate-500 uppercase block">Action Proposed</span>
            <p className="text-xs text-slate-200 font-medium">Delete backup archive permanently</p>
          </div>

          <div className="p-4 rounded-2xl bg-slate-950/70 border border-slate-800 space-y-1">
            <span className="text-[10px] font-mono text-slate-500 uppercase block">Target File & Size</span>
            <p className="text-xs font-mono text-amber-200 truncate" title={SAMPLE_APPROVAL_PAYLOAD.target}>
              old_database_backup_2025.zip (2.44 GB)
            </p>
          </div>

          <div className="p-4 rounded-2xl bg-slate-950/70 border border-slate-800 space-y-1">
            <span className="text-[10px] font-mono text-slate-500 uppercase block">Safety Risk Tier</span>
            <p className="text-xs text-amber-300 font-medium">HIGH • Bypasses Recycle Bin</p>
          </div>
        </div>

        {/* Progressive Disclosure */}
        <div className="pt-1">
          <button
            onClick={() => setShowTech(!showTech)}
            className="text-xs font-mono text-slate-400 hover:text-slate-200 flex items-center gap-1.5 transition-colors"
          >
            {showTech ? <ChevronUp className="w-3.5 h-3.5" /> : <ChevronDown className="w-3.5 h-3.5" />}
            {showTech ? 'Hide Policy Specification' : 'Show Deterministic Policy Specification'}
          </button>

          {showTech && (
            <div className="mt-3 p-4 rounded-2xl bg-slate-950 border border-slate-800 grid grid-cols-2 gap-3 text-xs font-mono text-slate-400 animate-fade-in">
              <div>
                <span className="text-slate-600 block text-[10px]">POLICY DEFINITION</span>
                <span className="text-slate-300">{SAMPLE_APPROVAL_PAYLOAD.technicalDetails.policyRule}</span>
              </div>
              <div>
                <span className="text-slate-600 block text-[10px]">ROLE HANDOFF</span>
                <span className="text-sky-400">File & OS Specialist (NTFS Controller)</span>
              </div>
            </div>
          )}
        </div>

        {/* Action Decision */}
        <div className="flex items-center justify-between pt-3 border-t border-slate-800">
          <span className="text-xs text-slate-400">
            {decision === 'pending'
              ? 'Awaiting explicit user confirmation before touching the local NTFS volume.'
              : decision === 'approved'
              ? 'Status: Authorized. Deletion routine initiated.'
              : 'Status: Denied. Deletion cancelled.'}
          </span>
          <div className="flex items-center gap-3">
            <button
              onClick={() => setDecision('denied')}
              className="px-4 py-2 rounded-xl bg-slate-800 hover:bg-slate-700 text-slate-300 text-xs font-mono transition-colors"
            >
              DENY
            </button>
            <button
              onClick={() => setDecision('approved')}
              className="px-5 py-2 rounded-xl bg-amber-500 hover:bg-amber-400 text-slate-950 text-xs font-bold font-mono tracking-wider transition-colors shadow-lg shadow-amber-500/20"
            >
              AUTHORIZE & PROCEED
            </button>
          </div>
        </div>
      </div>

      {/* 2. Topographical Execution Journey Band */}
      <div className="p-6 rounded-3xl bg-slate-900/40 border border-slate-800 space-y-4">
        <div className="flex items-center justify-between pb-2 border-b border-slate-800">
          <span className="text-xs font-mono font-bold text-slate-300 uppercase tracking-wider">
            Verified Spatial Pipeline
          </span>
          <span className="text-xs font-mono text-emerald-400 flex items-center gap-1">
            <CheckCircle2 className="w-3.5 h-3.5" /> 5 Phases Validated
          </span>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-5 gap-3">
          {SAMPLE_JOURNEY_STEPS.map((step, idx) => (
            <div
              key={idx}
              className="p-3.5 rounded-2xl bg-slate-950/70 border border-slate-800/80 space-y-1.5 flex flex-col justify-between"
            >
              <div className="space-y-1">
                <span className="text-[10px] font-mono text-sky-400 block font-semibold">{step.phase}</span>
                <h4 className="text-xs font-bold text-slate-200 leading-snug">{step.label}</h4>
                <p className="text-[11px] text-slate-400 leading-normal">{step.detail}</p>
              </div>
              <div className="pt-2 border-t border-slate-800/60 flex items-center justify-between text-[10px] font-mono">
                <span className="text-emerald-400 flex items-center gap-1">
                  <CheckCircle2 className="w-3 h-3" /> Verified
                </span>
                <span className="text-slate-500">{step.timestamp}</span>
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
};

import React, { useState } from 'react';
import { SAMPLE_JOURNEY_STEPS, SAMPLE_APPROVAL_PAYLOAD } from '../directionTypes';
import {
  CheckCircle2,
  Clock,
  Send,
  Paperclip,
  Mic,
  AlertTriangle,
  ChevronDown,
  ChevronUp,
  Lock,
} from 'lucide-react';

export const PresenceChat: React.FC = () => {
  const [showTechDetails, setShowTechDetails] = useState(false);
  const [approvalDecision, setApprovalDecision] = useState<'pending' | 'approved' | 'denied'>('pending');

  return (
    <div className="flex flex-col h-[calc(100vh-10rem)] max-w-3xl mx-auto px-4 py-4 space-y-6 text-slate-100">
      {/* Subtle Conversation Header */}
      <div className="flex items-center justify-between pb-3 border-b border-slate-800/80 text-xs text-slate-400">
        <div className="flex items-center gap-2">
          <span className="font-mono text-slate-300 font-semibold tracking-wider">PRESENCE CONVERSATION</span>
          <span className="text-[10px] bg-slate-800 px-2 py-0.5 rounded text-cyan-400 border border-cyan-500/20 font-mono">
            BILINGUAL CODE-SWITCHING
          </span>
        </div>
        <span className="text-[11px] font-mono text-slate-500">Local Qwen3.5 Session • Air-gapped</span>
      </div>

      {/* Stream Timeline */}
      <div className="flex-1 overflow-y-auto space-y-6 pr-2">
        {/* User Turn in Roman Urdu */}
        <div className="flex justify-end">
          <div className="max-w-lg bg-slate-800/80 border border-slate-700/80 rounded-2xl rounded-tr-none px-4 py-3 shadow-md space-y-1">
            <p className="text-sm text-slate-100 leading-relaxed font-sans">
              Downloads folder check kro, unorganized files categorize krdo aur purani database backup archive delete krdo.
            </p>
            <div className="flex items-center justify-end gap-2 text-[10px] font-mono text-slate-400">
              <span className="text-cyan-400">Roman Urdu</span>
              <span>•</span>
              <span>10:41 AM</span>
            </div>
          </div>
        </div>

        {/* A.U.R.A. Responsive Turn */}
        <div className="space-y-4">
          <div className="flex items-center gap-2">
            <div className="w-6 h-6 rounded-full bg-cyan-500/20 border border-cyan-500/40 text-cyan-400 flex items-center justify-center text-xs font-mono font-bold">
              A
            </div>
            <span className="text-xs font-mono font-semibold text-cyan-400 tracking-wider">A.U.R.A.</span>
            <span className="text-[10px] text-slate-500 font-mono">10:41 AM</span>
          </div>

          <div className="pl-8 space-y-3">
            <p className="text-sm text-slate-200 leading-relaxed font-sans">
              Ji bilkul. May ne aapke Downloads folder ko inspect kiya hai aur verified execution journey tayar ki hai:
            </p>

            {/* Unfolding Verified Execution Journey Stream */}
            <div className="space-y-2 py-2">
              {SAMPLE_JOURNEY_STEPS.slice(0, 3).map((step, idx) => (
                <div
                  key={idx}
                  className="flex items-start gap-3 p-3 rounded-xl bg-slate-900/60 border border-slate-800/80"
                >
                  <div className="mt-0.5">
                    {step.status === 'completed' ? (
                      <CheckCircle2 className="w-4 h-4 text-emerald-400" />
                    ) : (
                      <Clock className="w-4 h-4 text-cyan-400 animate-spin" />
                    )}
                  </div>
                  <div className="flex-1 space-y-0.5">
                    <div className="flex items-center justify-between text-xs font-mono">
                      <span className="font-semibold text-slate-200">{step.label}</span>
                      <span className="text-[10px] text-slate-500">{step.timestamp}</span>
                    </div>
                    <p className="text-xs text-slate-400 leading-normal">{step.detail}</p>
                    {step.evidence && (
                      <span className="inline-block mt-1 text-[10px] font-mono text-emerald-400 bg-emerald-500/10 px-2 py-0.5 rounded border border-emerald-500/20">
                        Host Evidence: {step.evidence}
                      </span>
                    )}
                  </div>
                </div>
              ))}
            </div>

            {/* High-Risk Approval Gate Inline Interruption */}
            {approvalDecision === 'pending' ? (
              <div className="p-4 rounded-2xl bg-amber-950/30 border border-amber-500/40 space-y-3 shadow-md">
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-2">
                    <AlertTriangle className="w-4 h-4 text-amber-400" />
                    <span className="text-xs font-mono font-bold uppercase tracking-wider text-amber-400">
                      Approval Required Before Destructive Action
                    </span>
                  </div>
                  <span className="text-[10px] font-mono text-amber-300/80 bg-amber-500/10 px-2 py-0.5 rounded border border-amber-500/20">
                    IRREVERSIBLE NTFS REMOVAL
                  </span>
                </div>

                <div className="space-y-1">
                  <p className="text-sm font-semibold text-slate-100">
                    A.U.R.A. will delete <span className="font-mono text-xs text-amber-200">old_database_backup_2025.zip</span>
                  </p>
                  <p className="text-xs text-slate-400">
                    Target: <code className="text-xs font-mono text-slate-300">C:\Users\User\Downloads\old_database_backup_2025.zip</code>
                  </p>
                  <p className="text-xs text-amber-200/90 font-medium">
                    Impact: Permanently erases 2.44 GB. Bypasses Windows Recycle Bin.
                  </p>
                </div>

                {/* Progressive Disclosure: Technical Details */}
                <div>
                  <button
                    onClick={() => setShowTechDetails(!showTechDetails)}
                    className="text-[11px] font-mono text-slate-400 hover:text-slate-200 flex items-center gap-1 transition-colors"
                  >
                    {showTechDetails ? <ChevronUp className="w-3 h-3" /> : <ChevronDown className="w-3 h-3" />}
                    {showTechDetails ? 'Hide Policy Details' : 'Inspect Security & Policy Details'}
                  </button>

                  {showTechDetails && (
                    <div className="mt-2 p-3 rounded-lg bg-slate-950 border border-slate-800 text-[11px] font-mono space-y-1 text-slate-400 animate-fade-in">
                      <div>Policy Gate: <span className="text-slate-200">{SAMPLE_APPROVAL_PAYLOAD.technicalDetails.policyRule}</span></div>
                      <div>Specialist: <span className="text-cyan-400">File & OS Specialist</span></div>
                      <div>Execution Sandbox: <span className="text-slate-200">{SAMPLE_APPROVAL_PAYLOAD.technicalDetails.executionAuthority}</span></div>
                    </div>
                  )}
                </div>

                {/* Human Decision Buttons */}
                <div className="flex items-center gap-3 pt-1">
                  <button
                    onClick={() => setApprovalDecision('approved')}
                    className="px-4 py-2 rounded-xl bg-amber-500 hover:bg-amber-400 text-slate-950 text-xs font-bold font-mono tracking-wider transition-colors shadow-sm"
                  >
                    APPROVE & EXECUTE
                  </button>
                  <button
                    onClick={() => setApprovalDecision('denied')}
                    className="px-4 py-2 rounded-xl bg-slate-800 hover:bg-slate-700 text-slate-300 text-xs font-mono tracking-wider transition-colors"
                  >
                    DENY ACTION
                  </button>
                </div>
              </div>
            ) : approvalDecision === 'approved' ? (
              <div className="p-3 rounded-xl bg-emerald-950/30 border border-emerald-500/30 flex items-center gap-2 text-xs font-mono text-emerald-400">
                <CheckCircle2 className="w-4 h-4" />
                <span>You approved this action. File permanently deleted and verified on NTFS volume.</span>
              </div>
            ) : (
              <div className="p-3 rounded-xl bg-slate-900 border border-slate-800 flex items-center gap-2 text-xs font-mono text-slate-400">
                <Lock className="w-4 h-4 text-amber-400" />
                <span>Action denied by user. Original archive retained on disk.</span>
              </div>
            )}
          </div>
        </div>
      </div>

      {/* Multimodal Input Composer */}
      <div className="pt-2">
        <div className="flex items-center bg-slate-900 border border-slate-800 rounded-2xl p-2 shadow-lg">
          <button className="p-2 text-slate-400 hover:text-slate-200 transition-colors">
            <Paperclip className="w-4 h-4" />
          </button>
          <input
            type="text"
            placeholder="Type your instruction or reply in Roman Urdu / English..."
            className="flex-1 bg-transparent px-3 py-1.5 text-sm text-slate-100 placeholder-slate-500 focus:outline-none"
          />
          <button className="p-2 text-slate-400 hover:text-slate-200 transition-colors mr-1">
            <Mic className="w-4 h-4" />
          </button>
          <button className="p-2 bg-cyan-600 hover:bg-cyan-500 text-white rounded-xl transition-colors">
            <Send className="w-4 h-4" />
          </button>
        </div>
      </div>
    </div>
  );
};

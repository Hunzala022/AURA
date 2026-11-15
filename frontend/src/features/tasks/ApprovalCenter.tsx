import React, { useState } from 'react';
import { ApprovalRequest } from '@/types/approval';
import {
  AlertTriangle,
  FileText,
  Send,
  Terminal,
  Lock,
  ChevronDown,
  ChevronUp,
} from 'lucide-react';

export interface ApprovalCenterProps {
  approvals: ApprovalRequest[];
  onDecision: (approvalId: string, decision: 'APPROVE' | 'DENY') => Promise<void>;
  isLoading?: boolean;
}

export const ApprovalCenter: React.FC<ApprovalCenterProps> = ({
  approvals,
  onDecision,
  isLoading = false,
}) => {
  const [expandedId, setExpandedId] = useState<string | null>(null);

  if (approvals.length === 0) return null;

  const getActionIcon = (type: ApprovalRequest['actionType']) => {
    switch (type) {
      case 'DELETE_FILE':
      case 'OVERWRITE_FILE':
        return <FileText className="w-4 h-4 text-[#D98938]" />;
      case 'SEND_MESSAGE':
        return <Send className="w-4 h-4 text-[#D98938]" />;
      case 'RUN_SYSTEM_COMMAND':
      case 'MODIFY_SYSTEM_CONFIG':
        return <Terminal className="w-4 h-4 text-[#D98938]" />;
      default:
        return <Lock className="w-4 h-4 text-[#D98938]" />;
    }
  };

  const getActionLabel = (type: ApprovalRequest['actionType']) => {
    switch (type) {
      case 'DELETE_FILE':
        return 'Delete File';
      case 'OVERWRITE_FILE':
        return 'Overwrite File';
      case 'SEND_MESSAGE':
        return 'Send Message';
      case 'RUN_SYSTEM_COMMAND':
        return 'Run Command';
      case 'MODIFY_SYSTEM_CONFIG':
        return 'Modify Config';
      default:
        return 'Authorize';
    }
  };

  return (
    <div className="flex flex-col gap-3.5 my-2 animate-fade-in font-sans">
      {/* Section Header */}
      <div className="flex items-center justify-between pb-2 border-b border-white/[0.06]">
        <div className="flex items-center gap-2 text-[#D98938]">
          <AlertTriangle className="w-4 h-4" />
          <h2 className="text-xs font-semibold text-slate-200">
            Approval required ({approvals.length})
          </h2>
        </div>
        <span className="text-[11px] text-slate-400">
          Execution paused until you review and confirm
        </span>
      </div>

      {/* Approvals Cards Grid */}
      <div className="grid grid-cols-1 gap-3">
        {approvals.map((appr) => {
          const isExpanded = expandedId === appr.id;
          return (
            <div
              key={appr.id}
              className="p-4.5 rounded-xl bg-[#14171F] border border-[#D98938]/20 shadow-sm space-y-3"
            >
              {/* Header */}
              <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 border-b border-white/[0.04] pb-2.5">
                <div className="flex items-center gap-2.5">
                  <div className="p-2 rounded-lg bg-[#D98938]/10 text-[#D98938] shrink-0">
                    {getActionIcon(appr.actionType)}
                  </div>
                  <div>
                    <span className="text-[10px] font-medium text-[#D98938] block">
                      Decision required
                    </span>
                    <h3 className="text-sm font-semibold text-slate-100">{appr.title}</h3>
                  </div>
                </div>

                <span className="text-[11px] font-sans text-slate-400 bg-white/[0.03] px-2.5 py-0.5 rounded border border-white/[0.06] self-start sm:self-auto">
                  {getActionLabel(appr.actionType)}
                </span>
              </div>

              {/* Plain Human Intent Explanation */}
              <p className="text-xs text-slate-300 leading-relaxed font-normal">
                {appr.description}
              </p>

              {/* Target & Parameters */}
              <div className="p-3 rounded-lg bg-[#0B0D11] border border-white/[0.04] space-y-1.5 text-xs">
                {appr.parameters.map((p, i) => (
                  <div key={i} className="flex justify-between items-center text-[11px]">
                    <span className="text-slate-400">{p.label}:</span>
                    <span className="font-mono text-slate-200 font-medium truncate max-w-[65%]" title={p.value}>
                      {p.value}
                    </span>
                  </div>
                ))}
              </div>

              {/* Irreversibility notice */}
              {appr.irreversible && (
                <div className="p-2.5 rounded-lg bg-[#D98938]/10 border border-[#D98938]/20 text-[#D98938] text-xs flex items-center gap-2">
                  <AlertTriangle className="w-3.5 h-3.5 shrink-0" />
                  <span className="text-[11px] leading-relaxed">
                    {appr.irreversibilityNotice || 'This action cannot be undone. File will bypass the Recycle Bin.'}
                  </span>
                </div>
              )}

              {/* Progressive Technical Disclosure */}
              <div>
                <button
                  onClick={() => setExpandedId(isExpanded ? null : appr.id)}
                  className="text-[11px] font-mono text-slate-500 hover:text-slate-300 flex items-center gap-1 transition-colors"
                >
                  {isExpanded ? <ChevronUp className="w-3 h-3" /> : <ChevronDown className="w-3 h-3" />}
                  <span>{isExpanded ? 'Hide technical specifications' : 'Show technical specifications'}</span>
                </button>

                {isExpanded && (
                  <div className="mt-2 p-2.5 rounded-lg bg-[#0B0D11] border border-white/[0.04] text-[10px] font-mono text-slate-400 space-y-1 animate-fade-in">
                    <div>Authority: Deterministic Python Execution Subprocess</div>
                    <div>Risk Tier: High-risk security policy</div>
                    <div>Audit Record: Local execution log tracking enabled</div>
                    <div>Target Resource: {appr.target}</div>
                  </div>
                )}
              </div>

              {/* Direct Human Intent Buttons */}
              <div className="flex items-center justify-end gap-2.5 pt-2 border-t border-white/[0.04]">
                <button
                  disabled={isLoading}
                  onClick={() => onDecision(appr.id, 'DENY')}
                  className="px-3.5 py-1.5 rounded-lg bg-white/[0.04] hover:bg-white/[0.08] text-slate-300 text-xs font-medium transition-colors"
                >
                  Cancel
                </button>
                <button
                  disabled={isLoading}
                  onClick={() => onDecision(appr.id, 'APPROVE')}
                  className="px-4 py-1.5 rounded-lg bg-[#D98938] hover:bg-[#E59747] text-[#0B0D11] text-xs font-semibold tracking-tight transition-colors shadow-sm"
                >
                  {isLoading ? 'Processing...' : getActionLabel(appr.actionType)}
                </button>
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
};

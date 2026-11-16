import React from 'react';
import { ApprovalRequest } from '@/types/approval';
import { ApprovalCard } from '@/features/chat/ApprovalCard';
import { AlertTriangle } from 'lucide-react';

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
  if (approvals.length === 0) return null;

  return (
    <div className="flex flex-col gap-3.5 my-2 animate-fade-in font-sans">
      {/* Section Header */}
      <div className="flex items-center justify-between pb-2 border-b border-white/[0.06]">
        <div className="flex items-center gap-2 text-[#D98938]">
          <AlertTriangle className="w-4 h-4" />
          <h2 className="text-xs font-semibold text-slate-200">
            Authorization Queue ({approvals.length})
          </h2>
        </div>
        <span className="text-[11px] text-slate-400 font-mono">
          [A] Authorize • [D] Deny
        </span>
      </div>

      {/* Approvals Cards Grid */}
      <div className="grid grid-cols-1 gap-3.5">
        {approvals.map((appr) => (
          <ApprovalCard
            key={appr.id}
            approvalRequest={appr}
            onApprove={() => onDecision(appr.id, 'APPROVE')}
            onDeny={() => onDecision(appr.id, 'DENY')}
            isLoading={isLoading}
            keyboardEnabled={approvals.length === 1} // Only enable global keyboard shortcuts when 1 approval is active to avoid ambiguity
          />
        ))}
      </div>
    </div>
  );
};

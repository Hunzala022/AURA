import React, { useState } from 'react';
import { clsx } from 'clsx';
import { ChatMessage } from '@/types/chat';
import { Button } from '@/components/primitives/Button/Button';
import {
  User,
  Shield,
  CheckCircle2,
  XCircle,
  RotateCcw,
  Paperclip,
  ChevronDown,
  ChevronUp,
} from 'lucide-react';
import { SpecialistRole } from '@/types/task';

export interface MessageItemProps {
  message: ChatMessage;
  onApprove: (messageId: string) => void;
  onDeny: (messageId: string) => void;
  onRetry: (messageId: string) => void;
  isActionLoading?: boolean;
}

export const MessageItem: React.FC<MessageItemProps> = ({
  message,
  onApprove,
  onDeny,
  onRetry,
  isActionLoading = false,
}) => {
  const isUser = message.sender === 'user';
  const [showTechDetails, setShowTechDetails] = useState(false);

  const roleLabels: Record<SpecialistRole, { label: string; color: string }> = {
    file_os: { label: 'File & OS Specialist', color: 'text-[#3E9B9E] bg-[#3E9B9E]/10 border-[#3E9B9E]/30' },
    browser: { label: 'Browser Specialist', color: 'text-[#4EAAB0] bg-[#4EAAB0]/10 border-[#4EAAB0]/30' },
    research: { label: 'Research Specialist', color: 'text-[#8A7DB8] bg-[#8A7DB8]/10 border-[#8A7DB8]/30' },
    communication: { label: 'Communication Specialist', color: 'text-[#A2A8B5] bg-[#A2A8B5]/10 border-[#A2A8B5]/30' },
    supervisor: { label: 'Supervisor', color: 'text-[#D98938] bg-[#D98938]/10 border-[#D98938]/30' },
  };

  const formatActionType = (actionType: string) => {
    switch (actionType) {
      case 'DELETE_FILE':
        return 'Delete file';
      case 'OVERWRITE_FILE':
        return 'Overwrite file';
      case 'SEND_MESSAGE':
        return 'Send message';
      case 'RUN_SYSTEM_COMMAND':
        return 'Run system command';
      default:
        return actionType.replace(/_/g, ' ').toLowerCase();
    }
  };

  // --- User Message Render ---
  if (isUser) {
    return (
      <div className="flex items-start gap-3 justify-end group">
        <div className="max-w-[80%] flex flex-col items-end gap-1">
          <div className="rounded-2xl rounded-tr-sm bg-slate-800 text-slate-100 p-3.5 shadow-sm border border-slate-700/60">
            <p className="text-sm whitespace-pre-wrap leading-relaxed">{message.text}</p>

            {/* Attached file pills */}
            {message.attachedPaths && message.attachedPaths.length > 0 && (
              <div className="mt-2.5 pt-2 border-t border-white/10 flex flex-wrap gap-1.5">
                {message.attachedPaths.map((p, i) => (
                  <span
                    key={i}
                    className="inline-flex items-center gap-1 px-2 py-0.5 rounded text-[10px] font-mono bg-white/10 text-slate-200 truncate max-w-xs"
                    title={p}
                  >
                    <Paperclip className="w-2.5 h-2.5" />
                    <span>{p.split('\\').pop() || p}</span>
                  </span>
                ))}
              </div>
            )}
          </div>

          <div className="flex items-center gap-2 text-[10px] text-slate-500 font-mono px-1">
            {message.languageDetected === 'roman_urdu' && (
              <span className="text-[#3E9B9E] font-medium">Roman Urdu</span>
            )}
            {message.languageDetected === 'en' && <span>English</span>}
            <span>•</span>
            <span>{new Date(message.timestamp).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}</span>
          </div>
        </div>

        <div className="w-7 h-7 rounded-full bg-slate-800 border border-slate-700 flex items-center justify-center shrink-0 text-slate-400 mt-1">
          <User className="w-3.5 h-3.5" />
        </div>
      </div>
    );
  }

  // --- A.U.R.A. Message Render ---
  const role = message.specialistRole ? roleLabels[message.specialistRole] : roleLabels.supervisor;

  return (
    <div className="flex items-start gap-3 justify-start group">
      <div className="w-7 h-7 rounded-full bg-[#3E9B9E]/10 border border-[#3E9B9E]/30 flex items-center justify-center shrink-0 text-[#3E9B9E] shadow-sm mt-1">
        <Shield className="w-3.5 h-3.5" />
      </div>

      <div className="max-w-[85%] flex flex-col gap-2">
        {/* Dialogue Stream */}
        <div className="space-y-1.5">
          <div className="flex items-center gap-2 text-xs">
            <span className="font-semibold text-slate-100">A.U.R.A.</span>
            <span className="text-[11px] text-text-muted">
              · {role.label}
            </span>
            <span className="text-[11px] text-slate-500 font-mono ml-auto">
              {new Date(message.timestamp).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}
            </span>
          </div>

          {/* Conversational Text */}
          <div className="space-y-2">
            <p className="text-xs whitespace-pre-wrap leading-relaxed text-slate-200 font-sans">
              {message.text}
            </p>

            {/* Inline Unfolding Execution Ledger Stream */}
            {message.executionProgress && (
              <div className="py-1.5 space-y-1 text-xs">
                {message.executionProgress.steps &&
                  message.executionProgress.steps.map((step, idx) => (
                    <div key={idx} className="flex items-center gap-2 text-[11px] text-slate-300">
                      {step.status === 'verified' && (
                        <span className="text-[#43A077] font-bold text-xs">✓</span>
                      )}
                      {step.status === 'running' && (
                        <span className="text-[#3E9B9E] text-xs animate-spin">●</span>
                      )}
                      {step.status === 'pending' && (
                        <span className="text-slate-600 text-xs">○</span>
                      )}
                      {step.status === 'failed' && (
                        <span className="text-[#C04D4A] font-bold text-xs">✗</span>
                      )}
                      <span className={step.status === 'running' ? 'text-slate-100 font-medium' : 'text-slate-400'}>
                        {step.label}
                      </span>
                      {step.toolName && (
                        <span className="text-[10px] text-slate-500 font-mono ml-auto">{step.toolName}</span>
                      )}
                    </div>
                  ))}

                {/* Outcome Proof */}
                {message.executionProgress.outcome && (
                  <div className="mt-1 flex items-center gap-1.5 text-xs text-[#43A077]">
                    <CheckCircle2 className="w-3.5 h-3.5 shrink-0" />
                    <span>{message.executionProgress.outcome}</span>
                  </div>
                )}
              </div>
            )}

            {/* High-Risk Authorization Gate: Human-First Linear/Apple Grade */}
            {message.approvalRequest && !message.approvalDecision && (
              <div className="p-3.5 rounded-xl bg-[#171B23] border border-[#D98938]/30 shadow-md space-y-2.5 my-2">
                <div className="flex items-center gap-2">
                  <div className="w-1.5 h-1.5 rounded-full bg-[#D98938]" />
                  <span className="text-xs font-semibold text-[#D98938]">
                    Approval Required
                  </span>
                </div>

                <div className="space-y-1 text-xs">
                  <h4 className="font-semibold text-xs text-slate-100">
                    {message.approvalRequest.title || message.approvalRequest.description}
                  </h4>
                  <p className="text-[11px] text-slate-300 leading-relaxed">
                    {message.approvalRequest.irreversible
                      ? (message.approvalRequest.irreversibilityNotice || 'This file will be permanently deleted from local storage.')
                      : 'Confirmation required before executing state modification.'}
                  </p>
                </div>

                {/* Progressive Technical Disclosure */}
                <div className="pt-0.5">
                  <button
                    onClick={() => setShowTechDetails(!showTechDetails)}
                    className="text-[11px] text-slate-400 hover:text-slate-200 flex items-center gap-1 transition-colors"
                  >
                    {showTechDetails ? <ChevronUp className="w-3 h-3" /> : <ChevronDown className="w-3 h-3" />}
                    <span>{showTechDetails ? 'Hide technical specifications' : 'Technical specifications'}</span>
                  </button>

                  {showTechDetails && (
                    <div className="mt-2 p-2.5 rounded-lg bg-[#0B0D11] border border-white/[0.06] text-[10px] font-mono text-slate-400 space-y-1 animate-fade-in">
                      <div>Action: {formatActionType(message.approvalRequest.actionType)}</div>
                      <div>Target: {message.approvalRequest.target}</div>
                      <div>Authority: Deterministic Local Python Sandbox</div>
                      <div>Policy: High-risk file security tier</div>
                      <div>Audit Log: Local execution log tracking enabled</div>
                    </div>
                  )}
                </div>

                {/* Direct Human Intent Buttons */}
                <div className="flex items-center justify-end gap-2 pt-2 border-t border-white/[0.05]">
                  <button
                    disabled={isActionLoading}
                    onClick={() => onDeny(message.id)}
                    className="px-3.5 py-1.5 rounded-lg bg-[#1E232E] hover:bg-slate-700 text-slate-300 text-xs font-medium transition-colors cursor-pointer whitespace-nowrap shrink-0"
                  >
                    Cancel
                  </button>
                  <button
                    disabled={isActionLoading}
                    onClick={() => onApprove(message.id)}
                    className="px-4 py-1.5 rounded-lg bg-[#D98938] hover:bg-[#E59747] text-[#0B0D11] text-xs font-semibold tracking-tight transition-colors shadow-sm cursor-pointer whitespace-nowrap shrink-0"
                  >
                    {isActionLoading ? 'Executing...' : 'Delete file'}
                  </button>
                </div>
              </div>
            )}

            {/* Decision Record */}
            {message.approvalDecision && (
              <div
                className={clsx(
                  'p-2 rounded-lg border text-xs flex items-center justify-between',
                  message.approvalDecision === 'APPROVE'
                    ? 'bg-[#43A077]/10 border-[#43A077]/25 text-[#43A077]'
                    : 'bg-[#11141A] border-white/[0.06] text-slate-400'
                )}
              >
                <div className="flex items-center gap-2">
                  {message.approvalDecision === 'APPROVE' ? (
                    <CheckCircle2 className="w-3.5 h-3.5 text-[#43A077]" />
                  ) : (
                    <XCircle className="w-3.5 h-3.5 text-slate-400" />
                  )}
                  <span className="font-medium text-xs">
                    {message.approvalDecision === 'APPROVE'
                      ? 'Action Authorized — Deletion Verified'
                      : 'Action Cancelled — File Preserved'}
                  </span>
                </div>
                <span className="text-[10px] text-slate-500">Recorded</span>
              </div>
            )}

            {/* Error and Recovery */}
            {message.errorDetails && (
              <div className="p-3.5 rounded-xl bg-[#C04D4A]/10 border border-[#C04D4A]/30 flex flex-col gap-2 text-xs">
                <div className="flex items-center justify-between text-[#C04D4A]">
                  <span className="font-semibold flex items-center gap-1.5">
                    <XCircle className="w-4 h-4" />
                    <span>Execution Interrupted [{message.errorDetails.code}]</span>
                  </span>
                </div>
                <p className="text-slate-300 text-xs leading-relaxed">
                  {message.errorDetails.message}
                </p>
                {message.errorDetails.suggestedRecovery && (
                  <p className="text-slate-400 text-[11px]">
                    Recommendation: {message.errorDetails.suggestedRecovery}
                  </p>
                )}
                {message.errorDetails.recoverable && (
                  <div className="flex justify-end pt-1">
                    <Button
                      size="sm"
                      variant="outline"
                      onClick={() => onRetry(message.id)}
                      leftIcon={<RotateCcw className="w-3 h-3" />}
                    >
                      Retry Step
                    </Button>
                  </div>
                )}
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
};

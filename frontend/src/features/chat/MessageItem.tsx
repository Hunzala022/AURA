import React, { useState } from 'react';
import { clsx } from 'clsx';
import { ChatMessage } from '@/types/chat';
import { Button } from '@/components/primitives/Button/Button';
import { MarkdownRenderer } from '@/components/primitives/MarkdownRenderer/MarkdownRenderer';
import { ApprovalCard } from './ApprovalCard';
import {
  User,
  Shield,
  CheckCircle2,
  XCircle,
  RotateCcw,
  Paperclip,
  Copy,
  Check,
  FolderOpen,
  Globe,
  BookOpen,
  MessageSquare,
  Sparkles,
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
  const [copiedMessage, setCopiedMessage] = useState(false);

  const roleMetadata: Record<
    SpecialistRole,
    { label: string; icon: React.ReactNode; color: string; badgeClass: string; avatarBorder: string }
  > = {
    core: {
      label: 'A.U.R.A.',
      icon: <Sparkles className="w-3.5 h-3.5" />,
      color: '#3E9B9E',
      badgeClass: 'text-[#3E9B9E] bg-[#3E9B9E]/10 border-[#3E9B9E]/30',
      avatarBorder: 'border-[#3E9B9E]/40 text-[#3E9B9E] bg-[#3E9B9E]/10 shadow-[0_0_12px_rgba(62,155,158,0.2)]',
    },
    file_os: {
      label: 'File & OS Specialist',
      icon: <FolderOpen className="w-3.5 h-3.5" />,
      color: '#3E9B9E',
      badgeClass: 'text-[#3E9B9E] bg-[#3E9B9E]/10 border-[#3E9B9E]/30',
      avatarBorder: 'border-[#3E9B9E]/40 text-[#3E9B9E] bg-[#3E9B9E]/10 shadow-[0_0_12px_rgba(62,155,158,0.2)]',
    },
    browser: {
      label: 'Browser Specialist',
      icon: <Globe className="w-3.5 h-3.5" />,
      color: '#4EAAB0',
      badgeClass: 'text-[#4EAAB0] bg-[#4EAAB0]/10 border-[#4EAAB0]/30',
      avatarBorder: 'border-[#4EAAB0]/40 text-[#4EAAB0] bg-[#4EAAB0]/10 shadow-[0_0_12px_rgba(78,170,176,0.2)]',
    },
    research: {
      label: 'Research Specialist',
      icon: <BookOpen className="w-3.5 h-3.5" />,
      color: '#8A7DB8',
      badgeClass: 'text-[#8A7DB8] bg-[#8A7DB8]/10 border-[#8A7DB8]/30',
      avatarBorder: 'border-[#8A7DB8]/40 text-[#8A7DB8] bg-[#8A7DB8]/10 shadow-[0_0_12px_rgba(138,125,184,0.2)]',
    },
    communication: {
      label: 'Communication Specialist',
      icon: <MessageSquare className="w-3.5 h-3.5" />,
      color: '#B66D8E',
      badgeClass: 'text-[#B66D8E] bg-[#B66D8E]/10 border-[#B66D8E]/30',
      avatarBorder: 'border-[#B66D8E]/40 text-[#B66D8E] bg-[#B66D8E]/10 shadow-[0_0_12px_rgba(182,109,142,0.2)]',
    },
    supervisor: {
      label: 'Security Supervisor',
      icon: <Shield className="w-3.5 h-3.5" />,
      color: '#D98938',
      badgeClass: 'text-[#D98938] bg-[#D98938]/10 border-[#D98938]/30',
      avatarBorder: 'border-[#D98938]/40 text-[#D98938] bg-[#D98938]/10 shadow-[0_0_12px_rgba(217,137,56,0.2)]',
    },
  };

  const handleCopyMessage = () => {
    navigator.clipboard?.writeText(message.text);
    setCopiedMessage(true);
    setTimeout(() => setCopiedMessage(false), 2000);
  };

  // --- 1. User Message Render ---
  if (isUser) {
    return (
      <div className="flex items-start gap-3 justify-end group animate-fade-in font-sans">
        <div className="max-w-[80%] flex flex-col items-end gap-1.5">
          <div className="rounded-2xl rounded-tr-xs bg-gradient-to-br from-[#1C212B] to-[#141820] text-slate-100 p-4 shadow-md border border-white/[0.08] hover:border-white/[0.12] transition-all">
            <p className="text-xs whitespace-pre-wrap leading-relaxed selection:bg-[#3E9B9E]/30">{message.text}</p>

            {/* Attached file pills */}
            {message.attachedPaths && message.attachedPaths.length > 0 && (
              <div className="mt-2.5 pt-2 border-t border-white/[0.08] flex flex-wrap gap-1.5">
                {message.attachedPaths.map((p, i) => (
                  <span
                    key={i}
                    className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md text-[10px] font-mono bg-white/[0.06] text-slate-200 border border-white/[0.08] truncate max-w-xs shadow-xs"
                    title={p}
                  >
                    <Paperclip className="w-3 h-3 text-[#3E9B9E]" />
                    <span className="truncate">{p.split('\\').pop() || p}</span>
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

        <div className="w-8 h-8 rounded-full bg-[#181D26] border border-white/[0.1] flex items-center justify-center shrink-0 text-slate-300 shadow-sm mt-0.5">
          <User className="w-4 h-4" />
        </div>
      </div>
    );
  }

  // --- 2. A.U.R.A. Agent Message Render ---
  const role = (message.specialistRole && roleMetadata[message.specialistRole]) || roleMetadata.core;

  return (
    <div className="flex items-start gap-3.5 justify-start group animate-fade-in font-sans">
      {/* Dynamic Specialist Avatar */}
      <div
        className={clsx(
          'w-8 h-8 rounded-full border flex items-center justify-center shrink-0 shadow-md mt-0.5 transition-all',
          role.avatarBorder
        )}
        title={role.label}
      >
        {role.icon}
      </div>

      <div className="max-w-[85%] flex-1 flex flex-col gap-2.5">
        {/* Dialogue Stream Container */}
        <div className="space-y-2">
          {/* Header Metadata */}
          <div className="flex items-center gap-2 text-xs">
            <span className="font-semibold text-slate-100 flex items-center gap-1.5">
              <span>A.U.R.A.</span>
              <Sparkles className="w-3 h-3 text-[#3E9B9E]" />
            </span>

            <span className={clsx('text-[10px] font-mono px-2 py-0.5 rounded-full border font-medium', role.badgeClass)}>
              {role.label}
            </span>

            <div className="flex items-center gap-2 ml-auto text-[10px] text-slate-500 font-mono">
              <button
                onClick={handleCopyMessage}
                className="opacity-0 group-hover:opacity-100 flex items-center gap-1 hover:text-slate-200 transition-all cursor-pointer p-0.5"
                title="Copy entire response"
              >
                {copiedMessage ? (
                  <>
                    <Check className="w-3 h-3 text-[#43A077]" />
                    <span className="text-[#43A077]">Copied</span>
                  </>
                ) : (
                  <>
                    <Copy className="w-3 h-3" />
                    <span>Copy</span>
                  </>
                )}
              </button>
              <span>{new Date(message.timestamp).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}</span>
            </div>
          </div>

          {/* Luxury Markdown & Typography Render */}
          <div className="space-y-3 p-4 rounded-2xl bg-gradient-to-b from-[#11141A] to-[#0D0F14] border border-white/[0.07] shadow-sm hover:border-white/[0.1] transition-all">
            <MarkdownRenderer content={message.text} />

            {/* Inline Unfolding Execution Ledger Stream */}
            {message.executionProgress &&
              message.executionProgress.steps &&
              message.executionProgress.steps.length > 0 && (
                <div className="pt-2 mt-2 border-t border-white/[0.06] space-y-2">
                  <div className="flex items-center justify-between text-[11px] font-mono text-slate-400">
                    <span className="uppercase tracking-wider text-[10px] text-slate-500 font-semibold">
                      Execution Ledger
                    </span>
                    <span className="text-[#3E9B9E] font-medium capitalize">
                      {message.executionProgress.status}
                    </span>
                  </div>

                  <div className="space-y-2 pl-0.5">
                    {message.executionProgress.steps.map((step, idx) => {
                      const stepKey = step.id || `${step.toolName || 'step'}-${idx}`;
                      return (
                        <div key={stepKey} className="flex flex-col gap-1 text-[11px] animate-fade-in">
                          <div className="flex items-center gap-2">
                            {step.status === 'verified' && (
                              <span className="w-4 h-4 rounded-full bg-[#43A077]/10 text-[#43A077] flex items-center justify-center text-[10px] font-bold shrink-0">
                                ✓
                              </span>
                            )}
                            {step.status === 'running' && (
                              <span className="w-4 h-4 rounded-full bg-[#3E9B9E]/10 text-[#3E9B9E] flex items-center justify-center text-[10px] shrink-0 animate-spin">
                                ●
                              </span>
                            )}
                            {step.status === 'pending' && (
                              <span className="w-4 h-4 rounded-full bg-slate-800 text-slate-500 flex items-center justify-center text-[10px] shrink-0">
                                ○
                              </span>
                            )}
                            {step.status === 'failed' && (
                              <span className="w-4 h-4 rounded-full bg-[#C04D4A]/10 text-[#C04D4A] flex items-center justify-center text-[10px] font-bold shrink-0">
                                ✗
                              </span>
                            )}
                            <span
                              className={clsx(
                                'flex-1 text-xs',
                                step.status === 'running'
                                  ? 'text-slate-100 font-medium'
                                  : step.status === 'verified'
                                  ? 'text-slate-300'
                                  : 'text-slate-500'
                              )}
                            >
                              {step.label}
                            </span>
                            {step.toolName && (
                              <span className="text-[10px] text-slate-400 font-mono px-1.5 py-0.5 rounded bg-white/[0.04] border border-white/[0.06]">
                                {step.toolName}
                              </span>
                            )}
                          </div>
                          {step.observation && (
                            <div className="ml-6 text-[10px] font-mono text-slate-400 bg-white/[0.02] border-l-2 border-[#3E9B9E]/50 pl-2.5 py-1 rounded-r my-0.5">
                              <span className="text-[#3E9B9E] font-medium mr-1.5">Observation:</span>
                              <span>{step.observation}</span>
                            </div>
                          )}
                        </div>
                      );
                    })}
                  </div>

                  {/* Outcome Proof */}
                  {message.executionProgress.outcome && message.executionProgress.outcome !== message.text && (
                    <div className="mt-2 p-2.5 rounded-xl bg-[#43A077]/10 border border-[#43A077]/20 flex items-center gap-2 text-xs text-[#43A077] font-medium shadow-xs">
                      <CheckCircle2 className="w-4 h-4 shrink-0" />
                      <span className="leading-relaxed">{message.executionProgress.outcome}</span>
                    </div>
                  )}
                </div>
              )}

            {/* High-Risk Authorization Gate (Linear / Raycast Grade) */}
            {message.approvalRequest && !message.approvalDecision && (
              <ApprovalCard
                approvalRequest={message.approvalRequest}
                onApprove={() => onApprove(message.id)}
                onDeny={() => onDeny(message.id)}
                isLoading={isActionLoading}
              />
            )}

            {/* Recorded Decision State */}
            {message.approvalDecision && (
              <div
                className={clsx(
                  'p-3 rounded-xl border text-xs flex items-center justify-between shadow-xs transition-all',
                  message.approvalDecision === 'APPROVE'
                    ? 'bg-[#43A077]/10 border-[#43A077]/30 text-[#43A077]'
                    : 'bg-[#14171F] border-white/[0.08] text-slate-400'
                )}
              >
                <div className="flex items-center gap-2.5">
                  {message.approvalDecision === 'APPROVE' ? (
                    <CheckCircle2 className="w-4 h-4 text-[#43A077]" />
                  ) : (
                    <XCircle className="w-4 h-4 text-slate-400" />
                  )}
                  <span className="font-semibold text-xs">
                    {message.approvalDecision === 'APPROVE'
                      ? 'Action Authorized — Execution Verified by Supervisor'
                      : 'Action Denied — Target Protected & Preserved'}
                  </span>
                </div>
                <span className="text-[10px] font-mono text-slate-500 uppercase tracking-wider">
                  Audit Logged
                </span>
              </div>
            )}

            {/* Error and Recovery */}
            {message.errorDetails && (
              <div className="p-3.5 rounded-xl bg-[#C04D4A]/10 border border-[#C04D4A]/30 flex flex-col gap-2 text-xs shadow-xs">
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
                  <p className="text-slate-400 text-[11px] font-mono">
                    Suggestion: {message.errorDetails.suggestedRecovery}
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

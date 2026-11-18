import React, { useState, useEffect } from 'react';
import { Task } from '@/types/task';
import { ApprovalRequest } from '@/types/approval';
import { Card } from '@/components/primitives/Card/Card';
import { TaskStatePill } from '@/components/primitives/StatusPill/StatusPill';
import {
  Pause,
  Play,
  XSquare,
  Clock,
  CheckCircle2,
  XCircle,
  RotateCcw,
  ChevronDown,
  ChevronUp,
} from 'lucide-react';

export interface TaskCardProps {
  task: Task;
  approvalRequest?: ApprovalRequest;
  onApprovalDecision?: (approvalId: string, decision: 'APPROVE' | 'DENY') => Promise<void>;
  onPause?: (taskId: string) => Promise<void> | void;
  onResume?: (taskId: string) => Promise<void> | void;
  onCancel?: (taskId: string) => Promise<void> | void;
  onRetry?: (task: Task) => void;
  isLoading?: boolean;
}

export const TaskCard: React.FC<TaskCardProps> = ({
  task,
  approvalRequest,
  onApprovalDecision,
  onPause,
  onResume,
  onCancel,
  onRetry,
  isLoading = false,
}) => {
  const [elapsed, setElapsed] = useState(0);
  const [showAdvanced, setShowAdvanced] = useState(false);

  useEffect(() => {
    if (
      task.state !== 'RUNNING' &&
      task.state !== 'PLANNING' &&
      task.state !== 'WAITING_FOR_APPROVAL' &&
      task.state !== 'CANCELLING'
    ) {
      return;
    }
    const created = new Date(task.createdAt).getTime();
    setElapsed(Math.max(0, Math.floor((Date.now() - created) / 1000)));

    const timer = setInterval(() => {
      setElapsed((prev) => prev + 1);
    }, 1000);
    return () => clearInterval(timer);
  }, [task.createdAt, task.state]);

  const progressPercent =
    task.state === 'COMPLETED'
      ? 100
      : Math.min(100, Math.round(((task.currentStepIndex + 1) / task.totalSteps) * 100));

  return (
    <Card
      data-testid={`task-card-${task.id}`}
      variant="raised"
      className="flex flex-col gap-3.5 p-4 rounded-2xl bg-[#11141A] border border-white/[0.06] hover:border-white/[0.1] transition-all shadow-sm"
    >
      {/* Card Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2.5 border-b border-white/5 pb-3">
        <div className="flex items-center gap-2.5 flex-wrap">
          <TaskStatePill state={task.state} />
          {(task.state === 'RUNNING' || task.state === 'PLANNING' || task.state === 'CANCELLING') && (
            <span className="text-xs font-mono text-slate-400 flex items-center gap-1">
              <Clock className="w-3 h-3" />
              {elapsed}s elapsed
            </span>
          )}
        </div>

        {/* Task Control Buttons */}
        <div className="flex items-center gap-2">
          {task.state === 'RUNNING' && (
            <button
              disabled={isLoading}
              onClick={() => onPause?.(task.id)}
              className="px-2.5 py-1 rounded-lg bg-white/[0.04] hover:bg-white/[0.08] text-slate-300 text-xs font-medium flex items-center gap-1.5 transition-colors cursor-pointer whitespace-nowrap shrink-0"
            >
              <Pause className="w-3.5 h-3.5" />
              <span>Pause</span>
            </button>
          )}

          {task.state === 'PAUSED' && (
            <button
              disabled={isLoading}
              onClick={() => onResume?.(task.id)}
              className="px-2.5 py-1 rounded-lg bg-[#3E9B9E] hover:bg-[#4EAAB0] text-[#0B0D11] text-xs font-semibold flex items-center gap-1.5 transition-colors cursor-pointer whitespace-nowrap shrink-0"
            >
              <Play className="w-3.5 h-3.5" />
              <span>Resume</span>
            </button>
          )}

          {(task.state === 'RUNNING' || task.state === 'PAUSED') && (
            <button
              disabled={isLoading}
              onClick={() => onCancel?.(task.id)}
              className="px-2.5 py-1 rounded-lg bg-white/[0.04] hover:bg-[#C04D4A]/15 text-slate-400 hover:text-[#C04D4A] text-xs font-medium flex items-center gap-1.5 transition-colors cursor-pointer whitespace-nowrap shrink-0"
            >
              <XSquare className="w-3.5 h-3.5" />
              <span>Cancel</span>
            </button>
          )}

          {(task.state === 'FAILED' || task.state === 'DENIED') && onRetry && (
            <button
              disabled={isLoading}
              onClick={() => onRetry(task)}
              className="px-2.5 py-1 rounded-lg bg-white/[0.04] hover:bg-white/[0.08] text-slate-300 text-xs font-medium flex items-center gap-1.5 transition-colors cursor-pointer whitespace-nowrap shrink-0"
            >
              <RotateCcw className="w-3.5 h-3.5" />
              <span>Retry Task</span>
            </button>
          )}
        </div>
      </div>

      {/* Task Instruction */}
      <div className="space-y-2">
        <h3 className="text-sm font-semibold text-slate-100">{task.instruction}</h3>

        {/* Human-Centered Phase Description */}
        <div className="text-xs text-slate-300" data-testid="task-progress-subtitle">
          {task.state === 'COMPLETED' ? (
            <>
              <span className="text-slate-400 font-mono text-[11px] mr-2">
                {`Step ${task.steps.length} of ${task.steps.length}:`}
              </span>
              <span>All steps verified</span>
            </>
          ) : (
            <>
              <span className="text-slate-400 font-mono text-[11px] mr-2">
                {`Step ${Math.min(task.currentStepIndex + 1, task.totalSteps)} of ${task.totalSteps}:`}
              </span>
              <span>
                {task.steps[Math.min(task.currentStepIndex, task.steps.length - 1)]?.description ||
                  (task.state === 'FAILED' ? 'Execution stopped' : 'Processing task')}
              </span>
            </>
          )}
        </div>

        {/* Unified Approval Surface: Integrated Human Decision Gate */}
        {task.state === 'WAITING_FOR_APPROVAL' && (
          <div className="p-3.5 rounded-xl bg-[#171B23] border border-[#D98938]/30 space-y-2.5 my-1 shadow-sm">
            <div className="flex items-center gap-2">
              <div className="w-1.5 h-1.5 rounded-full bg-[#D98938]" />
              <span className="text-xs font-semibold text-[#D98938]">Decision Required</span>
              <span className="text-[10px] text-slate-400 font-mono ml-auto">high-risk</span>
            </div>

            <p className="text-xs text-slate-200 leading-relaxed font-sans">
              {approvalRequest?.irreversibilityNotice || 'This file will be permanently deleted from local storage. File will bypass the Recycle Bin.'}
            </p>

            {approvalRequest?.target && (
              <div className="p-2 rounded-lg bg-[#0B0D11] border border-white/[0.04] text-[11px] font-mono text-slate-300 truncate">
                <span className="text-slate-500 mr-2">Target:</span>{approvalRequest.target}
              </div>
            )}

            <div className="flex items-center justify-end gap-2 pt-1 border-t border-white/[0.04]">
              <button
                disabled={isLoading}
                onClick={() => onApprovalDecision ? onApprovalDecision(approvalRequest?.id || 'appr-01', 'DENY') : onCancel?.(task.id)}
                className="px-3.5 py-1.5 rounded-lg bg-white/[0.04] hover:bg-white/[0.08] text-slate-300 text-xs font-medium transition-colors cursor-pointer whitespace-nowrap shrink-0"
              >
                Cancel
              </button>
              <button
                disabled={isLoading}
                onClick={() => onApprovalDecision ? onApprovalDecision(approvalRequest?.id || 'appr-01', 'APPROVE') : null}
                className="px-4 py-1.5 rounded-lg bg-[#D98938] hover:bg-[#E59747] text-[#0B0D11] text-xs font-semibold tracking-tight transition-colors shadow-sm cursor-pointer whitespace-nowrap shrink-0"
              >
                {isLoading ? 'Processing...' : 'Delete file'}
              </button>
            </div>
          </div>
        )}

        {/* Progress Bar */}
        {(task.state === 'RUNNING' || task.state === 'PLANNING' || task.state === 'PAUSED') && (
          <div className="space-y-1 pt-1">
            <div className="w-full bg-[#0B0D11] h-1.5 rounded-full overflow-hidden border border-white/[0.06]">
              <div
                className="bg-[#3E9B9E] h-full rounded-full transition-all duration-300"
                style={{ width: `${progressPercent}%` }}
              />
            </div>
          </div>
        )}

        {/* 5-Phase Verified Execution Progression Road */}
        {!(task.state === 'WAITING_FOR_APPROVAL' && task.steps.length === 1) && (
          <div className="pt-2 space-y-1.5">
            <span className="text-[11px] font-medium text-slate-400 block">
              Execution steps
            </span>
            <div className="space-y-1">
              {task.steps.map((step, idx) => (
                <div
                  key={step.id || `task-step-${idx}`}
                  className="flex flex-col gap-1 text-xs py-1.5 px-2.5 rounded-lg bg-[#0B0D11]/60 border border-white/[0.04] animate-fade-in"
                >
                  <div className="flex items-center justify-between">
                    <div className="flex items-center gap-2 text-[11px]">
                      {step.status === 'verified' && (
                        <span className="text-[#43A077] font-bold">✓</span>
                      )}
                      {step.status === 'running' && (
                        <span className="text-[#3E9B9E] animate-spin">●</span>
                      )}
                      {step.status === 'pending' && (
                        <span className="text-slate-600">○</span>
                      )}
                      {step.status === 'failed' && (
                        <span className="text-[#C04D4A] font-bold">✗</span>
                      )}
                      <span className={step.status === 'running' ? 'text-slate-100 font-medium' : 'text-slate-300'}>
                        {step.description}
                      </span>
                    </div>
                    {step.toolName && (
                      <span className="text-[10px] font-mono text-slate-500">{step.toolName}</span>
                    )}
                  </div>
                  {step.verificationOutcome && (
                    <div className="ml-5 text-[10px] font-mono text-slate-400 border-l border-[#43A077]/40 pl-2 py-0.5">
                      <span className="text-[#43A077] font-medium mr-1.5">Observation:</span>
                      {step.verificationOutcome}
                    </div>
                  )}
                </div>
              ))}
            </div>
          </div>
        )}

        {/* Verified Outcome Summary */}
        {task.outcome && (
          <div className="p-3 rounded-xl bg-[#43A077]/10 border border-[#43A077]/30 text-xs space-y-1">
            <div className="flex items-center gap-1.5 text-[#43A077] font-semibold">
              <CheckCircle2 className="w-4 h-4 shrink-0" />
              <span>Verified Result:</span>
            </div>
            <p className="text-slate-200 pl-5 leading-relaxed">{task.outcome.summary}</p>
          </div>
        )}

        {/* Sanitized Failure Notice */}
        {task.error && (
          <div className="p-3 rounded-xl bg-[#C04D4A]/10 border border-[#C04D4A]/30 text-xs space-y-1">
            <div className="flex items-center gap-1.5 text-[#C04D4A] font-semibold">
              <XCircle className="w-4 h-4 shrink-0" />
              <span>Interrupted: {task.error.message}</span>
            </div>
            {task.error.suggestedAction && (
              <p className="text-slate-400 pl-5 text-[11px]">
                Recovery: {task.error.suggestedAction}
              </p>
            )}
          </div>
        )}

        {/* Progressive Disclosure: Advanced Details Toggle */}
        <div className="pt-2 border-t border-white/5">
          <button
            onClick={() => setShowAdvanced(!showAdvanced)}
            className="text-[11px] font-mono text-slate-500 hover:text-slate-300 flex items-center gap-1 transition-colors"
          >
            {showAdvanced ? <ChevronUp className="w-3 h-3" /> : <ChevronDown className="w-3 h-3" />}
            <span>{showAdvanced ? 'Hide technical specifications' : 'Show technical specifications'}</span>
          </button>

          {showAdvanced && (
            <div className="mt-2.5 p-3 rounded-xl bg-[#0B0D11] border border-white/[0.06] text-[10px] font-mono text-slate-400 space-y-1 animate-fade-in">
              <div>Task ID: {task.id}</div>
              <div>Assigned Specialist: {task.activeRole}</div>
              <div>Execution Sandbox: Deterministic Local Python Subprocess</div>
              <div>Current Tool: {task.steps[task.currentStepIndex]?.toolName || 'none'}</div>
              <div>Created: {new Date(task.createdAt).toLocaleString()}</div>
            </div>
          )}
        </div>
      </div>
    </Card>
  );
};

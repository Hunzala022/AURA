import React, { useState } from 'react';
import { useBackend } from '@/adapters/backendContext';
import { useQuery } from '@tanstack/react-query';
import { Tabs } from '@/components/primitives/Tabs/Tabs';
import { TaskCard } from '@/features/tasks/TaskCard';
import { ApprovalCenter } from '@/features/tasks/ApprovalCenter';
import { useUiStore } from '@/store/uiStore';
import {
  ListTodo,
  Activity,
  Plus,
} from 'lucide-react';
import { Task } from '@/types/task';

export const TasksPage: React.FC = () => {
  const backend = useBackend();
  const { addToast, setCurrentRoute } = useUiStore();
  const [activeTab, setActiveTab] = useState('all');

  // Queries
  const historyQuery = useQuery({
    queryKey: ['tasks-history'],
    queryFn: () => backend.get_history(50, 0),
    refetchInterval: 2500,
  });

  const approvalsQuery = useQuery({
    queryKey: ['tasks-approvals'],
    queryFn: () => backend.pending_approvals(),
    refetchInterval: 2500,
  });

  const rawTasks = historyQuery.data?.tasks ?? [];
  const tasks = Array.from(new Map(rawTasks.map((t) => [t.id, t])).values());
  const approvals = approvalsQuery.data ?? [];

  const activeCount = tasks.filter(
    (t) =>
      t.state === 'RUNNING' ||
      t.state === 'PLANNING' ||
      t.state === 'QUEUED' ||
      t.state === 'CANCELLING' ||
      (t.state as string) === 'VERIFYING'
  ).length;
  const waitingApprovalCount = Math.max(
    approvals.length,
    tasks.filter((t) => t.state === 'WAITING_FOR_APPROVAL').length
  );
  const completedCount = tasks.filter((t) => t.state === 'COMPLETED').length;
  const failedCount = tasks.filter((t) => t.state === 'FAILED' || t.state === 'CANCELLED' || t.state === 'DENIED').length;

  const handlePause = async (taskId: string) => {
    const res = await backend.pause_task(taskId);
    historyQuery.refetch();
    addToast({
      type: res.success ? 'info' : 'warning',
      title: res.success ? 'Task Paused' : 'Action Failed',
      message: res.message,
    });
  };

  const handleResume = async (taskId: string) => {
    const res = await backend.resume_task(taskId);
    historyQuery.refetch();
    addToast({
      type: res.success ? 'info' : 'warning',
      title: res.success ? 'Task Resumed' : 'Action Failed',
      message: res.message,
    });
  };

  const handleCancel = async (taskId: string) => {
    await backend.cancel_task(taskId);
    historyQuery.refetch();
    addToast({
      type: 'warning',
      title: 'Cancelling Safely',
      message: 'Unwinding current atomic tool before stopping...',
    });
  };

  const handleApprovalDecision = async (approvalId: string, decision: 'APPROVE' | 'DENY') => {
    await backend.submit_approval(approvalId, decision);
    approvalsQuery.refetch();
    historyQuery.refetch();
    addToast({
      type: decision === 'APPROVE' ? 'success' : 'attention',
      title: decision === 'APPROVE' ? 'Action Approved' : 'Action Denied',
      message: 'Decision registered with deterministic control plane.',
    });
  };

  const handleRetryTask = async (task: Task) => {
    await backend.submit_task(task.instruction);
    historyQuery.refetch();
    addToast({
      type: 'info',
      title: 'Task Re-submitted',
      message: `Retrying: "${task.instruction.slice(0, 40)}..."`,
    });
  };

  // Filter tasks based on activeTab
  const filteredTasks = tasks.filter((t) => {
    if (activeTab === 'all') return true;
    if (activeTab === 'waiting') return t.state === 'WAITING_FOR_APPROVAL';
    if (activeTab === 'active') {
      return (
        t.state === 'RUNNING' ||
        t.state === 'PLANNING' ||
        t.state === 'QUEUED' ||
        t.state === 'PAUSED' ||
        t.state === 'CANCELLING' ||
        (t.state as string) === 'VERIFYING'
      );
    }
    if (activeTab === 'completed') return t.state === 'COMPLETED';
    if (activeTab === 'failed') {
      return t.state === 'FAILED' || t.state === 'CANCELLED' || t.state === 'DENIED';
    }
    return true;
  });

  return (
    <div className="flex flex-col gap-5 max-w-4xl mx-auto py-2 font-sans animate-fade-in text-slate-100">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 pb-3 border-b border-white/[0.06]">
        <div>
          <div className="flex items-center gap-2">
            <ListTodo className="w-4 h-4 text-[#3E9B9E]" />
            <h1 className="text-base font-semibold text-slate-100">Tasks & approvals</h1>
          </div>
          <p className="text-xs text-slate-400 mt-0.5">
            Verified execution progression, tool outcomes, and human authorization gates
          </p>
        </div>

        <button
          onClick={() => setCurrentRoute('chat')}
          className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-[#3E9B9E] hover:bg-[#4EAAB0] text-[#0B0D11] text-xs font-semibold shadow-xs cursor-pointer transition-colors self-start sm:self-auto"
        >
          <Plus className="w-3.5 h-3.5" />
          <span>New Task</span>
        </button>
      </div>

      {/* Quick Status Metrics Row */}
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
        <div className="p-3 rounded-xl bg-[#11141A] border border-white/[0.04] flex flex-col gap-0.5" data-testid="metric-total-tasks">
          <span className="text-xs text-slate-400 font-medium">Total tasks</span>
          <span className="text-lg font-semibold font-mono text-slate-100">{tasks.length}</span>
        </div>

        <div className="p-3 rounded-xl bg-[#11141A] border border-white/[0.04] flex flex-col gap-0.5" data-testid="metric-in-flight">
          <span className="text-xs text-slate-400 font-medium">In flight</span>
          <span className="text-lg font-semibold font-mono text-[#3E9B9E]">{activeCount}</span>
        </div>

        <div className="p-3 rounded-xl bg-[#11141A] border border-white/[0.04] flex flex-col gap-0.5" data-testid="metric-awaiting-approval">
          <span className="text-xs text-slate-400 font-medium">Awaiting approval</span>
          <span className="text-lg font-semibold font-mono text-[#D98938]">{waitingApprovalCount}</span>
        </div>

        <div className="p-3 rounded-xl bg-[#11141A] border border-white/[0.04] flex flex-col gap-0.5" data-testid="metric-completed">
          <span className="text-xs text-slate-400 font-medium">Completed</span>
          <span className="text-lg font-semibold font-mono text-[#43A077]">{completedCount}</span>
        </div>
      </div>

      {/* Navigation Tabs */}
      <div className="overflow-x-auto">
        <Tabs
          tabs={[
            { id: 'all', label: 'All Tasks', badge: tasks.length },
            {
              id: 'waiting',
              label: 'Waiting Approval',
              badge: waitingApprovalCount > 0 ? waitingApprovalCount : undefined,
            },
            { id: 'active', label: 'Active', badge: activeCount > 0 ? activeCount : undefined },
            { id: 'completed', label: 'Completed', badge: completedCount > 0 ? completedCount : undefined },
            { id: 'failed', label: 'Failed & Cancelled', badge: failedCount > 0 ? failedCount : undefined },
          ]}
          activeTabId={activeTab}
          onTabChange={setActiveTab}
        />
      </div>

      {/* Dedicated Approval Center Section for orphan approvals (if any) */}
      {(() => {
        const orphanApprovals = approvals.filter((a) => !tasks.some((t) => t.id === a.taskId));
        return orphanApprovals.length > 0 && (activeTab === 'all' || activeTab === 'waiting') ? (
          <ApprovalCenter
            approvals={orphanApprovals}
            onDecision={handleApprovalDecision}
          />
        ) : null;
      })()}

      {/* Filtered Tasks List */}
      <div className="flex flex-col gap-3.5">
        {filteredTasks.length === 0 ? (
          <div className="py-16 flex flex-col items-center justify-center text-center text-text-muted">
            <Activity className="w-10 h-10 text-text-disabled mb-2 opacity-60" />
            <p className="text-sm font-semibold text-text-secondary">No Tasks in View</p>
            <p className="text-xs max-w-sm mt-1">
              There are no tasks matching the <strong className="text-text-primary capitalize">{activeTab}</strong> filter.
            </p>
          </div>
        ) : (
          filteredTasks.map((task) => (
            <TaskCard
              key={task.id}
              task={task}
              approvalRequest={approvals.find((a) => a.taskId === task.id || (task.state === 'WAITING_FOR_APPROVAL' && a.id === approvals[0]?.id))}
              onApprovalDecision={handleApprovalDecision}
              onPause={handlePause}
              onResume={handleResume}
              onCancel={handleCancel}
              onRetry={handleRetryTask}
            />
          ))
        )}
      </div>
    </div>
  );
};

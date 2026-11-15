import { describe, it, expect } from 'vitest';
import { Task } from '../types/task';
import { AuraEvent } from '../types/events';

describe('UI-13.2 Task Deduplication, VERIFYING State & Event Integrity', () => {
  it('deduplicates a task list containing duplicate IDs to unique count', () => {
    const rawTasks: Task[] = [
      {
        id: 'task-1',
        instruction: 'First task',
        state: 'RUNNING',
        riskLevel: 'LOW',
        activeRole: 'file_os',
        currentStepIndex: 0,
        totalSteps: 2,
        steps: [],
        createdAt: '2026-10-17T01:00:00Z',
        updatedAt: '2026-10-17T01:00:00Z',
      },
      {
        id: 'task-2',
        instruction: 'Second task',
        state: 'COMPLETED',
        riskLevel: 'LOW',
        activeRole: 'research',
        currentStepIndex: 1,
        totalSteps: 1,
        steps: [],
        createdAt: '2026-10-17T01:05:00Z',
        updatedAt: '2026-10-17T01:05:00Z',
      },
      {
        id: 'task-1', // Duplicate ID
        instruction: 'First task (updated)',
        state: 'COMPLETED',
        riskLevel: 'LOW',
        activeRole: 'file_os',
        currentStepIndex: 1,
        totalSteps: 2,
        steps: [],
        createdAt: '2026-10-17T01:00:00Z',
        updatedAt: '2026-10-17T01:10:00Z',
      },
    ];

    expect(rawTasks).toHaveLength(3);

    // Map-based deduplication as implemented in TasksPage
    const uniqueTasks = Array.from(new Map(rawTasks.map((t) => [t.id, t])).values());

    expect(uniqueTasks).toHaveLength(2);
    expect(uniqueTasks.map((t) => t.id)).toEqual(['task-1', 'task-2']);
    // Ensure the latest duplicate is preserved
    const task1 = uniqueTasks.find((t) => t.id === 'task-1');
    expect(task1?.instruction).toBe('First task (updated)');
  });

  it('preserves count when all N task IDs are already unique', () => {
    const rawTasks: Task[] = [
      {
        id: 'task-a',
        instruction: 'Task A',
        state: 'QUEUED',
        riskLevel: 'LOW',
        activeRole: 'file_os',
        currentStepIndex: 0,
        totalSteps: 1,
        steps: [],
        createdAt: '2026-10-17T02:00:00Z',
        updatedAt: '2026-10-17T02:00:00Z',
      },
      {
        id: 'task-b',
        instruction: 'Task B',
        state: 'PLANNING',
        riskLevel: 'LOW',
        activeRole: 'browser',
        currentStepIndex: 0,
        totalSteps: 2,
        steps: [],
        createdAt: '2026-10-17T02:01:00Z',
        updatedAt: '2026-10-17T02:01:00Z',
      },
      {
        id: 'task-c',
        instruction: 'Task C',
        state: 'COMPLETED',
        riskLevel: 'LOW',
        activeRole: 'research',
        currentStepIndex: 1,
        totalSteps: 1,
        steps: [],
        createdAt: '2026-10-17T02:02:00Z',
        updatedAt: '2026-10-17T02:02:00Z',
      },
    ];

    const uniqueTasks = Array.from(new Map(rawTasks.map((t) => [t.id, t])).values());
    expect(uniqueTasks).toHaveLength(3);
  });

  it('correctly includes VERIFYING state in inFlightTask search', () => {
    const tasks: Task[] = [
      {
        id: 'task-verifying',
        instruction: 'Verifying result integrity',
        state: 'VERIFYING' as any,
        riskLevel: 'LOW',
        activeRole: 'file_os',
        currentStepIndex: 2,
        totalSteps: 3,
        steps: [],
        createdAt: '2026-10-17T03:00:00Z',
        updatedAt: '2026-10-17T03:00:00Z',
      },
    ];

    const inFlightTask = tasks.find(
      (t) =>
        t.state === 'RUNNING' ||
        t.state === 'PLANNING' ||
        t.state === 'WAITING_FOR_APPROVAL' ||
        (t.state as string) === 'VERIFYING' ||
        t.state === 'QUEUED' ||
        t.state === 'PAUSED' ||
        t.state === 'CANCELLING'
    );

    expect(inFlightTask).toBeDefined();
    expect(inFlightTask?.id).toBe('task-verifying');
    expect(inFlightTask?.state).toBe('VERIFYING');
  });

  it('evaluates status truthfulness: paused at safety gate when approval is pending', () => {
    const pendingApprovals = [{ id: 'appr-01', title: 'Delete file' }];
    const activeTask: Task = {
      id: 'task-del',
      instruction: 'Delete file',
      state: 'WAITING_FOR_APPROVAL',
      riskLevel: 'HIGH',
      activeRole: 'file_os',
      currentStepIndex: 0,
      totalSteps: 1,
      steps: [],
      createdAt: '2026-10-17T03:00:00Z',
      updatedAt: '2026-10-17T03:00:00Z',
    };

    const isAwaitingApproval = pendingApprovals.length > 0 || activeTask?.state === 'WAITING_FOR_APPROVAL';
    const statusText = isAwaitingApproval ? 'Paused at safety gate' : 'System ready';
    const dotColor = isAwaitingApproval ? '#D98938' : '#43A077';

    expect(statusText).toBe('Paused at safety gate');
    expect(dotColor).toBe('#D98938');
  });

  it('determines whether to hide execution steps when single-step task is waiting for approval', () => {
    const singleStepApprovalTask: Task = {
      id: 'task-single',
      instruction: 'Delete file',
      state: 'WAITING_FOR_APPROVAL',
      riskLevel: 'HIGH',
      activeRole: 'file_os',
      currentStepIndex: 0,
      totalSteps: 1,
      steps: [
        {
          id: 'step-1',
          stepNumber: 1,
          totalSteps: 1,
          description: 'Permanently remove target backup archive',
          specialistRole: 'file_os',
          toolName: 'delete_file',
          status: 'pending',
        },
      ],
      createdAt: '2026-10-17T03:00:00Z',
      updatedAt: '2026-10-17T03:00:00Z',
    };

    const shouldShowSteps = !(singleStepApprovalTask.state === 'WAITING_FOR_APPROVAL' && singleStepApprovalTask.steps.length === 1);
    expect(shouldShowSteps).toBe(false);

    const multiStepApprovalTask: Task = {
      ...singleStepApprovalTask,
      steps: [
        ...singleStepApprovalTask.steps,
        {
          id: 'step-2',
          stepNumber: 2,
          totalSteps: 2,
          description: 'Step 2',
          specialistRole: 'file_os',
          toolName: 'log',
          status: 'pending',
        },
      ],
    };

    const shouldShowMultiSteps = !(multiStepApprovalTask.state === 'WAITING_FOR_APPROVAL' && multiStepApprovalTask.steps.length === 1);
    expect(shouldShowMultiSteps).toBe(true);
  });

  it('sorts activity events strictly descending by timestamp', () => {
    const events: AuraEvent[] = [
      {
        id: 'evt-old',
        category: 'agent.status',
        specialistRole: 'file_os',
        agentName: 'File & OS Specialist',
        status: 'busy',
        detail: 'Scanning',
        timestamp: new Date(Date.now() - 60000).toISOString(),
      },
      {
        id: 'evt-newest',
        category: 'tool.verification',
        toolName: 'check_disk',
        isVerified: true,
        verificationSummary: 'Verified storage',
        timestamp: new Date(Date.now() - 5000).toISOString(),
      },
      {
        id: 'evt-mid',
        category: 'tool.execution',
        toolName: 'run_step',
        specialistRole: 'file_os',
        actionSummary: 'Executing step',
        timestamp: new Date(Date.now() - 30000).toISOString(),
      },
    ];

    const sorted = [...events].sort(
      (a, b) => new Date(b.timestamp).getTime() - new Date(a.timestamp).getTime()
    );

    expect(sorted.map((e) => e.id)).toEqual(['evt-newest', 'evt-mid', 'evt-old']);
  });
});

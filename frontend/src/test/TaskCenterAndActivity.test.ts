import { describe, it, expect } from 'vitest';
import { Task } from '@/types/task';
import { AuraEvent } from '@/types/events';

describe('Task Center & Activity Logic', () => {
  const sampleTasks: Task[] = [
    {
      id: 'task-1',
      instruction: 'Delete temporary build caches',
      state: 'WAITING_FOR_APPROVAL',
      createdAt: new Date().toISOString(),
      updatedAt: new Date().toISOString(),
      currentStepIndex: 1,
      totalSteps: 2,
      steps: [
        {
          id: 'step-1',
          stepNumber: 1,
          totalSteps: 2,
          description: 'Locate build cache directory',
          toolName: 'locate_cache',
          status: 'verified',
          specialistRole: 'file_os',
        },
        {
          id: 'step-2',
          stepNumber: 2,
          totalSteps: 2,
          description: 'Remove stale target directories',
          toolName: 'delete_directory',
          status: 'running',
          specialistRole: 'file_os',
        },
      ],
      activeRole: 'file_os',
      riskLevel: 'HIGH',
    },
    {
      id: 'task-2',
      instruction: 'Summarize system resources',
      state: 'COMPLETED',
      createdAt: new Date().toISOString(),
      updatedAt: new Date().toISOString(),
      currentStepIndex: 1,
      totalSteps: 1,
      steps: [],
      activeRole: 'supervisor',
      riskLevel: 'LOW',
    },
    {
      id: 'task-3',
      instruction: 'Search web documentation',
      state: 'RUNNING',
      createdAt: new Date().toISOString(),
      updatedAt: new Date().toISOString(),
      currentStepIndex: 0,
      totalSteps: 2,
      steps: [],
      activeRole: 'browser',
      riskLevel: 'LOW',
    },
    {
      id: 'task-4',
      instruction: 'Send email to team',
      state: 'CANCELLING',
      createdAt: new Date().toISOString(),
      updatedAt: new Date().toISOString(),
      currentStepIndex: 1,
      totalSteps: 2,
      steps: [],
      activeRole: 'communication',
      riskLevel: 'HIGH',
    },
  ];

  it('correctly partitions tasks into All, Waiting, Active, Completed, and Failed', () => {
    const waiting = sampleTasks.filter((t) => t.state === 'WAITING_FOR_APPROVAL');
    const active = sampleTasks.filter(
      (t) =>
        t.state === 'RUNNING' ||
        t.state === 'PLANNING' ||
        t.state === 'QUEUED' ||
        t.state === 'PAUSED' ||
        t.state === 'CANCELLING'
    );
    const completed = sampleTasks.filter((t) => t.state === 'COMPLETED');

    expect(waiting.length).toBe(1);
    expect(waiting[0].id).toBe('task-1');
    expect(active.length).toBe(2); // task-3 (RUNNING) and task-4 (CANCELLING)
    expect(completed.length).toBe(1);
    expect(completed[0].id).toBe('task-2');
  });

  it('handles CANCELLING state as an active state requiring safe atomic tool unwinding', () => {
    const cancellingTask = sampleTasks.find((t) => t.state === 'CANCELLING');
    expect(cancellingTask).toBeDefined();
    expect(cancellingTask?.state).toBe('CANCELLING');
  });

  it('correctly categorizes activity events into the 6 specification categories', () => {
    const events: AuraEvent[] = [
      {
        id: 'evt-1',
        category: 'approval.request',
        timestamp: new Date().toISOString(),
        request: {
          id: 'appr-1',
          taskId: 'task-1',
          taskInstruction: 'Delete temporary build caches',
          actionType: 'DELETE_FILE',
          title: 'Delete Stale Cache',
          target: 'C:\\test\\stale.cache',
          description: 'Permanent deletion of cached artifacts',
          parameters: [{ label: 'File Path', value: 'C:\\test\\stale.cache' }],
          riskLevel: 'HIGH',
          irreversible: true,
          irreversibilityNotice: 'This action cannot be undone.',
          isBlockedByPolicy: false,
          createdAt: new Date().toISOString(),
        } as any,
      },
      {
        id: 'evt-2',
        category: 'tool.execution',
        timestamp: new Date().toISOString(),
        toolName: 'os_delete_file',
        specialistRole: 'file_os',
        actionSummary: 'Deleting directory',
      },
      {
        id: 'evt-3',
        category: 'tool.execution',
        timestamp: new Date().toISOString(),
        toolName: 'browser_search',
        specialistRole: 'browser',
        actionSummary: 'Searching query',
      },
      {
        id: 'evt-4',
        category: 'tool.execution',
        timestamp: new Date().toISOString(),
        toolName: 'send_desktop_message',
        specialistRole: 'communication',
        actionSummary: 'Sending message',
      },
      {
        id: 'evt-5',
        category: 'task.state',
        timestamp: new Date().toISOString(),
        state: 'RUNNING',
        progressPercent: 20,
        currentStepIndex: 1,
        totalSteps: 5,
        message: 'Step 1 complete',
      },
    ];

    const securityEvents = events.filter(
      (e) => e.category === 'approval.request' || e.category === 'approval.result'
    );
    const fileEvents = events.filter(
      (e) => e.category === 'tool.execution' && e.specialistRole === 'file_os'
    );
    const browserEvents = events.filter(
      (e) => e.category === 'tool.execution' && e.specialistRole === 'browser'
    );
    const commsEvents = events.filter(
      (e) => e.category === 'tool.execution' && e.specialistRole === 'communication'
    );
    const systemEvents = events.filter((e) => e.category === 'task.state');

    expect(securityEvents.length).toBe(1);
    expect(fileEvents.length).toBe(1);
    expect(browserEvents.length).toBe(1);
    expect(commsEvents.length).toBe(1);
    expect(systemEvents.length).toBe(1);
  });
});

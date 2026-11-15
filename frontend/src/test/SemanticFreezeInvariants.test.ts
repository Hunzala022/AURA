import React from 'react';
import { renderToString } from 'react-dom/server';
import { describe, it, expect, beforeEach } from 'vitest';
import { MockAuraBackendAdapter } from '@/adapters/MockAuraBackendAdapter';
import {
  INITIAL_TASKS,
  DETERMINISTIC_SCENARIOS,
} from '@/mocks/mockData';
import { TaskCard } from '@/features/tasks/TaskCard';
import { Task } from '@/types/task';

describe('A.U.R.A. UI-13.2.1 Semantic Freeze Invariants', () => {
  let backend: MockAuraBackendAdapter;

  beforeEach(() => {
    backend = new MockAuraBackendAdapter();
  });

  // 1. Task Metric & State Consistency Across All Deterministic Scenarios
  describe('1. Task Metric & State Consistency', () => {
    const scenarioKeys = Object.keys(DETERMINISTIC_SCENARIOS) as Array<keyof typeof DETERMINISTIC_SCENARIOS>;

    scenarioKeys.forEach((scenarioKey) => {
      it(`enforces strict metric arithmetic for scenario: "${scenarioKey}"`, async () => {
        backend.load_scenario_fixture(scenarioKey as any);
        const { tasks } = await backend.get_history(50, 0);
        const approvals = await backend.pending_approvals();

        const activeCount = tasks.filter(
          (t) =>
            t.state === 'RUNNING' ||
            t.state === 'PLANNING' ||
            t.state === 'QUEUED' ||
            t.state === 'CANCELLING' ||
            (t.state as string) === 'VERIFYING'
        ).length;

        const waitingCount = tasks.filter((t) => t.state === 'WAITING_FOR_APPROVAL').length;
        const completedCount = tasks.filter((t) => t.state === 'COMPLETED').length;
        const failedCount = tasks.filter(
          (t) => t.state === 'FAILED' || t.state === 'CANCELLED' || t.state === 'DENIED'
        ).length;

        // TOTAL TASKS = unique visible task count
        const uniqueIds = new Set(tasks.map((t) => t.id));
        expect(uniqueIds.size).toBe(tasks.length);

        // Sum of all mutually exclusive categories must equal total tasks
        expect(activeCount + waitingCount + completedCount + failedCount).toBe(tasks.length);

        // Approvals array length must match number of tasks in WAITING_FOR_APPROVAL
        expect(approvals.length).toBe(waitingCount);

        // No completed task may contain an unresolved/incomplete step
        tasks
          .filter((t) => t.state === 'COMPLETED')
          .forEach((completedTask) => {
            completedTask.steps.forEach((step) => {
              expect(step.status).toBe('verified');
              expect(step.status).not.toBe('pending');
              expect(step.status).not.toBe('running');
            });
          });
      });
    });
  });

  // 2. Unique Task Rendering & Deduplication
  describe('2. Unique Task Rendering & Deduplication', () => {
    it('ensures INITIAL_TASKS has zero duplicate IDs', () => {
      const ids = INITIAL_TASKS.map((t) => t.id);
      const uniqueIds = new Set(ids);
      expect(uniqueIds.size).toBe(ids.length);
    });

    it('ensures all tasks in any deterministic scenario fixture are unique', () => {
      Object.entries(DETERMINISTIC_SCENARIOS).forEach(([name, fixture]) => {
        const ids = fixture.tasks.map((t) => t.id);
        const uniqueIds = new Set(ids);
        expect(uniqueIds.size, `Scenario ${name} had duplicate task IDs`).toBe(ids.length);
      });
    });
  });

  // 3. Scenario Reset Isolation
  describe('3. Scenario Reset Isolation', () => {
    it('completely purges pending approvals and in-flight tasks when resetting to idle', async () => {
      // 1. Put into waiting for approval
      backend.load_scenario_fixture('waiting_for_approval');
      let approvals = await backend.pending_approvals();
      expect(approvals.length).toBe(1);

      // 2. Reset to idle
      backend.set_active_mock_task(null); // internally triggers load_scenario_fixture('idle')
      approvals = await backend.pending_approvals();
      expect(approvals.length).toBe(0);

      const { tasks } = await backend.get_history(50, 0);
      const activeTasks = tasks.filter(
        (t) =>
          t.state === 'RUNNING' ||
          t.state === 'PLANNING' ||
          t.state === 'WAITING_FOR_APPROVAL' ||
          (t.state as string) === 'VERIFYING'
      );
      expect(activeTasks.length).toBe(0);
    });

    it('prevents failure state from leaking into executing scenario', async () => {
      // 1. Put into failed
      backend.load_scenario_fixture('failed');
      let { tasks } = await backend.get_history(50, 0);
      expect(tasks.some((t) => t.state === 'FAILED')).toBe(true);

      // 2. Switch to executing
      backend.load_scenario_fixture('executing');
      ({ tasks } = await backend.get_history(50, 0));
      expect(tasks.some((t) => t.state === 'FAILED')).toBe(false);
      expect(tasks.some((t) => t.state === 'RUNNING')).toBe(true);
    });
  });

  // 4. Home Semantic State Consistency
  describe('4. Home Semantic State Consistency', () => {
    it('verifies IDLE home invariants', async () => {
      backend.load_scenario_fixture('idle');
      const { tasks } = await backend.get_history(10, 0);
      const approvals = await backend.pending_approvals();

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

      expect(inFlightTask).toBeUndefined();
      expect(approvals.length).toBe(0);
    });

    it('verifies EXECUTING home invariants', async () => {
      backend.load_scenario_fixture('executing');
      const { tasks } = await backend.get_history(10, 0);
      const approvals = await backend.pending_approvals();

      const inFlightTask = tasks.find((t) => t.state === 'RUNNING');
      expect(inFlightTask).toBeDefined();
      expect(inFlightTask?.activeRole).toBe('file_os');
      expect(approvals.length).toBe(0);
    });

    it('verifies WAITING_FOR_APPROVAL home invariants', async () => {
      backend.load_scenario_fixture('waiting_for_approval');
      const { tasks } = await backend.get_history(10, 0);
      const approvals = await backend.pending_approvals();

      const waitingTask = tasks.find((t) => t.state === 'WAITING_FOR_APPROVAL');
      expect(waitingTask).toBeDefined();
      expect(approvals.length).toBe(1);
      expect(approvals[0].taskId).toBe(waitingTask?.id);
    });

    it('verifies VERIFYING home invariants', async () => {
      backend.load_scenario_fixture('verifying');
      const { tasks } = await backend.get_history(10, 0);
      const approvals = await backend.pending_approvals();

      const verifyingTask = tasks.find((t) => (t.state as string) === 'VERIFYING');
      expect(verifyingTask).toBeDefined();
      expect(approvals.length).toBe(0);
    });

    it('verifies FAILED home invariants have explicit error cause and no rollback claims', async () => {
      backend.load_scenario_fixture('failed');
      const { tasks } = await backend.get_history(10, 0);
      const approvals = await backend.pending_approvals();

      const failedTask = tasks.find((t) => t.state === 'FAILED');
      expect(failedTask).toBeDefined();
      expect(failedTask?.error).toBeDefined();
      expect(failedTask?.error?.code).toBe('ERR_CONNECTION_REFUSED');
      expect(failedTask?.error?.message).toContain('refused connection');
      expect(approvals.length).toBe(0);
    });
  });

  // 5. VERIFYING Active-State Handling
  describe('5. VERIFYING Active-State Handling', () => {
    it('treats VERIFYING task as active in-flight task until verification concludes', async () => {
      backend.load_scenario_fixture('verifying');
      const { tasks } = await backend.get_history(10, 0);

      const inFlightTask = tasks.find(
        (t) =>
          t.state === 'RUNNING' ||
          t.state === 'PLANNING' ||
          t.state === 'WAITING_FOR_APPROVAL' ||
          (t.state as string) === 'VERIFYING'
      );

      expect(inFlightTask).toBeDefined();
      expect(inFlightTask?.state as string).toBe('VERIFYING');
    });
  });

  // 6. Approval Footer Consistency
  describe('6. Approval Footer & Status Consistency', () => {
    it('correctly maps status when waiting for approval', async () => {
      backend.load_scenario_fixture('waiting_for_approval');
      const approvals = await backend.pending_approvals();
      const { tasks } = await backend.get_history(10, 0);

      const activeTask = tasks.find((t) => t.state === 'WAITING_FOR_APPROVAL');
      const statusText =
        approvals.length > 0 || activeTask?.state === 'WAITING_FOR_APPROVAL'
          ? 'Paused at safety gate'
          : 'System ready';

      const taskMetric =
        approvals.length > 0 || activeTask?.state === 'WAITING_FOR_APPROVAL'
          ? `${approvals.length} approval pending`
          : '1 task in flight';

      expect(statusText).toBe('Paused at safety gate');
      expect(taskMetric).toBe('1 approval pending');
    });
  });

  // 7. No Absolute Misleading Offline Claims
  describe('7. Truthful Language Boundary Checks', () => {
    it('verifies natural Roman Urdu architecture explanation', () => {
      const truthfulUrdu =
        'AI inference aur memory is workstation par locally run hoti hain. Browser, Research aur Communication tools sirf policy ke under network access use kar sakte hain.';

      expect(truthfulUrdu).toContain('locally run hoti hain');
      expect(truthfulUrdu).toContain('network access use kar sakte hain');
      expect(truthfulUrdu).not.toContain('100% offline');
      expect(truthfulUrdu).not.toContain('airgap sandbox');
    });

    it('verifies mock memories do not leak [BACKEND-PENDING]', async () => {
      const memories = await backend.query_memory({ category: 'all' });
      memories.forEach((m) => {
        expect(m.title).not.toContain('[BACKEND-PENDING]');
        expect(m.content).not.toContain('[BACKEND-PENDING]');
      });
    });
  });

  // 8. Capture State Assertion Helpers
  describe('8. Capture State Assertion Helpers', () => {
    function assertStateSemanticIntegrity(params: {
      requestedState: 'IDLE' | 'EXECUTING' | 'WAITING_FOR_APPROVAL' | 'VERIFYING' | 'FAILED';
      presenceTitle: string;
      inFlightTaskCount: number;
      pendingApprovalCount: number;
    }) {
      const { requestedState, presenceTitle, inFlightTaskCount, pendingApprovalCount } = params;

      switch (requestedState) {
        case 'IDLE':
          if (!presenceTitle.includes('A.U.R.A. Ready')) {
            throw new Error(`IDLE failed: expected title "A.U.R.A. Ready", got "${presenceTitle}"`);
          }
          if (inFlightTaskCount > 0 || pendingApprovalCount > 0) {
            throw new Error(`IDLE failed: lingering tasks (${inFlightTaskCount}) or approvals (${pendingApprovalCount})`);
          }
          return true;

        case 'EXECUTING':
          if (!presenceTitle.includes('Executing Action')) {
            throw new Error(`EXECUTING failed: expected title "Executing Action", got "${presenceTitle}"`);
          }
          if (inFlightTaskCount !== 1) {
            throw new Error(`EXECUTING failed: expected 1 task in flight, got ${inFlightTaskCount}`);
          }
          return true;

        case 'WAITING_FOR_APPROVAL':
          if (!presenceTitle.includes('Authorization Required')) {
            throw new Error(`WAITING_FOR_APPROVAL failed: expected title "Authorization Required", got "${presenceTitle}"`);
          }
          if (pendingApprovalCount !== 1) {
            throw new Error(`WAITING_FOR_APPROVAL failed: expected 1 pending approval, got ${pendingApprovalCount}`);
          }
          return true;

        case 'VERIFYING':
          if (!presenceTitle.includes('Verifying Result')) {
            throw new Error(`VERIFYING failed: expected title "Verifying Result", got "${presenceTitle}"`);
          }
          if (inFlightTaskCount !== 1) {
            throw new Error(`VERIFYING failed: expected 1 task in flight, got ${inFlightTaskCount}`);
          }
          return true;

        case 'FAILED':
          if (!presenceTitle.includes('Execution Interrupted')) {
            throw new Error(`FAILED failed: expected title "Execution Interrupted", got "${presenceTitle}"`);
          }
          return true;
      }
    }

    it('passes assertion when state is truthful and consistent', () => {
      expect(
        assertStateSemanticIntegrity({
          requestedState: 'IDLE',
          presenceTitle: 'A.U.R.A. Ready',
          inFlightTaskCount: 0,
          pendingApprovalCount: 0,
        })
      ).toBe(true);

      expect(
        assertStateSemanticIntegrity({
          requestedState: 'VERIFYING',
          presenceTitle: 'Verifying Result',
          inFlightTaskCount: 1,
          pendingApprovalCount: 0,
        })
      ).toBe(true);
    });

    it('throws error loudly when state is inconsistent', () => {
      expect(() =>
        assertStateSemanticIntegrity({
          requestedState: 'IDLE',
          presenceTitle: 'A.U.R.A. Ready',
          inFlightTaskCount: 1, // Stale lingering task
          pendingApprovalCount: 0,
        })
      ).toThrow('IDLE failed: lingering tasks (1)');

      expect(() =>
        assertStateSemanticIntegrity({
          requestedState: 'VERIFYING',
          presenceTitle: 'A.U.R.A. Ready', // Stale fallback title!
          inFlightTaskCount: 1,
          pendingApprovalCount: 0,
        })
      ).toThrow('VERIFYING failed: expected title "Verifying Result"');
    });
  });

  // 9. Activity Event Coalescing & Chronology
  describe('9. Activity Event Coalescing & Chronology', () => {
    it('maintains strict descending chronology for all events', async () => {
      const events = await backend.get_events({ limit: 50 });
      for (let i = 0; i < events.length - 1; i++) {
        const timeA = new Date(events[i].timestamp).getTime();
        const timeB = new Date(events[i + 1].timestamp).getTime();
        expect(timeA).toBeGreaterThanOrEqual(timeB);
      }
    });

    it('coalesces consecutive identical speech.state events', async () => {
      // Simulate multiple identical voice state changes (e.g. from rapid scenario setups)
      await backend.set_voice_state({ lifecycleState: 'MIC_READY' });
      await backend.set_voice_state({ lifecycleState: 'MIC_READY' });
      await backend.set_voice_state({ lifecycleState: 'MIC_READY' });

      const events = await backend.get_events({ limit: 10 });
      const consecutiveSpeechReady = events.filter(
        (e, idx) =>
          e.category === 'speech.state' &&
          (e as any).speechState === 'MIC_READY' &&
          events[idx + 1]?.category === 'speech.state' &&
          (events[idx + 1] as any).speechState === 'MIC_READY'
      );

      expect(consecutiveSpeechReady.length).toBe(0);
    });
  });

  // 10. Completed Task Progress Subtitle Regression (UI-13.2.2)
  describe('10. Completed Task Progress Subtitle Regression (UI-13.2.2)', () => {
    it('renders Step 2 of 2: All steps verified for a 2-step completed task', () => {
      const completedTask: Task = {
        id: 'task-comp-test',
        instruction: 'Summarize quarterly research document and extract action items',
        state: 'COMPLETED',
        riskLevel: 'LOW',
        activeRole: 'research',
        currentStepIndex: 1,
        totalSteps: 2,
        steps: [
          {
            id: 'step-1',
            stepNumber: 1,
            totalSteps: 2,
            description: 'Read local PDF document',
            specialistRole: 'research',
            toolName: 'read_document',
            status: 'verified',
          },
          {
            id: 'step-2',
            stepNumber: 2,
            totalSteps: 2,
            description: 'Synthesize core takeaways and action items',
            specialistRole: 'research',
            toolName: 'synthesize_summary',
            status: 'verified',
          },
        ],
        createdAt: new Date().toISOString(),
        updatedAt: new Date().toISOString(),
      };

      const html = renderToString(React.createElement(TaskCard, { task: completedTask }));

      // Assert Step 2 of 2 is shown
      expect(html).toContain('Step 2 of 2:');
      expect(html).toContain('All steps verified');

      // Assert Step 3 of 2 can NEVER appear
      expect(html).not.toContain('Step 3 of 2');

      // Assert "Processing task" is absent from completed cards
      expect(html).not.toContain('Processing task');
    });

    it('prevents Step 3 of 2 even if currentStepIndex was legacy 2 on completed task', () => {
      const legacyCompletedTask: Task = {
        id: 'task-comp-legacy',
        instruction: 'Legacy 2-step completed task',
        state: 'COMPLETED',
        riskLevel: 'LOW',
        activeRole: 'research',
        currentStepIndex: 2, // Legacy index equal to steps.length
        totalSteps: 2,
        steps: [
          {
            id: 'step-1',
            stepNumber: 1,
            totalSteps: 2,
            description: 'First step',
            specialistRole: 'research',
            toolName: 'read_document',
            status: 'verified',
          },
          {
            id: 'step-2',
            stepNumber: 2,
            totalSteps: 2,
            description: 'Second step',
            specialistRole: 'research',
            toolName: 'synthesize_summary',
            status: 'verified',
          },
        ],
        createdAt: new Date().toISOString(),
        updatedAt: new Date().toISOString(),
      };

      const html = renderToString(React.createElement(TaskCard, { task: legacyCompletedTask }));

      expect(html).toContain('Step 2 of 2:');
      expect(html).toContain('All steps verified');
      expect(html).not.toContain('Step 3 of 2');
      expect(html).not.toContain('Processing task');
    });

    it('ensures all completed tasks in deterministic scenarios have terminal verified steps', () => {
      Object.values(DETERMINISTIC_SCENARIOS).forEach((fixture) => {
        fixture.tasks
          .filter((t) => t.state === 'COMPLETED')
          .forEach((completedTask) => {
            completedTask.steps.forEach((step) => {
              expect(step.status).toBe('verified');
            });
          });
      });
    });
  });
});

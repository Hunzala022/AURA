import { describe, it, expect } from 'vitest';
import { MockAuraBackendAdapter } from '../adapters/MockAuraBackendAdapter';
import { AuraEvent } from '../types';

describe('MockAuraBackendAdapter Contract & Behavior', () => {
  it('returns valid initial system health without errors', async () => {
    const adapter = new MockAuraBackendAdapter();
    const health = await adapter.health();

    expect(health).toBeDefined();
    expect(health.overallStatus).toBe('HEALTHY');
    expect(health.subsystems.aiCore).toBe('READY');
    expect(health.subsystems.security).toBe('READY');
    expect(health.subsystems.companion).toBe('NOT_CONNECTED');
    expect(health.resources.cpuUsagePercent).toBeGreaterThanOrEqual(0);
  });

  it('submits a standard task and transitions through deterministic lifecycle', async () => {
    const adapter = new MockAuraBackendAdapter();
    const receivedEvents: AuraEvent[] = [];
    const unsubscribe = adapter.subscribe_events((evt) => {
      receivedEvents.push(evt);
    });

    const task = await adapter.submit_task('Search local files for financial reports');
    expect(task).toBeDefined();
    expect(task.state).toBe('QUEUED');
    expect(task.riskLevel).toBe('LOW');

    // First event should be task.state QUEUED
    expect(receivedEvents.length).toBeGreaterThanOrEqual(1);
    expect(receivedEvents[0].category).toBe('task.state');

    unsubscribe();
  });

  it('triggers WAITING_FOR_APPROVAL for high-risk action with explicit parameters', async () => {
    const adapter = new MockAuraBackendAdapter();
    const highRiskTask = await adapter.submit_task('Delete deprecated backup archive from disk');

    expect(highRiskTask.riskLevel).toBe('HIGH');

    // Let the mock timer progress to approval generation
    await new Promise((r) => setTimeout(r, 1800));

    const pending = await adapter.pending_approvals();
    expect(pending.length).toBeGreaterThan(0);

    const approval = pending.find((a) => a.taskId === highRiskTask.id);
    expect(approval).toBeDefined();
    expect(approval?.actionType).toBe('DELETE_FILE');
    expect(approval?.parameters.length).toBeGreaterThan(0);
    expect(approval?.irreversible).toBe(true);

    // Decision: Deny
    const result = await adapter.submit_approval(approval!.id, 'DENY');
    expect(result.decision).toBe('DENY');

    const updatedTask = await adapter.task_status(highRiskTask.id);
    expect(updatedTask.state).toBe('DENIED');
  });

  it('supports pause and resume flows', async () => {
    const adapter = new MockAuraBackendAdapter();
    // Use existing active running task
    const pauseRes = await adapter.pause_task('task-active-01');
    expect(pauseRes.success).toBe(true);
    expect(pauseRes.resultingState).toBe('PAUSED');

    const pausedTask = await adapter.task_status('task-active-01');
    expect(pausedTask.state).toBe('PAUSED');

    const resumeRes = await adapter.resume_task('task-active-01');
    expect(resumeRes.success).toBe(true);
    expect(resumeRes.resultingState).toBe('RUNNING');
  });

  it('supports graceful cancellation with intermediate CANCELLING state', async () => {
    const adapter = new MockAuraBackendAdapter();
    const cancelRes = await adapter.cancel_task('task-active-01');
    expect(cancelRes.success).toBe(true);
    expect(cancelRes.resultingState).toBe('CANCELLING');

    const interimTask = await adapter.task_status('task-active-01');
    expect(interimTask.state).toBe('CANCELLING');

    // After timer, it becomes CANCELLED
    await new Promise((r) => setTimeout(r, 700));
    const finalTask = await adapter.task_status('task-active-01');
    expect(finalTask.state).toBe('CANCELLED');
  });

  it('reads and updates voice states cleanly', async () => {
    const adapter = new MockAuraBackendAdapter();
    const initialVoice = await adapter.get_voice_state();
    expect(initialVoice.lifecycleState).toBe('MIC_READY');

    const updatedVoice = await adapter.set_voice_state({
      lifecycleState: 'LISTENING',
      activeLanguage: 'roman_urdu',
    });
    expect(updatedVoice.lifecycleState).toBe('LISTENING');
    expect(updatedVoice.activeLanguage).toBe('roman_urdu');
  });
});

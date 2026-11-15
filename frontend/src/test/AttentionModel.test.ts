import { describe, it, expect, beforeEach } from 'vitest';
import { useAttentionStore } from '../features/attention/attentionStore';

describe('Global Attention Model & Priority Sorting', () => {
  beforeEach(() => {
    useAttentionStore.getState().clearAll();
  });

  it('adds attention items and sorts them strictly by priority order', () => {
    const store = useAttentionStore.getState();

    // Add info item first
    store.addAttentionItem({
      type: 'TASK_COMPLETED',
      priority: 'info',
      title: 'Task Finished',
      message: 'Files organized',
      isDismissible: true,
    });

    // Add warning item
    store.addAttentionItem({
      type: 'COMPANION_DISCONNECTED',
      priority: 'warning',
      title: 'Companion Disconnected',
      message: 'Hardware disconnected',
      isDismissible: true,
    });

    // Add critical item
    store.addAttentionItem({
      type: 'APPROVAL_REQUIRED',
      priority: 'critical',
      title: 'Delete File Approval',
      message: 'DELETE_FILE on C:\\report.pdf',
      isDismissible: false,
    });

    const items = useAttentionStore.getState().items;
    expect(items).toHaveLength(3);

    // Highest priority must be first
    expect(items[0].priority).toBe('critical');
    expect(items[1].priority).toBe('warning');
    expect(items[2].priority).toBe('info');

    // Helper must return 'critical'
    expect(useAttentionStore.getState().getHighestPriority()).toBe('critical');
    expect(useAttentionStore.getState().getCriticalCount()).toBe(1);
  });

  it('prevents adding duplicate attention items of the same type and message', () => {
    const store = useAttentionStore.getState();

    store.addAttentionItem({
      type: 'APPROVAL_REQUIRED',
      priority: 'critical',
      title: 'Approval Required',
      message: 'Delete database backup',
      isDismissible: false,
    });

    store.addAttentionItem({
      type: 'APPROVAL_REQUIRED',
      priority: 'critical',
      title: 'Approval Required',
      message: 'Delete database backup',
      isDismissible: false,
    });

    expect(useAttentionStore.getState().items).toHaveLength(1);
  });

  it('clears items by type when resolved', () => {
    const store = useAttentionStore.getState();

    store.addAttentionItem({
      type: 'APPROVAL_REQUIRED',
      priority: 'critical',
      title: 'Approval Required',
      message: 'Action A',
      isDismissible: false,
    });

    store.addAttentionItem({
      type: 'TASK_FAILURE',
      priority: 'warning',
      title: 'Error Encountered',
      message: 'Connection refused',
      isDismissible: true,
    });

    expect(useAttentionStore.getState().items).toHaveLength(2);

    store.clearItemsByType('APPROVAL_REQUIRED');
    const remaining = useAttentionStore.getState().items;
    expect(remaining).toHaveLength(1);
    expect(remaining[0].type).toBe('TASK_FAILURE');
  });
});

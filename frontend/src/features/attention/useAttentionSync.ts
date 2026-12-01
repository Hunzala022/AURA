import { useEffect } from 'react';
import { useBackend } from '@/adapters/backendContext';
import { useQuery } from '@tanstack/react-query';
import { useAttentionStore } from './attentionStore';
import { useLiveAnnouncer } from '@/components/primitives/LiveAnnouncer';

/**
 * Global hook that synchronizes backend health, approvals, tasks, and mic state
 * with the centralized Attention Model.
 */
export function useAttentionSync() {
  const backend = useBackend();
  const { addAttentionItem, clearItemsByType } = useAttentionStore();
  const { announceAssertive } = useLiveAnnouncer();

  // 1. Sync Approvals
  const approvalsQuery = useQuery({
    queryKey: ['attention-approvals'],
    queryFn: () => backend.pending_approvals(),
    refetchInterval: 2000,
  });

  useEffect(() => {
    const approvals = approvalsQuery.data ?? [];
    if (approvals.length > 0) {
      approvals.forEach((appr) => {
        addAttentionItem({
          type: 'APPROVAL_REQUIRED',
          priority: 'critical',
          title: `Action Approval Required: ${appr.title}`,
          message: `${appr.actionType} on ${appr.target}`,
          actionLabel: 'Review Action',
          targetRoute: 'tasks',
          payload: { approvalId: appr.id },
          isDismissible: false,
        });
      });
      announceAssertive(`Attention: ${approvals.length} action requires your authorization.`);
    } else {
      clearItemsByType('APPROVAL_REQUIRED');
    }
  }, [approvalsQuery.data, addAttentionItem, clearItemsByType, announceAssertive]);

  // 2. Sync Voice Listening state
  const voiceQuery = useQuery({
    queryKey: ['attention-voice'],
    queryFn: () => backend.get_voice_state(),
    refetchInterval: 2500,
  });

  useEffect(() => {
    const voice = voiceQuery.data;
    if (voice?.lifecycleState === 'LISTENING') {
      addAttentionItem({
        type: 'MIC_LISTENING',
        priority: 'privacy',
        title: 'Microphone Active & Listening',
        message: 'A.U.R.A. is currently capturing audio input from your microphone.',
        actionLabel: 'Mute Mic',
        targetRoute: 'settings',
        isDismissible: false,
      });
    } else {
      clearItemsByType('MIC_LISTENING');
    }
  }, [voiceQuery.data, addAttentionItem, clearItemsByType]);

  // 3. Listen to real-time events for failures and security alerts
  useEffect(() => {
    const unsubscribe = backend.subscribe_events((event) => {
      if (event.category === 'task.error') {
        addAttentionItem({
          type: 'TASK_FAILURE',
          priority: event.isFatal ? 'critical' : 'warning',
          title: `Task Execution Error [${event.code || 'EXECUTION_ERROR'}]`,
          message: event.message || 'A.U.R.A. could not complete this request.',
          actionLabel: 'View Task',
          targetRoute: 'tasks',
          isDismissible: true,
        });
        announceAssertive(`Task error: ${event.message || 'Execution failed'}`);
      } else if (event.category === 'companion.reminder') {
        // Proactive Companion reminder (OB-03): surface a real reminder card so
        // the Attention Center never shows a stale task-error in its place.
        const text = (event as { text?: string }).text || 'A.U.R.A. has a reminder for you.';
        addAttentionItem({
          type: 'COMPANION_REMINDER',
          priority: 'info',
          title: 'A.U.R.A. Reminder',
          message: text,
          actionLabel: 'Acknowledge',
          targetRoute: 'home',
          isDismissible: true,
        });
        announceAssertive(`Reminder: ${text}`);
      }
    });

    return () => unsubscribe();
  }, [backend, addAttentionItem, announceAssertive]);
}

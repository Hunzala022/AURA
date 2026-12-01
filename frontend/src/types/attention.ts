/**
 * A.U.R.A. Global Attention Domain Model
 * Structured priority model for critical user-facing state changes
 */

export type AttentionPriority = 'critical' | 'warning' | 'privacy' | 'info';

export type AttentionType =
  | 'APPROVAL_REQUIRED'
  | 'TASK_FAILURE'
  | 'TASK_COMPLETED'
  | 'MIC_LISTENING'
  | 'SECURITY_WARNING'
  | 'COMPANION_REMINDER'
  | 'COMPANION_DISCONNECTED';

export interface AttentionItem {
  id: string;
  type: AttentionType;
  priority: AttentionPriority;
  title: string;
  message: string;
  timestamp: string;
  actionLabel?: string;
  targetRoute?: string;
  payload?: Record<string, any>;
  isDismissible: boolean;
}

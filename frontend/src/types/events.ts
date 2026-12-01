/**
 * A.U.R.A. Event Model
 * Authoritative backend event stream contracts across the 8 event families
 */

import { TaskLifecycleState, SpecialistRole } from './task';
import { ApprovalRequest, ApprovalResult } from './approval';
import { SpeechLifecycleState } from './voice';

export type EventCategory =
  | 'task.state'
  | 'approval.request'
  | 'approval.result'
  | 'tool.execution'
  | 'tool.verification'
  | 'task.error'
  | 'agent.status'
  | 'speech.state'
  | 'companion.reminder';

export interface BaseEvent {
  id: string;
  category: EventCategory;
  timestamp: string;
  taskId?: string;
}

export interface TaskStateEvent extends BaseEvent {
  category: 'task.state';
  state: TaskLifecycleState;
  progressPercent: number;
  currentStepIndex: number;
  totalSteps: number;
  message: string;
}

export interface ApprovalRequestEvent extends BaseEvent {
  category: 'approval.request';
  request: ApprovalRequest;
}

export interface ApprovalResultEvent extends BaseEvent {
  category: 'approval.result';
  result: ApprovalResult;
}

export interface ToolExecutionEvent extends BaseEvent {
  category: 'tool.execution';
  toolName: string;
  specialistRole: SpecialistRole;
  actionSummary: string;
  durationMs?: number;
}

export interface ToolVerificationEvent extends BaseEvent {
  category: 'tool.verification';
  toolName: string;
  isVerified: boolean;
  verificationSummary: string;
}

export interface TaskErrorEvent extends BaseEvent {
  category: 'task.error';
  code: string;
  message: string;
  isFatal: boolean;
}

export interface AgentStatusEvent extends BaseEvent {
  category: 'agent.status';
  specialistRole: SpecialistRole;
  agentName: string;
  status: 'idle' | 'busy' | 'handoff';
  detail: string;
}

export interface SpeechStateEvent extends BaseEvent {
  category: 'speech.state';
  speechState: SpeechLifecycleState;
  transcription?: string;
}

export interface CompanionReminderEvent extends BaseEvent {
  category: 'companion.reminder';
  type: 'COMPANION_REMINDER';
  text: string;
  reminderId?: string;
}

export type AuraEvent =
  | TaskStateEvent
  | ApprovalRequestEvent
  | ApprovalResultEvent
  | ToolExecutionEvent
  | ToolVerificationEvent
  | TaskErrorEvent
  | AgentStatusEvent
  | SpeechStateEvent
  | CompanionReminderEvent;

export interface EventFilter {
  category?: EventCategory | 'all';
  taskId?: string;
  sinceTimestamp?: string;
  limit?: number;
}

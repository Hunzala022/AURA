/**
 * A.U.R.A. Chat & Multimodal Domain Model
 * Types for conversational timeline, task-linked progress cards, and inline approvals
 */

import { SpecialistRole } from './task';
import { ApprovalRequest } from './approval';

export type MessageSender = 'user' | 'aura' | 'system';

export interface ChatExecutionStep {
  id?: string;
  label: string;
  toolName?: string;
  status: 'pending' | 'running' | 'verified' | 'failed' | 'skipped';
  observation?: string;
}

export interface ChatExecutionProgress {
  status: 'planning' | 'running' | 'verified' | 'failed' | 'waiting_approval';
  specialistRole?: SpecialistRole;
  toolName?: string;
  summary?: string;
  steps?: ChatExecutionStep[];
  outcome?: string;
}

export interface ChatErrorDetails {
  code: string;
  message: string;
  suggestedRecovery?: string;
  recoverable: boolean;
}

export interface ChatMessage {
  id: string;
  sender: MessageSender;
  text: string;
  timestamp: string;
  languageDetected?: 'en' | 'roman_urdu';
  specialistRole?: SpecialistRole;
  linkedTaskId?: string;
  attachedPaths?: string[];
  executionProgress?: ChatExecutionProgress;
  approvalRequest?: ApprovalRequest;
  approvalDecision?: 'APPROVE' | 'DENY';
  errorDetails?: ChatErrorDetails;
}

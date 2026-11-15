/**
 * A.U.R.A. Security & Approval Domain Model
 * High-risk action verification with explicit, non-generic parameter disclosure
 */

export type HighRiskActionType =
  | 'DELETE_FILE'
  | 'OVERWRITE_FILE'
  | 'SEND_MESSAGE'
  | 'RUN_SYSTEM_COMMAND'
  | 'MODIFY_SYSTEM_CONFIG'
  | 'NETWORK_TRANSMIT'
  | 'BROWSER_FORM_SUBMIT';

export interface ActionParamDisplay {
  label: string;
  value: string;
  isSensitive?: boolean;
}

export interface ApprovalRequest {
  id: string;
  taskId: string;
  taskInstruction: string;
  actionType: HighRiskActionType;
  title: string;
  target: string;
  description: string;
  parameters: ActionParamDisplay[];
  irreversible: boolean;
  irreversibilityNotice?: string;
  createdAt: string;
  expiresAt?: string;
  isBlockedByPolicy: boolean;
  blockedReason?: string;
}

export type ApprovalDecision = 'APPROVE' | 'DENY';

export interface ApprovalResult {
  approvalId: string;
  taskId: string;
  decision: ApprovalDecision;
  timestamp: string;
  authorizer: 'USER_INTERFACE' | 'COMPANION_FINGERPRINT';
  note?: string;
}

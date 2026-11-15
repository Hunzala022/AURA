export type DirectionId = 'presence' | 'spatial' | 'minimal';

export type ExperimentTab = 'home' | 'chat' | 'task_approval' | 'core_states';

export type UnifiedState =
  | 'IDLE'
  | 'LISTENING'
  | 'TRANSCRIBING'
  | 'PLANNING'
  | 'EXECUTING'
  | 'WAITING_FOR_APPROVAL'
  | 'VERIFYING'
  | 'SPEAKING'
  | 'COMPLETED'
  | 'FAILED';

export type SpecialistRole = 'file_os' | 'browser' | 'research' | 'communication' | 'supervisor';

export interface VerifiedJourneyStep {
  phase: 'UNDERSTAND' | 'PLAN' | 'ACT' | 'VERIFY' | 'RETURN';
  label: string;
  detail: string;
  specialistRole: SpecialistRole;
  status: 'completed' | 'in_progress' | 'pending' | 'interrupted';
  evidence?: string;
  timestamp?: string;
}

export interface MockApprovalPayload {
  actionType: 'DELETE_FILE' | 'SEND_MESSAGE';
  title: string;
  target: string;
  recipient?: string;
  summary: string;
  exactContent?: string;
  impactText: string;
  isIrreversible: boolean;
  technicalDetails: {
    specialistRole: SpecialistRole;
    policyRule: string;
    targetPath: string;
    fileSizeBytes?: string;
    executionAuthority: string;
  };
}

export const SAMPLE_APPROVAL_PAYLOAD: MockApprovalPayload = {
  actionType: 'DELETE_FILE',
  title: 'Delete Backup Archive',
  target: 'C:\\Users\\User\\Downloads\\old_database_backup_2025.zip',
  summary: 'Permanently remove deprecated database snapshot from local NTFS volume.',
  impactText: 'This file will be permanently erased. It cannot be recovered from the Windows Recycle Bin.',
  isIrreversible: true,
  technicalDetails: {
    specialistRole: 'file_os',
    policyRule: 'LOCAL_NTFS_DELETE_POLICY_TIER_HIGH',
    targetPath: 'C:\\Users\\User\\Downloads\\old_database_backup_2025.zip',
    fileSizeBytes: '2.44 GB (2,621,440,000 bytes)',
    executionAuthority: 'Deterministic Python Subprocess Sandbox',
  },
};

export const SAMPLE_JOURNEY_STEPS: VerifiedJourneyStep[] = [
  {
    phase: 'UNDERSTAND',
    label: 'Analyzed Request',
    detail: 'Intent: File cleanup & organize downloads into quarterly directories.',
    specialistRole: 'supervisor',
    status: 'completed',
    timestamp: '10:41 AM',
  },
  {
    phase: 'PLAN',
    label: 'Formulated 3 Atomic Steps',
    detail: 'Qwen3.5 verified policy compliance with local NTFS sandbox.',
    specialistRole: 'supervisor',
    status: 'completed',
    timestamp: '10:41 AM',
  },
  {
    phase: 'ACT',
    label: 'Organized 12 Files',
    detail: 'Created "2026/Q1" and sorted documents by last modified timestamp.',
    specialistRole: 'file_os',
    status: 'completed',
    evidence: '12 files moved successfully.',
    timestamp: '10:42 AM',
  },
  {
    phase: 'VERIFY',
    label: 'Confirmed Host Integrity',
    detail: 'Checksum validated against local file table. 0 read/write errors.',
    specialistRole: 'file_os',
    status: 'completed',
    evidence: 'SHA-256 integrity verified.',
    timestamp: '10:42 AM',
  },
  {
    phase: 'RETURN',
    label: 'Outcome Synthesized',
    detail: 'Downloads folder cleaned up. Reclaimed 1.2 GB of cluttered temp storage.',
    specialistRole: 'supervisor',
    status: 'completed',
    timestamp: '10:43 AM',
  },
];

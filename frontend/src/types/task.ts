/**
 * A.U.R.A. Task Domain Model
 * Authoritative lifecycle states and execution progress
 */

export type TaskLifecycleState =
  | 'QUEUED'
  | 'PLANNING'
  | 'RUNNING'
  | 'WAITING_FOR_APPROVAL'
  | 'PAUSED'
  | 'CANCELLING'
  | 'CANCELLED'
  | 'COMPLETED'
  | 'FAILED'
  | 'DENIED';

export type RiskLevel = 'LOW' | 'MEDIUM' | 'HIGH' | 'BLOCKED';

export type SpecialistRole =
  | 'file_os'
  | 'browser'
  | 'research'
  | 'communication'
  | 'supervisor'
  | 'core';

export interface TaskStep {
  id: string;
  stepNumber: number;
  totalSteps: number;
  description: string;
  specialistRole: SpecialistRole;
  toolName: string;
  status: 'pending' | 'running' | 'verified' | 'failed' | 'skipped';
  startedAt?: string;
  completedAt?: string;
  verificationOutcome?: string;
}

export interface TaskOutcome {
  summary: string;
  filesAffected?: number;
  foldersCreated?: number;
  durationSeconds?: number;
  itemsProcessed?: number;
  sourcesConsulted?: number;
}

export interface TaskError {
  code: string;
  message: string;
  recoverable: boolean;
  suggestedAction?: string;
  // Raw tracebacks and internal Python internals are strictly omitted
}

export interface Task {
  id: string;
  instruction: string;
  state: TaskLifecycleState;
  riskLevel: RiskLevel;
  activeRole: SpecialistRole;
  currentStepIndex: number;
  totalSteps: number;
  steps: TaskStep[];
  createdAt: string;
  updatedAt: string;
  outcome?: TaskOutcome;
  error?: TaskError;
  waitingApprovalId?: string;
}

export interface TaskContext {
  cwd?: string;
  activeApplication?: string;
  attachedFilePaths?: string[];
  userPersona?: string;
  history?: Array<{ sender: string; text: string }>;
}

export type TaskFilter = 'all' | 'active' | 'waiting' | 'completed' | 'failed';

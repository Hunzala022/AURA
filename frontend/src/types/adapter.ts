/**
 * A.U.R.A. Backend Adapter Contract
 * Pure interface decoupling frontend components from Python control plane
 */

import { Task, TaskContext, TaskLifecycleState } from './task';
import { ApprovalRequest, ApprovalResult, ApprovalDecision } from './approval';
import { AuraEvent, EventFilter } from './events';
import { SystemHealth } from './health';
import { AuraSettings } from './settings';
import { DevicesState } from './device';
import { VoiceState } from './voice';
import { MemorySummary, MemoryItem, MemoryQuery, MemoryCategory } from './memory';

export interface ActionResult {
  success: boolean;
  message: string;
  resultingState?: TaskLifecycleState;
}

export interface TaskHistoryResult {
  tasks: Task[];
  total: number;
}

export interface AuraBackendAdapter {
  /** Submit a new prompt or instruction */
  submit_task(instruction: string, context?: TaskContext): Promise<Task>;

  /** Query current task progress */
  task_status(taskId: string): Promise<Task>;

  /** Pause in-flight execution at safe boundary */
  pause_task(taskId: string): Promise<ActionResult>;

  /** Resume paused execution */
  resume_task(taskId: string): Promise<ActionResult>;

  /** Safely cancel execution */
  cancel_task(taskId: string): Promise<ActionResult>;

  /** Fetch pending high-risk approval requests */
  pending_approvals(): Promise<ApprovalRequest[]>;

  /** Register user approval or denial */
  submit_approval(
    approvalId: string,
    decision: ApprovalDecision,
    note?: string
  ): Promise<ApprovalResult>;

  /** Retrieve historical bounded event log */
  get_events(filter?: EventFilter): Promise<AuraEvent[]>;

  /** Real-time event subscription. Returns unsubscribe cleanup callback */
  subscribe_events(handler: (event: AuraEvent) => void): () => void;

  /** Query paginated task history */
  get_history(limit?: number, offset?: number): Promise<TaskHistoryResult>;

  /** Read current settings */
  get_settings(): Promise<AuraSettings>;

  /** Update settings */
  update_settings(settings: Partial<AuraSettings>): Promise<AuraSettings>;

  /** Query live system health and resource metrics */
  health(): Promise<SystemHealth>;

  /** Device and companion status */
  get_devices(): Promise<DevicesState>;

  /** Voice lifecycle and audio devices */
  get_voice_state(): Promise<VoiceState>;

  /** Update voice state (e.g. toggle mute, change language) */
  set_voice_state(partial: Partial<VoiceState>): Promise<VoiceState>;

  /** Pure signal voice controls for Thin Client Voice Contract */
  start_voice(payload?: Record<string, any>): Promise<{ session_id?: string; state?: string }>;
  stop_voice(sessionId?: string): Promise<ActionResult>;
  cancel_voice(sessionId?: string): Promise<ActionResult>;

  /** Memory storage overview */
  get_memory_summary(): Promise<MemorySummary>;

  /** Search retained memories */
  query_memory(query: MemoryQuery): Promise<MemoryItem[]>;

  /** Add new explicit memory item */
  add_memory_item(item: Omit<MemoryItem, 'id' | 'createdAt' | 'updatedAt'>): Promise<MemoryItem>;

  /** Update existing memory item */
  update_memory_item(id: string, partial: Partial<MemoryItem>): Promise<MemoryItem>;

  /** Delete a single memory item */
  delete_memory_item(id: string): Promise<ActionResult>;

  /** Wipe memory in a specific category or completely */
  clear_memory(category?: MemoryCategory | 'all'): Promise<ActionResult>;

  /** Toggle companion hardware test simulation */
  set_companion_simulation(connected: boolean): Promise<DevicesState>;
}

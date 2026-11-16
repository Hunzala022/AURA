/**
 * A.U.R.A. Deterministic Mock Backend Adapter
 * Implements full AuraBackendAdapter interface without connecting to Python control plane.
 * Provides realistic async workflows, deterministic approvals, and event streams.
 */

import {
  AuraBackendAdapter,
  Task,
  TaskContext,
  ActionResult,
  ApprovalRequest,
  ApprovalResult,
  ApprovalDecision,
  AuraEvent,
  EventFilter,
  TaskHistoryResult,
  AuraSettings,
  SystemHealth,
  DevicesState,
  VoiceState,
  MemorySummary,
  MemoryItem,
  MemoryQuery,
  MemoryCategory,
} from '@/types';
import {
  INITIAL_HEALTH,
  INITIAL_SETTINGS,
  INITIAL_DEVICES,
  INITIAL_VOICE,
  INITIAL_APPROVALS,
  INITIAL_TASKS,
  INITIAL_MEMORIES,
  INITIAL_MEMORY_SUMMARY,
  INITIAL_EVENTS,
  DETERMINISTIC_SCENARIOS,
} from '@/mocks/mockData';

export class MockAuraBackendAdapter implements AuraBackendAdapter {
  private tasks: Map<string, Task> = new Map();
  private approvals: Map<string, ApprovalRequest> = new Map();
  private events: AuraEvent[] = [];
  private eventListeners: Set<(event: AuraEvent) => void> = new Set();
  private healthData: SystemHealth = { ...INITIAL_HEALTH };
  private settingsData: AuraSettings = { ...INITIAL_SETTINGS };
  private devicesData: DevicesState = { ...INITIAL_DEVICES };
  private voiceData: VoiceState = { ...INITIAL_VOICE };
  private memories: MemoryItem[] = [...INITIAL_MEMORIES];
  private memorySummary: MemorySummary = { ...INITIAL_MEMORY_SUMMARY };

  constructor() {
    INITIAL_TASKS.forEach((t) => this.tasks.set(t.id, { ...t }));
    INITIAL_APPROVALS.forEach((a) => this.approvals.set(a.id, { ...a }));
    this.events = [...INITIAL_EVENTS];
  }

  // Event dispatch helper
  private emitEvent(event: AuraEvent) {
    // Coalesce consecutive identical synthetic events (e.g. repeated speech.state during scenario switching)
    if (
      event.category === 'speech.state' &&
      this.events.length > 0 &&
      this.events[0].category === 'speech.state' &&
      (this.events[0] as any).speechState === (event as any).speechState
    ) {
      return;
    }

    this.events.unshift(event);
    // Keep bounded history (last 500 events)
    if (this.events.length > 500) {
      this.events = this.events.slice(0, 500);
    }
    this.eventListeners.forEach((listener) => {
      try {
        listener(event);
      } catch (err) {
        console.error('Error in mock event listener:', err);
      }
    });
  }

  // --- Task Methods ---

  async submit_task(instruction: string, _context?: TaskContext): Promise<Task> {
    const taskId = `task-${Date.now().toString(36)}`;
    const isHighRisk =
      instruction.toLowerCase().includes('delete') ||
      instruction.toLowerCase().includes('format') ||
      instruction.toLowerCase().includes('erase') ||
      instruction.toLowerCase().includes('send');

    const newTask: Task = {
      id: taskId,
      instruction,
      state: 'QUEUED',
      riskLevel: isHighRisk ? 'HIGH' : 'LOW',
      activeRole: isHighRisk ? 'file_os' : 'research',
      currentStepIndex: 0,
      totalSteps: 2,
      steps: [
        {
          id: `step-${taskId}-1`,
          stepNumber: 1,
          totalSteps: 2,
          description: `Analyze instruction: "${instruction.slice(0, 40)}..."`,
          specialistRole: 'supervisor',
          toolName: 'plan_task',
          status: 'running',
        },
        {
          id: `step-${taskId}-2`,
          stepNumber: 2,
          totalSteps: 2,
          description: 'Execute planned steps with verified outcome',
          specialistRole: isHighRisk ? 'file_os' : 'research',
          toolName: isHighRisk ? 'delete_file' : 'execute_research',
          status: 'pending',
        },
      ],
      createdAt: new Date().toISOString(),
      updatedAt: new Date().toISOString(),
    };

    this.tasks.set(taskId, newTask);

    this.emitEvent({
      id: `evt-${Date.now()}-1`,
      category: 'task.state',
      taskId,
      state: 'QUEUED',
      progressPercent: 0,
      currentStepIndex: 0,
      totalSteps: 2,
      message: 'Task accepted into deterministic queue',
      timestamp: new Date().toISOString(),
    });

    // Simulate async transition to PLANNING
    setTimeout(() => {
      const t = this.tasks.get(taskId);
      if (!t || t.state !== 'QUEUED') return;
      t.state = 'PLANNING';
      t.updatedAt = new Date().toISOString();
      this.tasks.set(taskId, t);

      this.emitEvent({
        id: `evt-${Date.now()}-2`,
        category: 'task.state',
        taskId,
        state: 'PLANNING',
        progressPercent: 20,
        currentStepIndex: 0,
        totalSteps: 2,
        message: 'Synthesizing verified execution plan',
        timestamp: new Date().toISOString(),
      });

      // Simulate transition to RUNNING or WAITING_FOR_APPROVAL
      setTimeout(() => {
        const runningTask = this.tasks.get(taskId);
        if (!runningTask || runningTask.state !== 'PLANNING') return;

        if (isHighRisk) {
          const approvalId = `appr-${Date.now().toString(36)}`;
          const approvalRequest: ApprovalRequest = {
            id: approvalId,
            taskId,
            taskInstruction: instruction,
            actionType: 'DELETE_FILE',
            title: 'Delete File from Disk',
            target: 'C:\\Users\\User\\Downloads\\target_item.tmp',
            description: 'Operation will permanently alter filesystem data.',
            parameters: [
              { label: 'Target Path', value: 'C:\\Users\\User\\Downloads\\target_item.tmp' },
              { label: 'Risk Tier', value: 'HIGH' },
              { label: 'Execution Policy', value: 'Requires Explicit On-Screen Approval' },
            ],
            irreversible: true,
            irreversibilityNotice: 'This action cannot be undone automatically.',
            createdAt: new Date().toISOString(),
            isBlockedByPolicy: false,
          };

          this.approvals.set(approvalId, approvalRequest);
          runningTask.state = 'WAITING_FOR_APPROVAL';
          runningTask.waitingApprovalId = approvalId;
          this.tasks.set(taskId, runningTask);

          this.emitEvent({
            id: `evt-${Date.now()}-3`,
            category: 'approval.request',
            taskId,
            request: approvalRequest,
            timestamp: new Date().toISOString(),
          });
        } else {
          runningTask.state = 'RUNNING';
          runningTask.steps[0].status = 'verified';
          runningTask.steps[1].status = 'running';
          runningTask.currentStepIndex = 1;
          this.tasks.set(taskId, runningTask);

          this.emitEvent({
            id: `evt-${Date.now()}-4`,
            category: 'task.state',
            taskId,
            state: 'RUNNING',
            progressPercent: 50,
            currentStepIndex: 1,
            totalSteps: 2,
            message: 'Executing verified tool operation',
            timestamp: new Date().toISOString(),
          });

          // Simulate completion after 2 seconds
          setTimeout(() => {
            const finishedTask = this.tasks.get(taskId);
            if (!finishedTask || finishedTask.state !== 'RUNNING') return;
            finishedTask.state = 'COMPLETED';
            finishedTask.steps[1].status = 'verified';
            finishedTask.outcome = {
              summary: 'Task executed cleanly and verified.',
              filesAffected: 1,
              durationSeconds: 3,
            };
            finishedTask.updatedAt = new Date().toISOString();
            this.tasks.set(taskId, finishedTask);

            this.emitEvent({
              id: `evt-${Date.now()}-5`,
              category: 'task.state',
              taskId,
              state: 'COMPLETED',
              progressPercent: 100,
              currentStepIndex: 2,
              totalSteps: 2,
              message: 'Task completed and verified',
              timestamp: new Date().toISOString(),
            });
          }, 2000);
        }
      }, 1000);
    }, 600);

    return newTask;
  }

  async task_status(taskId: string): Promise<Task> {
    const task = this.tasks.get(taskId);
    if (!task) {
      throw new Error(`Task with id "${taskId}" not found.`);
    }
    return { ...task };
  }

  async pause_task(taskId: string): Promise<ActionResult> {
    const task = this.tasks.get(taskId);
    if (!task) {
      return { success: false, message: 'Task not found' };
    }
    if (task.state !== 'RUNNING') {
      return { success: false, message: `Cannot pause task in state ${task.state}` };
    }
    task.state = 'PAUSED';
    task.updatedAt = new Date().toISOString();
    this.tasks.set(taskId, task);

    this.emitEvent({
      id: `evt-${Date.now()}`,
      category: 'task.state',
      taskId,
      state: 'PAUSED',
      progressPercent: 50,
      currentStepIndex: task.currentStepIndex,
      totalSteps: task.totalSteps,
      message: 'Task paused by user at safe checkpoint',
      timestamp: new Date().toISOString(),
    });

    return { success: true, message: 'Task paused safely', resultingState: 'PAUSED' };
  }

  async resume_task(taskId: string): Promise<ActionResult> {
    const task = this.tasks.get(taskId);
    if (!task) {
      return { success: false, message: 'Task not found' };
    }
    if (task.state !== 'PAUSED') {
      return { success: false, message: `Cannot resume task in state ${task.state}` };
    }
    task.state = 'RUNNING';
    task.updatedAt = new Date().toISOString();
    this.tasks.set(taskId, task);

    this.emitEvent({
      id: `evt-${Date.now()}`,
      category: 'task.state',
      taskId,
      state: 'RUNNING',
      progressPercent: 50,
      currentStepIndex: task.currentStepIndex,
      totalSteps: task.totalSteps,
      message: 'Task resumed',
      timestamp: new Date().toISOString(),
    });

    return { success: true, message: 'Task resumed', resultingState: 'RUNNING' };
  }

  async cancel_task(taskId: string): Promise<ActionResult> {
    const task = this.tasks.get(taskId);
    if (!task) {
      return { success: false, message: 'Task not found' };
    }

    // Move to CANCELLING first to simulate in-flight atomic step unwinding
    task.state = 'CANCELLING';
    task.updatedAt = new Date().toISOString();
    this.tasks.set(taskId, task);

    this.emitEvent({
      id: `evt-${Date.now()}-c1`,
      category: 'task.state',
      taskId,
      state: 'CANCELLING',
      progressPercent: 0,
      currentStepIndex: task.currentStepIndex,
      totalSteps: task.totalSteps,
      message: 'Unwinding active tool safely before cancelling...',
      timestamp: new Date().toISOString(),
    });

    setTimeout(() => {
      const t = this.tasks.get(taskId);
      if (t) {
        t.state = 'CANCELLED';
        t.updatedAt = new Date().toISOString();
        this.tasks.set(taskId, t);

        this.emitEvent({
          id: `evt-${Date.now()}-c2`,
          category: 'task.state',
          taskId,
          state: 'CANCELLED',
          progressPercent: 0,
          currentStepIndex: t.currentStepIndex,
          totalSteps: t.totalSteps,
          message: 'Task cancelled safely',
          timestamp: new Date().toISOString(),
        });
      }
    }, 600);

    return { success: true, message: 'Task cancellation initiated', resultingState: 'CANCELLING' };
  }

  // --- Approval Methods ---

  async pending_approvals(): Promise<ApprovalRequest[]> {
    return Array.from(this.approvals.values());
  }

  async submit_approval(
    approvalId: string,
    decision: ApprovalDecision,
    note?: string
  ): Promise<ApprovalResult> {
    const request = this.approvals.get(approvalId);
    if (!request) {
      throw new Error(`Approval request "${approvalId}" not found.`);
    }

    this.approvals.delete(approvalId);

    const result: ApprovalResult = {
      approvalId,
      taskId: request.taskId,
      decision,
      timestamp: new Date().toISOString(),
      authorizer: 'USER_INTERFACE',
      note,
    };

    const task = this.tasks.get(request.taskId);
    if (task) {
      task.waitingApprovalId = undefined;
      if (decision === 'APPROVE') {
        task.state = 'RUNNING';
        task.updatedAt = new Date().toISOString();
        this.tasks.set(task.id, task);

        // Resume to complete
        setTimeout(() => {
          const t = this.tasks.get(task.id);
          if (t && t.state === 'RUNNING') {
            t.state = 'COMPLETED';
            t.outcome = {
              summary: 'Approved action executed and verified.',
              filesAffected: 1,
              durationSeconds: 4,
            };
            this.tasks.set(t.id, t);
            this.emitEvent({
              id: `evt-${Date.now()}`,
              category: 'task.state',
              taskId: t.id,
              state: 'COMPLETED',
              progressPercent: 100,
              currentStepIndex: t.totalSteps,
              totalSteps: t.totalSteps,
              message: 'Approved task completed successfully',
              timestamp: new Date().toISOString(),
            });
          }
        }, 1200);
      } else {
        task.state = 'DENIED';
        task.updatedAt = new Date().toISOString();
        this.tasks.set(task.id, task);
      }
    }

    this.emitEvent({
      id: `evt-${Date.now()}-appr`,
      category: 'approval.result',
      taskId: request.taskId,
      result,
      timestamp: new Date().toISOString(),
    });

    return result;
  }

  // --- Event & History Methods ---

  async get_events(filter?: EventFilter): Promise<AuraEvent[]> {
    let result = [...this.events].sort(
      (a, b) => new Date(b.timestamp).getTime() - new Date(a.timestamp).getTime()
    );
    if (filter?.category && filter.category !== 'all') {
      result = result.filter((e) => e.category === filter.category);
    }
    if (filter?.taskId) {
      result = result.filter((e) => e.taskId === filter.taskId);
    }
    if (filter?.limit) {
      result = result.slice(0, filter.limit);
    }
    return result;
  }

  subscribe_events(handler: (event: AuraEvent) => void): () => void {
    this.eventListeners.add(handler);
    return () => {
      this.eventListeners.delete(handler);
    };
  }

  async get_history(limit = 20, offset = 0): Promise<TaskHistoryResult> {
    const all = Array.from(this.tasks.values()).sort(
      (a, b) => new Date(b.createdAt).getTime() - new Date(a.createdAt).getTime()
    );
    return {
      tasks: all.slice(offset, offset + limit),
      total: all.length,
    };
  }

  // --- Settings & Diagnostics Methods ---

  async get_settings(): Promise<AuraSettings> {
    return JSON.parse(JSON.stringify(this.settingsData));
  }

  async update_settings(partial: Partial<AuraSettings>): Promise<AuraSettings> {
    this.settingsData = {
      ...this.settingsData,
      ...partial,
    };
    return this.get_settings();
  }

  async health(): Promise<SystemHealth> {
    // Return live health snapshot with subtle simulated jitter
    return {
      ...this.healthData,
      lastChecked: new Date().toISOString(),
      resources: {
        ...this.healthData.resources,
        cpuUsagePercent: Math.min(95, Math.max(5, this.healthData.resources.cpuUsagePercent + (Math.random() * 4 - 2))),
      },
    };
  }

  async get_devices(): Promise<DevicesState> {
    return JSON.parse(JSON.stringify(this.devicesData));
  }

  async start_voice(_payload: Record<string, any> = {}): Promise<{ session_id?: string; state?: string }> {
    await this.set_voice_state({ lifecycleState: 'LISTENING', isMuted: false });
    return { session_id: `mock-voice-${Date.now().toString(36)}`, state: 'LISTENING' };
  }

  async stop_voice(_sessionId?: string): Promise<ActionResult> {
    await this.set_voice_state({ lifecycleState: 'MIC_OFF', isMuted: true });
    return { success: true, message: 'Mock voice session stopped' };
  }

  async cancel_voice(_sessionId?: string): Promise<ActionResult> {
    await this.set_voice_state({ lifecycleState: 'MIC_OFF', isMuted: true });
    return { success: true, message: 'Mock voice session cancelled' };
  }

  async get_voice_state(): Promise<VoiceState> {
    return JSON.parse(JSON.stringify(this.voiceData));
  }

  async set_voice_state(partial: Partial<VoiceState>): Promise<VoiceState> {
    this.voiceData = {
      ...this.voiceData,
      ...partial,
    };
    this.emitEvent({
      id: `evt-${Date.now()}-voice`,
      category: 'speech.state',
      speechState: this.voiceData.lifecycleState,
      timestamp: new Date().toISOString(),
    });
    return this.get_voice_state();
  }

  private syncMemorySummary() {
    const counts: Record<MemoryCategory, number> = {
      about_you: 0,
      work_preferences: 0,
      conversation_preferences: 0,
      saved_knowledge: 0,
    };
    let totalBytes = 0;
    this.memories.forEach((m) => {
      counts[m.category] = (counts[m.category] || 0) + 1;
      totalBytes += (m.title.length + m.content.length) * 2;
    });
    this.memorySummary = {
      isEnabled: true,
      totalItems: this.memories.length,
      categoryCounts: counts,
      encryptedStorageBytes: 12000 + totalBytes,
      lastUpdated: new Date().toISOString(),
    };
  }

  async get_memory_summary(): Promise<MemorySummary> {
    return JSON.parse(JSON.stringify(this.memorySummary));
  }

  async query_memory(query: MemoryQuery): Promise<MemoryItem[]> {
    let result = [...this.memories];
    if (query.category && query.category !== 'all') {
      result = result.filter((m) => m.category === query.category);
    }
    if (query.searchTerm) {
      const term = query.searchTerm.toLowerCase();
      result = result.filter(
        (m) =>
          m.title.toLowerCase().includes(term) ||
          m.content.toLowerCase().includes(term)
      );
    }
    return result;
  }

  async add_memory_item(item: Omit<MemoryItem, 'id' | 'createdAt' | 'updatedAt'>): Promise<MemoryItem> {
    const newItem: MemoryItem = {
      ...item,
      id: `mem-${Date.now().toString(36)}`,
      createdAt: new Date().toISOString(),
      updatedAt: new Date().toISOString(),
      confidence: item.confidence ?? 0.95,
      retentionType: item.retentionType ?? 'deterministic_fact',
    };
    this.memories.unshift(newItem);
    this.syncMemorySummary();
    return newItem;
  }

  async update_memory_item(id: string, partial: Partial<MemoryItem>): Promise<MemoryItem> {
    const index = this.memories.findIndex((m) => m.id === id);
    if (index === -1) {
      throw new Error(`Memory item "${id}" not found.`);
    }
    const updated: MemoryItem = {
      ...this.memories[index],
      ...partial,
      updatedAt: new Date().toISOString(),
    };
    this.memories[index] = updated;
    this.syncMemorySummary();
    return updated;
  }

  async delete_memory_item(id: string): Promise<ActionResult> {
    const index = this.memories.findIndex((m) => m.id === id);
    if (index === -1) {
      return { success: false, message: `Memory record "${id}" not found.` };
    }
    this.memories.splice(index, 1);
    this.syncMemorySummary();
    return { success: true, message: 'Memory record deleted from encrypted local store.' };
  }

  async clear_memory(category?: MemoryCategory | 'all'): Promise<ActionResult> {
    if (!category || category === 'all') {
      const count = this.memories.length;
      this.memories = [];
      this.syncMemorySummary();
      return {
        success: true,
        message: `Erased ${count} memory records across all categories.`,
      };
    }

    const before = this.memories.length;
    this.memories = this.memories.filter((m) => m.category !== category);
    const removed = before - this.memories.length;
    this.syncMemorySummary();
    return {
      success: true,
      message: `Erased ${removed} memory records in "${category}".`,
    };
  }

  async set_companion_simulation(connected: boolean): Promise<DevicesState> {
    if (connected) {
      this.devicesData = {
        ...this.devicesData,
        companionStatus: 'CONNECTED',
        isSoftwareOnlyMode: false,
        companionDetails: {
          fingerprintSensor: 'READY',
          deskMicrophone: 'READY',
          statusDisplay: 'READY',
          batteryPercent: 94,
          firmwareVersion: 'v1.2.0-rc3',
        },
      };
      this.healthData.subsystems.companion = 'READY';
    } else {
      this.devicesData = {
        ...this.devicesData,
        companionStatus: 'NOT_CONNECTED',
        isSoftwareOnlyMode: true,
        companionDetails: undefined,
      };
      this.healthData.subsystems.companion = 'NOT_CONNECTED';
    }
    return this.get_devices();
  }

  // Visual Review Mock Helpers & Deterministic Fixtures
  load_scenario_fixture(scenarioKey: 'idle' | 'executing' | 'waiting_for_approval' | 'verifying' | 'completed' | 'failed' | 'initial') {
    const fixture = DETERMINISTIC_SCENARIOS[scenarioKey];
    if (!fixture) {
      console.warn(`Unknown scenario fixture: "${scenarioKey}". Falling back to initial.`);
      return;
    }

    // 1. Reset tasks with deep clone
    this.tasks.clear();
    fixture.tasks.forEach((t) => {
      this.tasks.set(t.id, JSON.parse(JSON.stringify(t)));
    });

    // 2. Reset approvals with deep clone
    this.approvals.clear();
    fixture.approvals.forEach((a) => {
      this.approvals.set(a.id, JSON.parse(JSON.stringify(a)));
    });

    // 3. Reset voice state if specified
    if (fixture.voiceLifecycleState) {
      this.voiceData.lifecycleState = fixture.voiceLifecycleState;
      this.voiceData.isMuted = fixture.voiceLifecycleState === 'MIC_OFF';
    }

    // 4. Ensure events are clean and strictly descending
    this.reset_activity_events();
  }

  reset_activity_events() {
    this.events = JSON.parse(JSON.stringify(INITIAL_EVENTS)).sort(
      (a: AuraEvent, b: AuraEvent) => new Date(b.timestamp).getTime() - new Date(a.timestamp).getTime()
    );
  }

  set_active_mock_task(taskPartial: Partial<Task> | null) {
    if (taskPartial === null) {
      this.load_scenario_fixture('idle');
      return;
    }
    const target = this.tasks.get(taskPartial.id || 'task-active-01') || Array.from(this.tasks.values())[0];
    if (target) {
      Object.assign(target, taskPartial, { updatedAt: new Date().toISOString() });
      this.tasks.set(target.id, target);
    } else if (taskPartial.id) {
      this.tasks.set(taskPartial.id, taskPartial as Task);
    }
  }

  set_mock_approvals(approvalsList: ApprovalRequest[]) {
    this.approvals.clear();
    approvalsList.forEach((a) => this.approvals.set(a.id, { ...a }));
  }

}



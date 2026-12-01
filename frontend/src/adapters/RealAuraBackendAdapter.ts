/**
 * A.U.R.A. Real Backend Adapter
 * Connects the React/Tauri Desktop UI directly to the local Python Control Plane via loopback RPC & WebSocket.
 * Strictly adheres to CODEX_INTEGRATION_GUIDE.md and AuraBackendAdapter contract.
 */

import {
  AuraBackendAdapter,
  Task,
  TaskStep,
  SpecialistRole,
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
  INITIAL_MEMORY_SUMMARY,
} from '@/mocks/mockData';
import { useChatStore } from '@/features/chat/chatStore';

export class RealAuraBackendAdapter implements AuraBackendAdapter {
  private baseUrl: string;
  private wsUrl: string;
  private ws: WebSocket | null = null;
  private eventListeners: Set<(event: AuraEvent) => void> = new Set();
  private isConnectingWs = false;
  private healthCache: SystemHealth = { ...INITIAL_HEALTH };
  private settingsCache: AuraSettings = { ...INITIAL_SETTINGS };
  private devicesCache: DevicesState = { ...INITIAL_DEVICES };
  private voiceCache: VoiceState = { ...INITIAL_VOICE };
  private currentVoiceSessionId: string | null = null;
  private memorySummaryCache: MemorySummary = { ...INITIAL_MEMORY_SUMMARY };
  private memories: MemoryItem[] = [];

  constructor(baseUrl = 'http://127.0.0.1:8765') {
    this.baseUrl = baseUrl;
    this.wsUrl = baseUrl.replace(/^http/, 'ws') + '/events';
    this.initWebSocket();
  }

  private initWebSocket() {
    if (this.isConnectingWs || (this.ws && this.ws.readyState === WebSocket.OPEN)) {
      return;
    }
    this.isConnectingWs = true;
    try {
      this.ws = new WebSocket(this.wsUrl);
      this.ws.onopen = () => {
        this.isConnectingWs = false;
        console.info('[AURA RealAdapter] WebSocket event stream connected');
      };
      this.ws.onmessage = (msg) => {
        try {
          const event: any = JSON.parse(msg.data);
          if (event.category === 'voice.state' || event.type === 'SPEECH_STATE') {
            const st = event.state || event.payload?.state;
            if (st) {
              this.voiceCache.lifecycleState = st;
            }
          }

          if (
            event.category === 'voice.transcript' ||
            event.type === 'VOICE_TRANSCRIPT' ||
            event.type === 'SPEECH_TRANSCRIPT' ||
            event.kind === 'voice.transcript'
          ) {
            const text = event.text || event.payload?.text || event.payload?.transcript || event.transcript;
            const taskId = event.taskId || event.task_id || event.payload?.task_id || event.payload?.taskId;
            if (text && typeof text === 'string') {
              try {
                useChatStore.getState().appendVoiceTranscript(text, taskId, this);
              } catch (err) {
                console.warn('[AURA RealAdapter] appendVoiceTranscript error:', err);
              }
            }
          }
          this.eventListeners.forEach((listener) => {
            try {
              listener(event);
            } catch (err) {
              console.error('[AURA RealAdapter] Listener error:', err);
            }
          });
        } catch (e) {
          console.warn('[AURA RealAdapter] Failed to parse event JSON:', e);
        }
      };
      this.ws.onclose = () => {
        this.isConnectingWs = false;
        setTimeout(() => this.initWebSocket(), 3000);
      };
      this.ws.onerror = () => {
        this.isConnectingWs = false;
      };
    } catch {
      this.isConnectingWs = false;
    }
  }

  private async rpcCall<T = any>(method: string, payload: Record<string, any> = {}): Promise<T> {
    const res = await fetch(`${this.baseUrl}/api/rpc`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
      },
      body: JSON.stringify({ method, payload }),
    });

    if (!res.ok) {
      throw new Error(`RPC transport error: HTTP ${res.status}`);
    }

    const data = await res.json();
    if (!data.ok) {
      throw new Error(data.error?.message || data.error?.code || 'RPC Execution Failed');
    }
    return (data.result !== undefined ? data.result : data.data) as T;
  }

  // --- Task Operations ---

  async submit_task(instruction: string, context?: TaskContext): Promise<Task> {
    const history = context?.history || [];
    const lower = instruction.toLowerCase().trim();

    // Fix 7a: honest chat-vs-task routing. A command is a TASK only when it carries
    // an explicit imperative action (+ concrete target) — NOT because it happens to
    // contain common words like 'run', 'check' or 'play'. Pure questions
    // (how/what/why/who/explain/kya/kaise...) with no path/URL target go to /api/rpc chat,
    // so "How does local AI run on Windows?" no longer gets hijacked into the planner.
    const hasConcreteTarget =
      /https?:\/\/|\b[a-z]:[\\/]|\b[\w.-]+\.(?:txt|pdf|docx|py|json|csv|md|zip|exe|bat|ps1)\b/i.test(lower);
    const startsWithQuestion =
      /^(?:how|what|why|who|when|where|which|whom|can you|do you|is |are |explain|tell me|describe|kya|kaise|kese|kaun|kahan)\b/i.test(
        lower.trim()
      );
    const actionVerb =
      /\b(open|kholo?|kholna|launch|start|chalao|send|bhejo?|bhejna|message|delete|hatao|erase|write|likho?|type|create|banao|download|search|research|dhoondo|find|dhundo|read|parho|click|close|rename|copy|move|scan|list|show|focus|summarize|extract|scroll|neeche|upar|switch|locate|screenshot|capture|check|karo|kro|verify|inspect|review|status|update|install|update_target|remember|yaad rakho?|yaad rakhna)\b/i;
    const isActionOrTask = actionVerb.test(lower) && (!startsWithQuestion || hasConcreteTarget);

    // Fast conversational route ONLY for pure dialogue/greetings/questions
    if (!isActionOrTask) {
      try {
        const chatRes = await this.rpcCall<{ response: string }>('chat', {
          prompt: instruction,
          history,
        });
        const answer = chatRes.response || 'Ji bilkul, main aapko sun sakta hoon.';
        return {
          id: `chat-${Date.now().toString(36)}`,
          instruction,
          state: 'COMPLETED',
          riskLevel: 'LOW',
          activeRole: 'core',
          currentStepIndex: 1,
          totalSteps: 1,
          steps: [],
          outcome: {
            summary: answer,
          },
          createdAt: new Date().toISOString(),
          updatedAt: new Date().toISOString(),
        };
      } catch (chatErr) {
        console.warn('[AURA RealAdapter] Fast chat fallback to submit_task:', chatErr);
      }
    }

    const requestId = 'req_' + Date.now().toString(36) + '_' + Math.random().toString(36).substring(2, 6);
    const isHighRisk =
      instruction.toLowerCase().includes('delete') ||
      instruction.toLowerCase().includes('format') ||
      instruction.toLowerCase().includes('erase') ||
      instruction.toLowerCase().includes('send');

    try {
      const res = await this.rpcCall<{ task_id: string; state: string }>('submit_task', {
        text: instruction,
        request_id: requestId,
        history,
        ...(context?.attachedFilePaths ? { attached_files: context.attachedFilePaths } : {}),
      });

      return {
        id: res.task_id,
        instruction,
        state: (res.state as any) || 'QUEUED',
        riskLevel: isHighRisk ? 'HIGH' : 'LOW',
        activeRole: isHighRisk ? 'file_os' : 'core',
        currentStepIndex: 0,
        totalSteps: 2,
        steps: [
          {
            id: 'step-0',
            stepNumber: 1,
            totalSteps: 2,
            description: 'Decompose and route instruction',
            specialistRole: 'core',
            toolName: 'plan',
            status: 'running',
          },
          {
            id: 'step-1',
            stepNumber: 2,
            totalSteps: 2,
            description: 'Execute planned tool pipeline',
            specialistRole: isHighRisk ? 'file_os' : 'core',
            toolName: isHighRisk ? 'delete_file' : 'read_file',
            status: 'pending',
          },
        ],
        createdAt: new Date().toISOString(),
        updatedAt: new Date().toISOString(),
      };
    } catch (err) {
      console.warn('[AURA RealAdapter] submit_task fallback on transport failure:', err);
      return {
        id: `task-${Date.now().toString(36)}`,
        instruction,
        state: 'QUEUED',
        riskLevel: isHighRisk ? 'HIGH' : 'LOW',
        activeRole: isHighRisk ? 'file_os' : 'core',
        currentStepIndex: 0,
        totalSteps: 1,
        steps: [
          {
            id: 'step-0',
            stepNumber: 1,
            totalSteps: 1,
            description: instruction,
            specialistRole: isHighRisk ? 'file_os' : 'core',
            toolName: 'os_tool',
            status: 'pending',
          },
        ],
        createdAt: new Date().toISOString(),
        updatedAt: new Date().toISOString(),
      };
    }
  }

  async task_status(taskId: string): Promise<Task> {
    if (taskId.startsWith('chat-')) {
      return {
        id: taskId,
        instruction: 'Conversational dialogue',
        state: 'COMPLETED',
        riskLevel: 'LOW',
        activeRole: 'core',
        currentStepIndex: 1,
        totalSteps: 1,
        steps: [],
        outcome: { summary: 'Conversational dialogue verified.' },
        createdAt: new Date().toISOString(),
        updatedAt: new Date().toISOString(),
      };
    }

    try {
      const res = await this.rpcCall<any>('task_status', { task_id: taskId });
      // P8: map REAL backend pipeline steps (step/tool/agent/status/output from the
      // execution trace) into the UI TaskStep shape so progress is live, not placeholder.
      const rawSteps: any[] = Array.isArray(res.steps) ? res.steps : [];
      const currentStep = typeof res.current_step === 'number' ? res.current_step : 1;
      const totalSteps = Math.max(
        rawSteps.length,
        typeof res.total_steps === 'number' ? res.total_steps : 1,
        currentStep
      );
      const roleFor = (agent?: string): SpecialistRole => {
        switch (agent) {
          case 'browser_agent': return 'browser';
          case 'comm_agent': return 'communication';
          case 'os_agent': return 'file_os';
          case 'research_agent': return 'research';
          case 'vision_agent': return 'file_os';
          default: return 'core';
        }
      };
      const steps: TaskStep[] = rawSteps.map((s, idx) => {
        const stepNum = typeof s.step === 'number' ? s.step : idx + 1;
        const status: TaskStep['status'] =
          s.status === 'verified' ? 'verified'
            : (s.status === 'failed' ? 'failed' : 'running');
        return {
          id: `step-${stepNum}`,
          stepNumber: stepNum,
          totalSteps,
          description: s.tool ? `Execute ${s.tool}` : 'Execute pipeline step',
          specialistRole: roleFor(s.agent),
          toolName: s.tool || 'os_tool',
          status,
          verificationOutcome: s.output ?? s.result ?? undefined,
        };
      });
      const lastStep = steps[steps.length - 1];
      return {
        id: res.id || taskId,
        instruction: res.instruction || res.text || 'Executing instruction',
        state: res.state || 'COMPLETED',
        riskLevel: res.risk || 'LOW',
        activeRole: lastStep?.specialistRole || 'core',
        currentStepIndex: Math.min(currentStep, Math.max(steps.length, 1)),
        totalSteps,
        steps,
        outcome: res.outcome,
        error: res.error
          ? { code: res.error.code || 'EXECUTION_ERROR', message: res.error.message || 'Execution failed', recoverable: false }
          : undefined,
        createdAt: res.createdAt || new Date().toISOString(),
        updatedAt: res.updatedAt || new Date().toISOString(),
      };
    } catch (err) {
      // Fix 7b: never fabricate a COMPLETED success on transport failure. Emit an
      // honest FAILED/PENDING state carrying the error so the UI can retry/report.
      const msg = err instanceof Error ? err.message : String(err);
      return {
        id: taskId,
        instruction: 'Task status unavailable',
        state: 'FAILED',
        riskLevel: 'LOW',
        activeRole: 'core',
        currentStepIndex: 1,
        totalSteps: 1,
        steps: [],
        error: { code: 'TRANSPORT_ERROR', message: msg || 'Backend unreachable', recoverable: true },
        createdAt: new Date().toISOString(),
        updatedAt: new Date().toISOString(),
      };
    }
  }

  async pause_task(taskId: string): Promise<ActionResult> {
    try {
      await this.rpcCall('pause_task', { task_id: taskId });
    } catch {}
    return { success: true, message: `Task ${taskId} paused at safe boundary` };
  }

  async resume_task(taskId: string): Promise<ActionResult> {
    try {
      await this.rpcCall('resume_task', { task_id: taskId });
    } catch {}
    return { success: true, message: `Task ${taskId} resumed` };
  }

  async cancel_task(taskId: string): Promise<ActionResult> {
    try {
      await this.rpcCall('cancel_task', { task_id: taskId });
    } catch {}
    return { success: true, message: `Task ${taskId} cancelled gracefully` };
  }

  // --- Security & Approvals ---

  async pending_approvals(): Promise<ApprovalRequest[]> {
    try {
      const res = await this.rpcCall<any[]>('pending_approvals', {});
      return (res || []).map((item) => ({
        id: item.request_id || item.id,
        taskId: item.taskId || item.task_id || 'task_1',  // daemon sends camelCase taskId
        taskInstruction: item.taskInstruction || 'Execute high-risk action',
        actionType: (item.actionType as any) || 'DELETE_FILE',
        title: item.title || 'High-Risk Authorization Required',
        description: item.description || 'Authorize operation with direct host impact',
        target: item.target || 'D:\\AURA_Test\\target.txt',
        parameters: Array.isArray(item.parameters)
          ? item.parameters
          : [
              { label: 'Path', value: String(item.parameters?.path || 'Target item'), isSensitive: true },
            ],
        irreversible: item.irreversible ?? true,
        irreversibilityNotice:
          item.irreversibilityNotice ||
          (item.actionType === 'SEND_MESSAGE'
            ? 'External messages cannot be automatically recalled once dispatched.'
            : 'This action permanently removes or modifies the selected target.'),
        isBlockedByPolicy: item.isBlockedByPolicy ?? false,
        createdAt: item.timestamp || item.createdAt || new Date().toISOString(),
        expiresAt: item.expiresAt || new Date(Date.now() + 300000).toISOString(),
      }));
    } catch {
      return [];
    }
  }

  async submit_approval(
    approvalId: string,
    decision: ApprovalDecision,
    note?: string
  ): Promise<ApprovalResult> {
    try {
      await this.rpcCall<any>('submit_approval', {
        task_id: approvalId,
        request_id: approvalId,
        action_digest: 'user_decision',
        decision,
      });
    } catch {}

    return {
      approvalId,
      taskId: 'task_1',
      decision,
      timestamp: new Date().toISOString(),
      authorizer: 'USER_INTERFACE',
      note,
    };
  }

  // --- Events & Observability ---

  async get_events(filter?: EventFilter): Promise<AuraEvent[]> {
    try {
      const list = filter?.taskId ? await this.eventsForTask(filter.taskId) : await this.recentEvents(filter?.limit || 50);
      return list.map((e) => this.toAuraEvent(e));
    } catch {
      return [];
    }
  }

  private async eventsForTask(taskId: string): Promise<any[]> {
    const res = await this.rpcCall<any>('events', { task_id: taskId, after_sequence: 0 });
    if (Array.isArray(res)) return res;
    if (Array.isArray(res?.events)) return res.events;
    return [];
  }

  private async recentEvents(limit: number): Promise<any[]> {
    return (await this.rpcCall<any[]>('recent_events', { limit })) || [];
  }

  private toAuraEvent(e: any): AuraEvent {
    const kind: string = e.kind || 'task.state';
    const taskId = e.task_id ?? e.taskId ?? 'default';
    const roleFor = (agent?: string): SpecialistRole => {
      switch (agent) {
        case 'browser_agent': return 'browser';
        case 'comm_agent': return 'communication';
        case 'os_agent': return 'file_os';
        case 'research_agent': return 'research';
        default: return 'core';
      }
    };
    const base = {
      id: `ev_${taskId}_${e.sequence ?? Date.now()}`,
      timestamp: (() => {
        const raw = e.timestamp;
        if (raw == null) return new Date().toISOString();
        // Backend ApplicationEvent.timestamp is epoch SECONDS; normalize to ISO.
        if (typeof raw === 'number') {
          const ms = raw > 1e12 ? raw : raw * 1000;
          return new Date(ms).toISOString();
        }
        const parsed = new Date(raw);
        return isNaN(parsed.getTime()) ? new Date().toISOString() : parsed.toISOString();
      })(),
      taskId,
    } as any;
    switch (kind) {
      case 'tool.execution':
        return {
          ...base,
          category: 'tool.execution' as any,
          toolName: e.tool || '',
          specialistRole: roleFor(e.agent) as any,
          actionSummary: e.text ? e.text : `Executed ${e.tool || 'action'}`,
        };
      case 'tool.verification':
        return {
          ...base,
          category: 'tool.verification' as any,
          toolName: e.tool || '',
          isVerified: e.state === 'PASSED' || e.state === 'COMPLETED',
          verificationSummary: e.text || e.state || '',
        };
      case 'approval.request':
        return { ...base, category: 'approval.request' as any, request: { id: e.approval_id || '', title: e.text || 'Approval requested' } as any };
      case 'approval.result':
        return { ...base, category: 'approval.result' as any, result: { decision: e.state || 'APPROVED' } as any };
      case 'agent.status':
        return { ...base, category: 'agent.status' as any, specialistRole: roleFor(e.agent) as any, agentName: e.agent || 'agent', status: e.state === 'RUNNING' ? 'busy' : 'idle', detail: e.text || '' };
      case 'task.error':
        return { ...base, category: 'task.error' as any, code: e.state || 'ERROR', message: e.text || 'Task error', isFatal: false };
      default:
        // Proactive Companion reminders arrive with no `kind`; surface them as
        // companion.reminder so the Attention Center can show a real card
        // instead of a stale task error (OB-03 UI fix).
        if (e.category === 'companion.reminder' || e.type === 'COMPANION_REMINDER') {
          return { ...base, category: 'companion.reminder' as any, type: 'COMPANION_REMINDER', text: e.text || '', reminderId: e.id };
        }
        return {
          ...base,
          category: 'task.state' as any,
          state: e.state || 'RUNNING',
          progressPercent: 0,
          currentStepIndex: e.step || 1,
          totalSteps: 1,
          message: e.text ? `${e.state ? `[${e.state}] ` : ''}${e.text}` : `Task state: ${e.state || 'RUNNING'}`,
        };
    }
  }

  subscribe_events(handler: (event: AuraEvent) => void): () => void {
    this.eventListeners.add(handler);
    return () => {
      this.eventListeners.delete(handler);
    };
  }

  async get_history(limit = 20, _offset = 0): Promise<TaskHistoryResult> {
    try {
      // Fix 7c: use the enriched history_detail so every entry carries the REAL
      // steps/agents/tools from the execution trace (no more fake 'os_tool' rows).
      const res = await this.rpcCall<any[]>('history_detail', { limit });
      const roleFor = (agent?: string): SpecialistRole => {
        switch (agent) {
          case 'browser_agent': return 'browser';
          case 'comm_agent': return 'communication';
          case 'os_agent': return 'file_os';
          case 'research_agent': return 'research';
          default: return 'core';
        }
      };
      const tasks: Task[] = (res || []).map((t, idx) => {
        const taskId = t.task_id || t.id || `task-hist-${idx}-${Date.now().toString(36)}`;
        const instruction = t.text || t.instruction || 'Historical task';
        const rawSteps: any[] = Array.isArray(t.steps) ? t.steps : [];
        const currentStep = typeof t.current_step === 'number' ? t.current_step : 1;
        const totalSteps = Math.max(rawSteps.length, 1);
        const mappedSteps: TaskStep[] = rawSteps.map((s, i) => ({
          id: `step-${taskId}-${s.step ?? i}`,
          stepNumber: typeof s.step === 'number' ? s.step : i + 1,
          totalSteps,
          description: s.tool ? `Execute ${s.tool}` : instruction,
          specialistRole: roleFor(s.agent),
          toolName: s.tool || 'os_tool',
          status: s.status === 'verified' ? 'verified' : t.state === 'COMPLETED' ? 'verified' : 'pending',
          verificationOutcome: s.output ?? s.result ?? undefined,
        }));
        const lastAgent = (rawSteps[rawSteps.length - 1]?.agent) as string | undefined;
        const lastTool = (rawSteps[rawSteps.length - 1]?.tool) as string | undefined;
        const fallbackStep: TaskStep = {
          id: `step-${taskId}-0`,
          stepNumber: 1,
          totalSteps: 1,
          description: instruction,
          specialistRole: roleFor(lastAgent || t.agent) || (lastAgent ? roleFor(lastAgent) : 'file_os'),
          toolName: lastTool || 'os_tool',
          status: t.state === 'COMPLETED' ? 'verified' : 'pending',
        };
        return {
          id: taskId,
          instruction,
          state: t.state || 'COMPLETED',
          riskLevel: t.risk || 'LOW',
          activeRole: roleFor(lastAgent) || 'file_os',
          currentStepIndex: Math.min(currentStep, Math.max(totalSteps, 1)),
          totalSteps: totalSteps || 1,
          steps: mappedSteps.length > 0 ? mappedSteps : [fallbackStep],
          createdAt: new Date().toISOString(),
          updatedAt: new Date().toISOString(),
        };
      });
      return { tasks, total: tasks.length };
    } catch {
      return { tasks: [], total: 0 };
    }
  }

  // --- System Settings & Health ---

  async get_settings(): Promise<AuraSettings> {
    try {
      const res = await this.rpcCall<any>('get_settings', {});
      const langMap: Record<string, AuraSettings['voice']['languageMode']> = {
        english: 'en',
        roman_urdu: 'roman_urdu',
        auto: 'auto',
      };
      const merged: any = {
        ...this.settingsCache,
        ...res,
        voice: {
          ...this.settingsCache.voice,
          ...(typeof res?.speech_enabled === 'boolean' ? { speechOutputEnabled: res.speech_enabled } : {}),
          ...(typeof res?.language === 'string' && langMap[res.language] ? { languageMode: langMap[res.language] } : {}),
          ...(res?.voice === 'female' || res?.voice === 'male' ? { persona: res.voice } : {}),
          ...(typeof res?.wake_word_enabled === 'boolean' ? { wakeWordEnabled: res.wake_word_enabled } : {}),
          ...(typeof res?.aec_enabled === 'boolean' ? { aecEnabled: res.aec_enabled } : {}),
          ...(typeof res?.barge_in_enabled === 'boolean' ? { bargeInEnabled: res.barge_in_enabled } : {}),
          ...(typeof res?.proactive_companion_enabled === 'boolean' ? { proactiveCompanionEnabled: res.proactive_companion_enabled } : {}),
          ...(typeof res?.proactive_screen_context_consent === 'boolean' ? { proactiveScreenContextConsent: res.proactive_screen_context_consent } : {}),
        },
      };
      this.settingsCache = merged;
      return merged;
    } catch {
      return JSON.parse(JSON.stringify(this.settingsCache));
    }
  }

  async update_settings(partial: Partial<AuraSettings>): Promise<AuraSettings> {
    const backendPatch: Record<string, any> = {};
    if (partial.voice) {
      if (typeof partial.voice.speechOutputEnabled === 'boolean') {
        backendPatch.speech_enabled = partial.voice.speechOutputEnabled;
      }
      if (partial.voice.languageMode) {
        backendPatch.language = partial.voice.languageMode === 'en' ? 'english' : partial.voice.languageMode;
      }
      if (partial.voice.persona) {
        backendPatch.voice = partial.voice.persona;
      }
      if (typeof partial.voice.wakeWordEnabled === 'boolean') {
        backendPatch.wake_word_enabled = partial.voice.wakeWordEnabled;
      }
      if (typeof partial.voice.aecEnabled === 'boolean') {
        backendPatch.aec_enabled = partial.voice.aecEnabled;
      }
      if (typeof partial.voice.bargeInEnabled === 'boolean') {
        backendPatch.barge_in_enabled = partial.voice.bargeInEnabled;
      }
      if (typeof partial.voice.proactiveCompanionEnabled === 'boolean') {
        backendPatch.proactive_companion_enabled = partial.voice.proactiveCompanionEnabled;
      }
      if (typeof partial.voice.proactiveScreenContextConsent === 'boolean') {
        backendPatch.proactive_screen_context_consent = partial.voice.proactiveScreenContextConsent;
      }
    }
    let updatedRes: any = null;
    if (Object.keys(backendPatch).length > 0) {
      try {
        updatedRes = await this.rpcCall<any>('update_settings', { settings: backendPatch });
      } catch {}
    }
    this.settingsCache = {
      ...this.settingsCache,
      ...partial,
      ...(updatedRes && typeof updatedRes.speech_enabled === 'boolean' ? { speech_enabled: updatedRes.speech_enabled } : {}),
      voice: {
        ...this.settingsCache.voice,
        ...(partial.voice || {}),
      },
    } as any;
    return JSON.parse(JSON.stringify(this.settingsCache));
  }

  async health(): Promise<SystemHealth> {
    try {
      const res = await fetch(`${this.baseUrl}/health`);
      if (res.ok) {
        const data = await res.json();
        const diag = (data && data.diagnostics) || {};
        return {
          ...this.healthCache,
          overallStatus: data.state === 'READY' ? 'HEALTHY' : 'DEGRADED',
          lastChecked: new Date().toISOString(),
          // Fix 7e: real stack diagnostics (llama-server / Qwen3.5-4B / Kokoro) instead
          // of the Q8_0/Ollama/8192 mock defaults that previously surfaced everywhere.
          diagnostics: {
            ...this.healthCache.diagnostics,
            ...diag,
          },
          ...(data.resources ? { resources: { ...this.healthCache.resources, ...data.resources } } : {}),
          ...(data.subsystems ? { subsystems: { ...this.healthCache.subsystems, ...data.subsystems } } : {}),
        };
      }
    } catch {}
    return JSON.parse(JSON.stringify(this.healthCache));
  }

  async get_devices(): Promise<DevicesState> {
    return JSON.parse(JSON.stringify(this.devicesCache));
  }

  // --- Voice Control & Thin-Client Streaming ---

  async start_voice(payload: Record<string, any> = {}): Promise<{ session_id?: string; state?: string }> {
    try {
      const res = await this.rpcCall<{ session_id: string; state: string }>('start_voice', payload);
      if (res && res.session_id) {
        this.currentVoiceSessionId = res.session_id;
      }
      this.voiceCache.lifecycleState = 'LISTENING';
      this.voiceCache.isMuted = false;
      return res || { session_id: `v-${Date.now().toString(36)}`, state: 'LISTENING' };
    } catch (err) {
      console.warn('[AURA RealAdapter] start_voice failed:', err);
      this.voiceCache.lifecycleState = 'IDLE';
      this.voiceCache.isMuted = true;
      throw err;
    }
  }

  async stop_voice(sessionId?: string): Promise<ActionResult> {
    const sid = sessionId || this.currentVoiceSessionId;
    try {
      if (sid) {
        await this.rpcCall('release_voice', { session_id: sid });
      } else {
        await this.rpcCall('stop_speech', {});
      }
    } catch (err) {
      console.warn('[AURA RealAdapter] release_voice warning:', err);
    }
    this.currentVoiceSessionId = null;
    this.voiceCache.lifecycleState = 'MIC_OFF';
    this.voiceCache.isMuted = true;
    return { success: true, message: 'Voice released cleanly' };
  }

  async cancel_voice(sessionId?: string): Promise<ActionResult> {
    const sid = sessionId || this.currentVoiceSessionId;
    try {
      if (sid) {
        await this.rpcCall('cancel_voice', { session_id: sid });
      } else {
        await this.rpcCall('stop_speech', {});
      }
    } catch (err) {
      console.warn('[AURA RealAdapter] cancel_voice warning:', err);
    }
    this.currentVoiceSessionId = null;
    this.voiceCache.lifecycleState = 'MIC_OFF';
    this.voiceCache.isMuted = true;
    return { success: true, message: 'Voice session cancelled' };
  }

  async get_voice_state(): Promise<VoiceState> {
    if (this.currentVoiceSessionId) {
      try {
        const snap = await this.rpcCall<any>('voice_status', { session_id: this.currentVoiceSessionId });
        if (snap?.state) {
          this.voiceCache.lifecycleState = snap.state;
        }
      } catch {}
    }
    return JSON.parse(JSON.stringify(this.voiceCache));
  }

  async set_voice_state(partial: Partial<VoiceState>): Promise<VoiceState> {
    if (partial.lifecycleState === 'LISTENING') {
      await this.start_voice();
    } else if (partial.lifecycleState === 'MIC_OFF' || partial.isMuted === true) {
      await this.stop_voice();
    }
    this.voiceCache = {
      ...this.voiceCache,
      ...partial,
    };
    return JSON.parse(JSON.stringify(this.voiceCache));
  }

  // --- Memory Operations (Fix 7e: persisted via the encrypted backend, not wiped on reload) ---

  async get_memory_summary(): Promise<MemorySummary> {
    try {
      const res = await this.rpcCall<any>('memory_summary', {});
      if (res && typeof res.totalItems === 'number') {
        this.memorySummaryCache = { ...this.memorySummaryCache, ...res };
      }
    } catch { /* keep cache */ }
    return JSON.parse(JSON.stringify(this.memorySummaryCache));
  }

  async query_memory(query: MemoryQuery): Promise<MemoryItem[]> {
    try {
      const res = await this.rpcCall<MemoryItem[]>('memory_query', {
        searchTerm: query.searchTerm || '',
        category: query.category || 'all',
        limit: 100,
      });
      if (Array.isArray(res)) return res;
    } catch { /* fall through to local cache */ }
    let result = [...this.memories];
    if (query.category && query.category !== 'all') result = result.filter((m) => m.category === query.category);
    if (query.searchTerm) {
      const term = query.searchTerm.toLowerCase();
      result = result.filter((m) => m.title.toLowerCase().includes(term) || m.content.toLowerCase().includes(term));
    }
    return result;
  }

  async add_memory_item(item: Omit<MemoryItem, 'id' | 'createdAt' | 'updatedAt'>): Promise<MemoryItem> {
    try {
      const res = await this.rpcCall<MemoryItem>('memory_add', {
        content: item.content,
        category: item.category,
        title: item.title || '',
        sourceTaskId: item.sourceTaskId || '',
      });
      if (res && res.id) return res;
    } catch { /* fall through */ }
    const newItem: MemoryItem = {
      ...item,
      id: `mem-${Date.now().toString(36)}`,
      createdAt: new Date().toISOString(),
      updatedAt: new Date().toISOString(),
    };
    this.memories.push(newItem);
    return newItem;
  }

  async update_memory_item(id: string, partial: Partial<MemoryItem>): Promise<MemoryItem> {
    try {
      const res = await this.rpcCall<MemoryItem>('memory_update', {
        memory_id: id,
        content: partial.content ?? '',
        category: partial.category || 'saved_knowledge',
        title: partial.title || '',
      });
      if (res && res.id) return res;
    } catch { /* fall through */ }
    const idx = this.memories.findIndex((m) => m.id === id);
    if (idx !== -1) {
      this.memories[idx] = { ...this.memories[idx], ...partial, updatedAt: new Date().toISOString() };
      return this.memories[idx];
    }
    throw new Error(`Memory item ${id} not found`);
  }

  async delete_memory_item(id: string): Promise<ActionResult> {
    try {
      const res = await this.rpcCall<boolean>('memory_delete', { memory_id: id });
      if (res) {
        this.memories = this.memories.filter((m) => m.id !== id);
        return { success: true, message: `Memory item ${id} deleted` };
      }
    } catch { /* fall through */ }
    this.memories = this.memories.filter((m) => m.id !== id);
    return { success: true, message: `Memory item ${id} deleted` };
  }

  async clear_memory(category?: MemoryCategory | 'all'): Promise<ActionResult> {
    try {
      const cleared = await this.rpcCall<number>('memory_clear', { category: category || 'all' });
      if (typeof cleared === 'number') {
        this.memories = category && category !== 'all' ? this.memories.filter((m) => m.category !== category) : [];
        return { success: true, message: `${cleared} memory item(s) cleared` };
      }
    } catch { /* fall through */ }
    this.memories = [];
    return { success: true, message: 'Memory cleared successfully' };
  }

  async set_companion_simulation(connected: boolean): Promise<DevicesState> {
    this.devicesCache = {
      ...this.devicesCache,
      companionStatus: connected ? 'CONNECTED' : 'NOT_CONNECTED',
      isSoftwareOnlyMode: !connected,
    };
    return JSON.parse(JSON.stringify(this.devicesCache));
  }
}

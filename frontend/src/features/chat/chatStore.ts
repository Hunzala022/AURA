import { create } from 'zustand';
import { ChatMessage, ChatExecutionStep } from '@/types/chat';
import { AuraBackendAdapter } from '@/types/adapter';
import { speakAuraResponse, stopAuraSpeech } from '@/utils/speech';

interface ChatState {
  messages: ChatMessage[];
  isGenerating: boolean;
  activeTaskId: string | null;

  addMessage: (message: Omit<ChatMessage, 'id' | 'timestamp'>) => string;
  updateMessage: (id: string, partial: Partial<ChatMessage>) => void;
  appendVoiceTranscript: (
    text: string,
    taskId?: string,
    backend?: AuraBackendAdapter
  ) => void;
  sendUserMessage: (
    text: string,
    backend: AuraBackendAdapter,
    attachedPaths?: string[]
  ) => Promise<void>;
  resolveApproval: (
    messageId: string,
    decision: 'APPROVE' | 'DENY',
    backend: AuraBackendAdapter
  ) => Promise<void>;
  retryTask: (messageId: string, backend: AuraBackendAdapter) => Promise<void>;
  stopActiveTask: (backend: AuraBackendAdapter) => Promise<void>;
  clearHistory: () => void;
}

const INITIAL_MESSAGES: ChatMessage[] = [
  {
    id: 'msg-01',
    sender: 'user',
    text: 'Downloads folder check kro aur check karo ke recent report file kahan hai.',
    timestamp: new Date(Date.now() - 1000 * 60 * 12).toISOString(),
    languageDetected: 'roman_urdu',
  },
  {
    id: 'msg-02',
    sender: 'aura',
    text: 'Han, may Downloads directory scan kr raha hun aur recent documents ki list nikal raha hun.',
    timestamp: new Date(Date.now() - 1000 * 60 * 12 + 2000).toISOString(),
    languageDetected: 'roman_urdu',
    specialistRole: 'file_os',
    linkedTaskId: 'task-active-01',
    executionProgress: {
      status: 'verified',
      specialistRole: 'file_os',
      toolName: 'list_directory',
      summary: 'Target directory scanned and verified',
      steps: [
        { label: 'Verify path: C:\\Users\\User\\Downloads', toolName: 'check_path', status: 'verified' },
        { label: 'Filter documents modified in last 7 days', toolName: 'list_directory', status: 'verified' },
      ],
      outcome: 'Report found: Q3_Financial_Review.pdf (Modified yesterday, 4.2 MB)',
    },
  },
  {
    id: 'msg-03',
    sender: 'user',
    text: 'Purani database backup archive delete krdo taake disk space free ho sake.',
    timestamp: new Date(Date.now() - 1000 * 60 * 3).toISOString(),
    languageDetected: 'roman_urdu',
  },
  {
    id: 'msg-04',
    sender: 'aura',
    text: 'May ne file identify krli hai. Kyun ke ye high-risk destructive action hai jo Recycle Bin se recover nahi ho sakti, execution se pehle aapki explicit authorization darkar hai.',
    timestamp: new Date(Date.now() - 1000 * 60 * 3 + 1500).toISOString(),
    languageDetected: 'roman_urdu',
    specialistRole: 'file_os',
    linkedTaskId: 'task-active-02',
    approvalRequest: {
      id: 'appr-001',
      taskId: 'task-active-02',
      taskInstruction: 'Delete deprecated backup archive from Downloads folder',
      actionType: 'DELETE_FILE',
      title: 'Delete Backup Archive from Disk',
      target: 'C:\\Users\\User\\Downloads\\old_database_backup_2025.zip',
      description: 'Permanent removal of local NTFS file to free 2.4 GB storage.',
      parameters: [
        { label: 'Target Path', value: 'C:\\Users\\User\\Downloads\\old_database_backup_2025.zip' },
        { label: 'File Size', value: '2.4 GB' },
        { label: 'Last Modified', value: '14-Nov-2025 18:22' },
        { label: 'Irreversible', value: 'Yes (Bypasses Recycle Bin)' },
      ],
      irreversible: true,
      irreversibilityNotice: 'This action permanently removes the archive from NTFS. It cannot be recovered.',
      createdAt: new Date(Date.now() - 1000 * 60 * 3).toISOString(),
      isBlockedByPolicy: false,
    },
  },
];

// Exclusive audio playback sink tracker: ensures task settlement never triggers duplicate audio instances
const spokenTaskIds = new Set<string>();

export const useChatStore = create<ChatState>((set, get) => ({
  messages: INITIAL_MESSAGES,
  isGenerating: false,
  activeTaskId: null,


  addMessage: (msg) => {
    const id = `msg-${Date.now()}-${Math.random().toString(36).substring(2, 6)}`;
    const newMsg: ChatMessage = {
      ...msg,
      id,
      timestamp: new Date().toISOString(),
    };
    set((s) => ({ messages: [...s.messages, newMsg] }));
    return id;
  },

  updateMessage: (id, partial) => {
    set((s) => ({
      messages: s.messages.map((m) => (m.id === id ? { ...m, ...partial } : m)),
    }));
  },

  appendVoiceTranscript: (text, taskId, backend) => {
    const trimmed = text.trim();
    if (!trimmed) return;

    // Guard against duplicate transcript insertion
    const currentMessages = get().messages;
    if (taskId && currentMessages.some((m) => m.linkedTaskId === taskId)) {
      return;
    }
    const lastMsg = currentMessages[currentMessages.length - 1];
    if (lastMsg && lastMsg.sender === 'user' && lastMsg.text === trimmed) {
      return;
    }

    const userMsgId = `msg-u-voice-${Date.now()}`;
    const userMsg: ChatMessage = {
      id: userMsgId,
      sender: 'user',
      text: trimmed,
      timestamp: new Date().toISOString(),
      linkedTaskId: taskId,
    };

    if (!taskId) {
      set((s) => ({ messages: [...s.messages, userMsg] }));
      return;
    }

    const auraMsgId = `msg-a-voice-${Date.now()}`;
    const auraMsg: ChatMessage = {
      id: auraMsgId,
      sender: 'aura',
      text: 'Voice instruction received. Processing...',
      timestamp: new Date().toISOString(),
      specialistRole: 'core',
      linkedTaskId: taskId,
      executionProgress: {
        status: 'running',
        specialistRole: 'core',
        summary: 'Voice instruction received. Execution in progress.',
        steps: [],
      },
    };

    set((s) => ({
      messages: [...s.messages, userMsg, auraMsg],
      isGenerating: true,
      activeTaskId: taskId,
    }));

    if (backend) {
      let isSettled = false;
      const interval = setInterval(async () => {
        if (isSettled) return;
        try {
          const updated = await backend.task_status(taskId);
          if (isSettled) return;
          const currentMsg = get().messages.find((m) => m.id === auraMsgId);
          if (!currentMsg) return;

          if (
            updated.state === 'RUNNING' ||
            updated.state === 'PLANNING' ||
            (updated.state as string) === 'VERIFYING'
          ) {
            const previousSteps = currentMsg.executionProgress?.steps || [];
            const mergedSteps: ChatExecutionStep[] = (updated.steps || []).map((s, idx) => {
              const prev = previousSteps.find(
                (p) => p.id === s.id || (p.toolName === s.toolName && p.label === s.description)
              );
              const isPastStep = idx < updated.currentStepIndex;
              const status: ChatExecutionStep['status'] =
                isPastStep || s.status === 'verified' || prev?.status === 'verified'
                  ? 'verified'
                  : s.status;

              return {
                id: s.id || `step-${idx}`,
                label: s.description,
                toolName: s.toolName,
                status,
                observation: s.verificationOutcome || (s as any).observation,
              };
            });

            get().updateMessage(auraMsgId, {
              specialistRole: updated.activeRole || 'core',
              executionProgress: {
                status: (updated.state as string) === 'VERIFYING' ? 'verified' : 'running',
                specialistRole: updated.activeRole || 'core',
                summary: `Step ${updated.currentStepIndex + 1} of ${Math.max(updated.totalSteps, mergedSteps.length)}: ${updated.steps[updated.currentStepIndex]?.description || 'In progress'}`,
                steps: mergedSteps,
              },
            });
          }

          if (updated.state === 'WAITING_FOR_APPROVAL') {
            const approvals = await backend.pending_approvals();
            const matchingAppr = approvals.find((a) => a.taskId === taskId);
            if (matchingAppr) {
              get().updateMessage(auraMsgId, {
                approvalRequest: matchingAppr,
                text: 'This action falls under high-risk security policy. Please review the parameters below and decide.',
                executionProgress: {
                  status: 'waiting_approval',
                  specialistRole: updated.activeRole || 'core',
                  summary: 'Paused at authorization boundary',
                },
              });
            }
          } else if (updated.state === 'COMPLETED') {
            isSettled = true;
            clearInterval(interval);
            const outcomeSummary = updated.outcome?.summary || '';
            const completionText = outcomeSummary || 'Task completed.';

            set({ isGenerating: false, activeTaskId: null });
            get().updateMessage(auraMsgId, {
              text: completionText,
              specialistRole: updated.activeRole || 'core',
              executionProgress: {
                status: 'verified',
                specialistRole: updated.activeRole || 'core',
                outcome: outcomeSummary,
                steps: (updated.steps || []).map((s, idx) => ({
                  id: s.id || `step-${idx}`,
                  label: s.description,
                  toolName: s.toolName,
                  status: 'verified',
                  observation: s.verificationOutcome || (s as any).observation,
                })),
              },
            });
            // Double-Audio Echo Prevention & Exclusive Sink:
            try {
              const currentSettings = await backend.get_settings();
              const wasapiEnabled = (currentSettings as any)?.speech_enabled === true;
              if (!wasapiEnabled && outcomeSummary && (!taskId || !spokenTaskIds.has(taskId))) {
                if (taskId) spokenTaskIds.add(taskId);
                speakAuraResponse(outcomeSummary);
              }
            } catch {
              if (outcomeSummary && (!taskId || !spokenTaskIds.has(taskId))) {
                if (taskId) spokenTaskIds.add(taskId);
                speakAuraResponse(outcomeSummary);
              }
            }
          } else if (updated.state === 'FAILED' || updated.state === 'DENIED') {
            isSettled = true;
            clearInterval(interval);
            const failureText = `Execution stopped: ${updated.error?.message || 'Tool execution rejected or failed.'}`;
            set({ isGenerating: false, activeTaskId: null });
            get().updateMessage(auraMsgId, {
              text: failureText,
              specialistRole: updated.activeRole || 'core',
              errorDetails: updated.error
                ? {
                    code: updated.error.code,
                    message: updated.error.message,
                    suggestedRecovery: updated.error.suggestedAction,
                    recoverable: updated.error.recoverable,
                  }
                : undefined,
              executionProgress: {
                status: 'failed',
                specialistRole: updated.activeRole || 'core',
                steps: (updated.steps || []).map((s, idx) => ({
                  id: s.id || `step-${idx}`,
                  label: s.description,
                  toolName: s.toolName,
                  status: s.status,
                  observation: s.verificationOutcome || (s as any).observation,
                })),
              },
            });
          }
        } catch {
          // Continue polling until resolved
        }
      }, 750);
    }
  },

  sendUserMessage: async (text, backend, attachedPaths) => {
    // 1. Add user message
    const userMsgId = `msg-u-${Date.now()}`;
    const userMsg: ChatMessage = {
      id: userMsgId,
      sender: 'user',
      text,
      timestamp: new Date().toISOString(),
      attachedPaths,
    };

    set((s) => ({
      messages: [...s.messages, userMsg],
      isGenerating: true,
    }));

    // 2. Add placeholder A.U.R.A. response
    const auraMsgId = `msg-a-${Date.now()}`;
    const initialAuraText = 'Analyzing instruction and formulating deterministic execution plan...';

    const auraMsg: ChatMessage = {
      id: auraMsgId,
      sender: 'aura',
      text: initialAuraText,
      timestamp: new Date().toISOString(),
      specialistRole: 'core',
      executionProgress: {
        status: 'planning',
        specialistRole: 'core',
        summary: 'Formulating step plan',
      },
    };

    set((s) => ({ messages: [...s.messages, auraMsg] }));

    try {
      // Extract recent history (last 6 messages before in-flight response)
      const history = get()
        .messages.filter((m) => m.id !== auraMsgId)
        .slice(-6)
        .map((m) => ({ sender: m.sender, text: m.text }));

      // 3. Submit task to deterministic Python control plane
      const task = await backend.submit_task(text, {
        attachedFilePaths: attachedPaths,
        history,
      });

      // Immediate resolution for fast conversational dialogue
      if (task.state === 'COMPLETED') {
        const outcomeSummary =
          task.outcome?.summary ||
          (task.steps && task.steps[0] ? task.steps[0].description : '') ||
          'Operation completed.';

        set({ isGenerating: false, activeTaskId: null });
        get().updateMessage(auraMsgId, {
          linkedTaskId: task.id,
          specialistRole: task.activeRole || 'core',
          text: outcomeSummary,
          executionProgress: {
            status: 'verified',
            specialistRole: task.activeRole || 'core',
            outcome: outcomeSummary,
            steps: task.steps && task.steps.length > 0 && task.steps[0].toolName !== 'conversational_dialogue'
              ? task.steps.map((s) => ({
                  label: s.description,
                  toolName: s.toolName,
                  status: s.status,
                }))
              : [],
          },
        });

        // Double-Audio Echo Prevention & Exclusive Sink:
        // Because backend VoiceService (voice.py:434) already plays audio on Windows speakers
        // via WASAPI when speech_enabled is true, do NOT call speakAuraResponse() when backend
        // WASAPI audio is enabled. Only trigger frontend /api/tts playback if speech_enabled is false.
        try {
          const settings = await backend.get_settings();
          const wasapiEnabled = (settings as any)?.speech_enabled === true;
          if (!wasapiEnabled && outcomeSummary && !spokenTaskIds.has(task.id)) {
            spokenTaskIds.add(task.id);
            speakAuraResponse(outcomeSummary);
          }
        } catch {
          if (outcomeSummary && !spokenTaskIds.has(task.id)) {
            spokenTaskIds.add(task.id);
            speakAuraResponse(outcomeSummary);
          }
        }
        return;
      }

      set({ activeTaskId: task.id });

      // Update A.U.R.A. message with linked task
      get().updateMessage(auraMsgId, {
        linkedTaskId: task.id,
        specialistRole: task.activeRole || 'core',
        text: `Task scheduled with ${(task.activeRole || 'core').toUpperCase()}. Execution in progress.`,
        executionProgress: {
          status: 'running',
          specialistRole: task.activeRole || 'core',
          steps: task.steps.map((s) => ({
            label: s.description,
            toolName: s.toolName,
            status: s.status,
          })),
        },
      });

      // Poll task progress until settled (exclusive sink guard against duplicate audio instances)
      let isSettled = false;
      const interval = setInterval(async () => {
        if (isSettled) return;
        try {
          const updated = await backend.task_status(task.id);
          if (isSettled) return;
          const currentMsg = get().messages.find((m) => m.id === auraMsgId);
          if (!currentMsg) return;

          // 1. Live iterative multi-step progression (Observe -> Act)
          if (
            updated.state === 'RUNNING' ||
            updated.state === 'PLANNING' ||
            (updated.state as string) === 'VERIFYING'
          ) {
            const previousSteps = currentMsg.executionProgress?.steps || [];
            const mergedSteps: ChatExecutionStep[] = (updated.steps || []).map((s, idx) => {
              const prev = previousSteps.find(
                (p) => p.id === s.id || (p.toolName === s.toolName && p.label === s.description)
              );
              // Completed steps stay strictly verified and do not reset when planner dynamically adds subsequent steps
              const isPastStep = idx < updated.currentStepIndex;
              const status: ChatExecutionStep['status'] =
                isPastStep || s.status === 'verified' || prev?.status === 'verified'
                  ? 'verified'
                  : s.status;

              return {
                id: s.id || `step-${idx}`,
                label: s.description,
                toolName: s.toolName,
                status,
                observation: s.verificationOutcome || (s as any).observation,
              };
            });

            get().updateMessage(auraMsgId, {
              specialistRole: updated.activeRole || task.activeRole,
              executionProgress: {
                status: (updated.state as string) === 'VERIFYING' ? 'verified' : 'running',
                specialistRole: updated.activeRole || task.activeRole,
                summary: `Step ${updated.currentStepIndex + 1} of ${Math.max(updated.totalSteps, mergedSteps.length)}: ${updated.steps[updated.currentStepIndex]?.description || 'In progress'}`,
                steps: mergedSteps,
              },
            });
          }

          if (updated.state === 'WAITING_FOR_APPROVAL') {
            const approvals = await backend.pending_approvals();
            const matchingAppr = approvals.find((a) => a.taskId === task.id);
            if (matchingAppr) {
              get().updateMessage(auraMsgId, {
                approvalRequest: matchingAppr,
                text: 'This action falls under high-risk security policy. Please review the parameters below and decide.',
                executionProgress: {
                  status: 'waiting_approval',
                  specialistRole: task.activeRole || 'core',
                  summary: 'Paused at authorization boundary',
                },
              });
            }
          } else if (updated.state === 'COMPLETED') {
            isSettled = true;
            clearInterval(interval);
            const outcomeSummary = updated.outcome?.summary || '';
            const completionText = outcomeSummary || 'Task completed.';

            set({ isGenerating: false, activeTaskId: null });
            get().updateMessage(auraMsgId, {
              text: completionText,
              specialistRole: updated.activeRole || task.activeRole || 'core',
              executionProgress: {
                status: 'verified',
                specialistRole: updated.activeRole || task.activeRole || 'core',
                outcome: outcomeSummary,
                steps: (updated.steps || []).map((s, idx) => ({
                  id: s.id || `step-${idx}`,
                  label: s.description,
                  toolName: s.toolName,
                  status: 'verified',
                  observation: s.verificationOutcome || (s as any).observation,
                })),
              },
            });
            // Double-Audio Echo Prevention & Exclusive Sink:
            try {
              const currentSettings = await backend.get_settings();
              const wasapiEnabled = (currentSettings as any)?.speech_enabled === true;
              if (!wasapiEnabled && outcomeSummary && !spokenTaskIds.has(task.id)) {
                spokenTaskIds.add(task.id);
                speakAuraResponse(outcomeSummary);
              }
            } catch {
              if (outcomeSummary && !spokenTaskIds.has(task.id)) {
                spokenTaskIds.add(task.id);
                speakAuraResponse(outcomeSummary);
              }
            }
          } else if (updated.state === 'FAILED' || updated.state === 'DENIED') {
            isSettled = true;
            clearInterval(interval);
            const failureText = `Execution stopped: ${updated.error?.message || 'Tool execution rejected or failed.'}`;
            set({ isGenerating: false, activeTaskId: null });
            get().updateMessage(auraMsgId, {
              text: failureText,
              errorDetails: updated.error
                ? {
                    code: updated.error.code,
                    message: updated.error.message,
                    suggestedRecovery: updated.error.suggestedAction,
                    recoverable: updated.error.recoverable,
                  }
                : undefined,
              executionProgress: {
                status: 'failed',
                specialistRole: updated.activeRole || task.activeRole || 'core',
                steps: (updated.steps || []).map((s, idx) => ({
                  id: s.id || `step-${idx}`,
                  label: s.description,
                  toolName: s.toolName,
                  status: s.status,
                  observation: s.verificationOutcome || (s as any).observation,
                })),
              },
            });
            // Task status is presented over hardware by backend voice engine; do not double-play in browser
          }
        } catch {
          clearInterval(interval);
          set({ isGenerating: false, activeTaskId: null });
        }
      }, 800);
    } catch (err: any) {
      set({ isGenerating: false, activeTaskId: null });
      get().updateMessage(auraMsgId, {
        text: 'An error occurred while submitting task to the control plane.',
        errorDetails: {
          code: 'ERR_SUBMISSION',
          message: err?.message || 'Unable to submit task to Python backend.',
          recoverable: true,
        },
      });
    }
  },

  resolveApproval: async (messageId, decision, backend) => {
    const msg = get().messages.find((m) => m.id === messageId);
    if (!msg || !msg.approvalRequest) return;

    const apprId = msg.approvalRequest.id;
    await backend.submit_approval(apprId, decision);

    get().updateMessage(messageId, {
      approvalDecision: decision,
      text:
        decision === 'APPROVE'
          ? 'Action approved by user. Resuming deterministic tool execution...'
          : 'Action explicitly denied by user. Execution halted.',
      executionProgress: {
        status: decision === 'APPROVE' ? 'running' : 'failed',
        summary: decision === 'APPROVE' ? 'Approved by user' : 'Denied by user',
      },
    });
  },

  retryTask: async (messageId, backend) => {
    const msg = get().messages.find((m) => m.id === messageId);
    if (!msg || !msg.linkedTaskId) return;

    // Retry by re-submitting with recovery context
    const lastUserMsg = [...get().messages]
      .reverse()
      .find((m) => m.sender === 'user');

    if (lastUserMsg) {
      await get().sendUserMessage(lastUserMsg.text, backend);
    }
  },

  stopActiveTask: async (backend) => {
    stopAuraSpeech();
    try {
      await backend.stop_voice?.();
    } catch {}
    const activeId = get().activeTaskId;
    if (activeId) {
      await backend.cancel_task(activeId);
      set({ isGenerating: false, activeTaskId: null });
    }
  },

  clearHistory: () => {
    spokenTaskIds.clear();
    set({ messages: [] });
  },
}));

if (typeof window !== 'undefined') {
  (window as any).__aura_chatStore__ = useChatStore;
  (window as any).__aura_initialMessages__ = INITIAL_MESSAGES;
}


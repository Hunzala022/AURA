import { create } from 'zustand';
import { ChatMessage } from '@/types/chat';
import { AuraBackendAdapter } from '@/types/adapter';
import { speakAuraResponse, stopAuraSpeech } from '@/utils/speech';

interface ChatState {
  messages: ChatMessage[];
  isGenerating: boolean;
  activeTaskId: string | null;

  addMessage: (message: Omit<ChatMessage, 'id' | 'timestamp'>) => string;
  updateMessage: (id: string, partial: Partial<ChatMessage>) => void;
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

// Detect language between Roman Urdu and English
export function detectLanguage(text: string): 'roman_urdu' | 'en' {
  const romanUrduIndicators = [
    'kro',
    'karo',
    'hai',
    'hain',
    'may',
    'main',
    'mein',
    'krdo',
    'kardo',
    'bilkul',
    'baje',
    'kahan',
    'hoga',
    'raha',
    'rahi',
    'ab',
    'ye',
    'yeh',
    'aur',
    'ko',
    'ka',
    'ki',
    'ke',
    'bolo',
    'bhejo',
    'mil',
    'gai',
    'gaya',
    'kholo',
  ];

  const words = text.toLowerCase().split(/\s+/);
  const matches = words.filter((w) => romanUrduIndicators.includes(w));
  return matches.length > 0 ? 'roman_urdu' : 'en';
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

export const useChatStore = create<ChatState>((set, get) => ({
  messages: [],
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

  sendUserMessage: async (text, backend, attachedPaths) => {
    const lang = detectLanguage(text);

    // 1. Add user message
    const userMsgId = `msg-u-${Date.now()}`;
    const userMsg: ChatMessage = {
      id: userMsgId,
      sender: 'user',
      text,
      timestamp: new Date().toISOString(),
      languageDetected: lang,
      attachedPaths,
    };

    set((s) => ({
      messages: [...s.messages, userMsg],
      isGenerating: true,
    }));

    // 2. Add placeholder A.U.R.A. response
    const auraMsgId = `msg-a-${Date.now()}`;
    const initialAuraText =
      lang === 'roman_urdu'
        ? 'Theek hai, may is instruction ka jaiza le raha hun aur plan tayyar kr raha hun...'
        : 'Analyzing your instruction and formulating execution plan...';

    const auraMsg: ChatMessage = {
      id: auraMsgId,
      sender: 'aura',
      text: initialAuraText,
      timestamp: new Date().toISOString(),
      languageDetected: lang,
      specialistRole: 'supervisor',
      executionProgress: {
        status: 'planning',
        specialistRole: 'supervisor',
        summary: 'Formulating step plan',
      },
    };

    set((s) => ({ messages: [...s.messages, auraMsg] }));

    try {
      // 3. Submit task to deterministic Python control plane
      const task = await backend.submit_task(text, {
        attachedFilePaths: attachedPaths,
      });

      // Immediate resolution for fast conversational dialogue
      if (task.state === 'COMPLETED') {
        set({ isGenerating: false, activeTaskId: null });
        const outcomeSummary =
          task.outcome?.summary ||
          (task.steps && task.steps[0] ? task.steps[0].description : '') ||
          (lang === 'roman_urdu' ? 'Ji, main aapko sun sakta hoon.' : 'Yes, I can hear you clearly.');

        speakAuraResponse(outcomeSummary);
        get().updateMessage(auraMsgId, {
          linkedTaskId: task.id,
          specialistRole: task.activeRole || 'supervisor',
          text: outcomeSummary,
          executionProgress: {
            status: 'verified',
            specialistRole: task.activeRole || 'supervisor',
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
        return;
      }

      set({ activeTaskId: task.id });

      // Update A.U.R.A. message with linked task
      get().updateMessage(auraMsgId, {
        linkedTaskId: task.id,
        specialistRole: task.activeRole,
        text:
          lang === 'roman_urdu'
            ? `May ne task schedule krdiya hai (${task.activeRole.toUpperCase()}). Execution shuru ho chuki hai.`
            : `Task scheduled with ${task.activeRole.toUpperCase()}. Execution in progress.`,
        executionProgress: {
          status: 'running',
          specialistRole: task.activeRole,
          steps: task.steps.map((s) => ({
            label: s.description,
            toolName: s.toolName,
            status: s.status,
          })),
        },
      });

      // Poll task progress until settled
      const interval = setInterval(async () => {
        try {
          const updated = await backend.task_status(task.id);
          const currentMsg = get().messages.find((m) => m.id === auraMsgId);
          if (!currentMsg) return;

          if (updated.state === 'WAITING_FOR_APPROVAL') {
            const approvals = await backend.pending_approvals();
            const matchingAppr = approvals.find((a) => a.taskId === task.id);
            if (matchingAppr) {
              get().updateMessage(auraMsgId, {
                approvalRequest: matchingAppr,
                text:
                  lang === 'roman_urdu'
                    ? 'Ye action high-risk security policy ke tehat aata hai. Baraye meherbani parameters check krke approve ya deny karein.'
                    : 'This action falls under high-risk security policy. Please review the parameters below and decide.',
                executionProgress: {
                  status: 'waiting_approval',
                  specialistRole: task.activeRole,
                  summary: 'Paused at authorization boundary',
                },
              });
            }
          } else if (updated.state === 'COMPLETED') {
            clearInterval(interval);
            set({ isGenerating: false, activeTaskId: null });
            const outcomeSummary = updated.outcome?.summary || '';
            const completionText = outcomeSummary || (lang === 'roman_urdu' ? 'Kaam verified ho gaya.' : 'Task completed.');

            speakAuraResponse(completionText);
            get().updateMessage(auraMsgId, {
              text: completionText,
              executionProgress: {
                status: 'verified',
                specialistRole: task.activeRole,
                outcome: outcomeSummary,
                steps: updated.steps.map((s) => ({
                  label: s.description,
                  toolName: s.toolName,
                  status: s.status,
                })),
              },
            });
          } else if (updated.state === 'FAILED' || updated.state === 'DENIED') {
            clearInterval(interval);
            set({ isGenerating: false, activeTaskId: null });
            const failureText =
              lang === 'roman_urdu'
                ? `Execution fail ho gayi: ${updated.error?.message || 'Tool error reported.'}`
                : `Execution stopped: ${updated.error?.message || 'Tool execution rejected or failed.'}`;
            speakAuraResponse(failureText);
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
                specialistRole: task.activeRole,
              },
            });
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
    const activeId = get().activeTaskId;
    if (activeId) {
      await backend.cancel_task(activeId);
      set({ isGenerating: false, activeTaskId: null });
    }
  },

  clearHistory: () => set({ messages: [] }),
}));

if (typeof window !== 'undefined') {
  (window as any).__aura_chatStore__ = useChatStore;
  (window as any).__aura_initialMessages__ = INITIAL_MESSAGES;
}


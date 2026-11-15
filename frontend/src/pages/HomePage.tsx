import React, { useState, useEffect, useRef } from 'react';
import { useBackend } from '@/adapters/backendContext';
import { useQuery } from '@tanstack/react-query';
import { AuraLivingCore } from '@/visualizations/AuraLivingCore';
import { useUiStore } from '@/store/uiStore';
import { useChatStore } from '@/features/chat/chatStore';
import { Task } from '@/types/task';
import {
  Mic,
  MicOff,
  Send,
  Paperclip,
  ArrowRight,
  AlertTriangle,
  Pause,
  Play,
  XSquare,
  Clock,
  ChevronDown,
  ChevronUp,
  Shield,
  Activity,
} from 'lucide-react';
import { clsx } from 'clsx';
import { isAuraSpeaking } from '@/utils/speech';

export const HomePage: React.FC = () => {
  const backend = useBackend();
  const { setCurrentRoute, setActiveApprovalModalId, addToast } = useUiStore();
  const sendUserMessage = useChatStore((s) => s.sendUserMessage);
  const isGenerating = useChatStore((s) => s.isGenerating);
  const [instruction, setInstruction] = useState('');
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [showAdvancedDiagnostics, setShowAdvancedDiagnostics] = useState(false);
  const [elapsedSeconds, setElapsedSeconds] = useState(0);

  const [isRecording, setIsRecording] = useState(false);
  const isRecordingRef = useRef(false);
  const recognitionRef = useRef<any>(null);
  const silenceTimerRef = useRef<any>(null);
  const accumulatedTextRef = useRef<string>('');

  useEffect(() => {
    return () => {
      isRecordingRef.current = false;
      if (recognitionRef.current) {
        try {
          recognitionRef.current.stop();
        } catch {}
      }
      if (silenceTimerRef.current) clearTimeout(silenceTimerRef.current);
    };
  }, []);

  const handleToggleVoice = async () => {
    const SpeechRecognition =
      (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition;

    if (!isRecording) {
      isRecordingRef.current = true;
      setIsRecording(true);
      await backend.set_voice_state({ lifecycleState: 'LISTENING', isMuted: false });

      if (SpeechRecognition) {
        try {
          const rec = new SpeechRecognition();
          rec.continuous = true;
          rec.interimResults = true;
          rec.lang = 'en-IN';

          rec.onresult = (event: any) => {
            // Strict Half-Duplex Suppression: If AURA is speaking or generating, ignore speaker audio to prevent echo loop
            if (isAuraSpeaking() || isGenerating) {
              accumulatedTextRef.current = '';
              if (silenceTimerRef.current) clearTimeout(silenceTimerRef.current);
              return;
            }

            let fullTranscript = '';
            for (let i = 0; i < event.results.length; i++) {
              fullTranscript += event.results[i][0].transcript + ' ';
            }
            const trimmed = fullTranscript.trim();
            if (trimmed) {
              setInstruction(trimmed);
              accumulatedTextRef.current = trimmed;

              // Human-level turn-taking pause: 2000ms allows natural mid-sentence breathing pauses
              if (silenceTimerRef.current) clearTimeout(silenceTimerRef.current);
              silenceTimerRef.current = setTimeout(async () => {
                const textToSubmit = accumulatedTextRef.current.trim();
                if (textToSubmit && !isGenerating && !isAuraSpeaking()) {
                  setInstruction('');
                  accumulatedTextRef.current = '';
                  await sendUserMessage(textToSubmit, backend);
                  tasksQuery.refetch();
                  approvalsQuery.refetch();
                }
              }, 2000);
            }
          };

          rec.onerror = (err: any) => {
            console.warn('[Home Voice Recognition Error]', err);
            setIsRecording(false);
            isRecordingRef.current = false;
          };

          rec.onend = () => {
            if (isRecordingRef.current && recognitionRef.current) {
              try {
                recognitionRef.current.start();
              } catch {
                setTimeout(() => {
                  if (isRecordingRef.current && recognitionRef.current) {
                    try {
                      recognitionRef.current.start();
                    } catch {}
                  }
                }, 300);
              }
            } else {
              setIsRecording(false);
              isRecordingRef.current = false;
            }
          };

          rec.start();
          recognitionRef.current = rec;
          addToast({
            type: 'info',
            title: 'Microphone Active',
            message: 'A.U.R.A. is listening on Home! Speak your request in English or Roman Urdu.',
          });
        } catch (e: any) {
          console.error('Home speech recognition start failed:', e);
          setIsRecording(false);
          isRecordingRef.current = false;
        }
      } else {
        addToast({
          type: 'warning',
          title: 'Speech Recognition Unavailable',
          message: 'Web Speech API is not supported in this browser.',
        });
      }
    } else {
      isRecordingRef.current = false;
      setIsRecording(false);
      if (recognitionRef.current) {
        try {
          recognitionRef.current.stop();
        } catch {}
        recognitionRef.current = null;
      }
      if (silenceTimerRef.current) clearTimeout(silenceTimerRef.current);
      await backend.set_voice_state({ lifecycleState: 'MIC_OFF', isMuted: true });
    }
  };

  // Queries
  const healthQuery = useQuery({
    queryKey: ['health'],
    queryFn: () => backend.health(),
    refetchInterval: 3000,
  });

  const voiceQuery = useQuery({
    queryKey: ['home-voice'],
    queryFn: () => backend.get_voice_state(),
    refetchInterval: 2500,
  });

  const tasksQuery = useQuery({
    queryKey: ['home-tasks'],
    queryFn: () => backend.get_history(10, 0),
    refetchInterval: 2000,
  });

  const approvalsQuery = useQuery({
    queryKey: ['home-approvals'],
    queryFn: () => backend.pending_approvals(),
    refetchInterval: 2000,
  });

  const tasks = tasksQuery.data?.tasks ?? [];
  const pendingApprovals = approvalsQuery.data ?? [];
  const health = healthQuery.data;
  const voice = voiceQuery.data;

  // Active in-flight task
  const inFlightTask: Task | undefined = tasks.find(
    (t) =>
      t.state === 'RUNNING' ||
      t.state === 'PLANNING' ||
      t.state === 'WAITING_FOR_APPROVAL' ||
      (t.state as string) === 'VERIFYING' ||
      t.state === 'QUEUED' ||
      t.state === 'PAUSED' ||
      t.state === 'CANCELLING'
  );

  const recentFinishedTask: Task | undefined = (() => {
    if (inFlightTask || !tasks[0]) return undefined;
    if (tasks[0].state !== 'COMPLETED' && tasks[0].state !== 'FAILED' && tasks[0].state !== 'DENIED') return undefined;
    const taskTime = new Date(tasks[0].updatedAt || tasks[0].createdAt).getTime();
    if (isNaN(taskTime)) return undefined;
    const diff = Date.now() - taskTime;
    return diff >= 0 && diff < 8000 ? tasks[0] : undefined;
  })();

  const activeTask: Task | undefined = inFlightTask ?? recentFinishedTask;

  // Elapsed timer
  useEffect(() => {
    if (!activeTask || activeTask.state === 'PAUSED' || activeTask.state === 'COMPLETED') {
      return;
    }
    const interval = setInterval(() => {
      setElapsedSeconds((prev) => prev + 1);
    }, 1000);
    return () => clearInterval(interval);
  }, [activeTask]);

  useEffect(() => {
    if (activeTask) {
      const created = new Date(activeTask.createdAt).getTime();
      const diff = Math.max(0, Math.floor((Date.now() - created) / 1000));
      setElapsedSeconds(diff);
    } else {
      setElapsedSeconds(0);
    }
  }, [activeTask?.id]);

  const handleQuickSubmit = async (e?: React.FormEvent) => {
    e?.preventDefault();
    const textToSubmit = instruction.trim();
    if (!textToSubmit || isSubmitting) return;
    setIsSubmitting(true);
    setInstruction('');
    try {
      await sendUserMessage(textToSubmit, backend);
      tasksQuery.refetch();
      approvalsQuery.refetch();
    } finally {
      setIsSubmitting(false);
    }
  };

  const handlePause = async (taskId: string) => {
    const res = await backend.pause_task(taskId);
    tasksQuery.refetch();
    addToast({
      type: res.success ? 'info' : 'warning',
      title: res.success ? 'Task Paused' : 'Action Failed',
      message: res.message,
    });
  };

  const handleResume = async (taskId: string) => {
    const res = await backend.resume_task(taskId);
    tasksQuery.refetch();
    addToast({
      type: res.success ? 'info' : 'warning',
      title: res.success ? 'Task Resumed' : 'Action Failed',
      message: res.message,
    });
  };

  const handleCancel = async (taskId: string) => {
    await backend.cancel_task(taskId);
    tasksQuery.refetch();
    addToast({
      type: 'warning',
      title: 'Cancelling Task Safely',
      message: 'Unwinding active tool step before stopping...',
    });
  };

  return (
    <div className="flex flex-col max-w-2xl mx-auto px-4 py-3 space-y-5 text-slate-100 font-sans animate-fade-in">
      {/* 1. Primary Focal Region: The Living Presence */}
      <div className="w-full flex flex-col items-center justify-center pt-1">
        <AuraLivingCore
          taskState={activeTask ? activeTask.state : 'IDLE'}
          speechState={voice?.lifecycleState}
          activeRole={activeTask?.activeRole}
          activeToolName={activeTask?.steps[activeTask.currentStepIndex]?.toolName}
          progressPercent={
            activeTask ? Math.round(((activeTask.currentStepIndex + 1) / activeTask.totalSteps) * 100) : 0
          }
          onClick={() => {
            if (activeTask) {
              setCurrentRoute('tasks');
            }
          }}
        />
      </div>

      {/* 3. Action Surface: Connected Context (Approval / In-Flight Task / Input) */}
      <div className="w-full space-y-3">
        {pendingApprovals.length > 0 ? (
          // Critical High-Risk Approval Card
          <div
            onClick={() => {
              setActiveApprovalModalId(pendingApprovals[0].id);
              setCurrentRoute('tasks');
            }}
            className="p-3.5 rounded-xl bg-[#171B23] border border-[#D98938]/30 hover:border-[#D98938]/50 flex items-center justify-between cursor-pointer transition-all shadow-md group"
          >
            <div className="flex items-center gap-3">
              <div className="p-2 rounded-lg bg-[#D98938]/10 text-[#D98938] shrink-0">
                <AlertTriangle className="w-4 h-4" />
              </div>
              <div className="space-y-0.5 text-left">
                <span className="text-[11px] font-medium text-[#D98938] block">
                  Authorization Required
                </span>
                <p className="text-xs font-semibold text-slate-100">{pendingApprovals[0].title}</p>
                <p className="text-[11px] text-slate-400 font-mono truncate max-w-md">
                  {pendingApprovals[0].target}
                </p>
              </div>
            </div>
            <button
              onClick={(e) => {
                e.stopPropagation();
                setActiveApprovalModalId(pendingApprovals[0].id);
                setCurrentRoute('tasks');
              }}
              className="px-3.5 py-1.5 rounded-lg bg-[#D98938] hover:bg-[#E59747] text-[#0B0D11] font-semibold text-xs tracking-tight transition-colors shrink-0"
            >
              Review Action →
            </button>
          </div>
        ) : activeTask && (activeTask.state === 'RUNNING' || activeTask.state === 'PLANNING' || activeTask.state === 'PAUSED' || (activeTask.state as string) === 'VERIFYING') ? (
          // Active Work In-Flight Card
          <div className="p-3.5 rounded-xl bg-[#11141A] border border-white/[0.08] flex items-center justify-between shadow-sm">
            <div className="flex items-center gap-3">
              <div className="p-2 rounded-lg bg-[#3E9B9E]/10 text-[#3E9B9E] shrink-0">
                <Clock className={clsx("w-4 h-4", activeTask.state !== 'PAUSED' && "animate-spin")} />
              </div>
              <div className="space-y-0.5 text-left">
                <div className="flex items-center gap-2">
                  <span className="text-[11px] font-medium text-[#3E9B9E]">
                    Step {activeTask.currentStepIndex + 1} of {activeTask.totalSteps}
                  </span>
                  <span className="text-[11px] text-slate-500 font-mono">
                    {Math.floor(elapsedSeconds / 60)}m {elapsedSeconds % 60}s
                  </span>
                </div>
                <p className="text-xs font-semibold text-slate-100">{activeTask.instruction}</p>
                <p className="text-[11px] text-slate-400">
                  {activeTask.steps[activeTask.currentStepIndex]?.description || 'Executing verified step'}
                </p>
              </div>
            </div>

            <div className="flex items-center gap-1.5">
              {activeTask.state === 'PAUSED' ? (
                <button
                  onClick={() => handleResume(activeTask.id)}
                  className="p-1.5 rounded-lg bg-[#1E232E] hover:bg-slate-700 text-[#3E9B9E] transition-colors"
                  title="Resume task"
                >
                  <Play className="w-3.5 h-3.5" />
                </button>
              ) : (
                <button
                  onClick={() => handlePause(activeTask.id)}
                  className="p-1.5 rounded-lg bg-[#1E232E] hover:bg-slate-700 text-slate-300 transition-colors"
                  title="Pause task safely"
                >
                  <Pause className="w-3.5 h-3.5" />
                </button>
              )}
              <button
                onClick={() => handleCancel(activeTask.id)}
                className="p-1.5 rounded-lg bg-[#1E232E] hover:bg-[#C04D4A]/20 text-slate-400 hover:text-[#C04D4A] transition-colors"
                title="Cancel task"
              >
                <XSquare className="w-3.5 h-3.5" />
              </button>
              <button
                onClick={() => setCurrentRoute('tasks')}
                className="px-2.5 py-1 rounded-lg bg-[#1E232E] hover:bg-slate-700 text-slate-200 text-xs font-medium flex items-center gap-1 transition-colors"
              >
                Details <ArrowRight className="w-3 h-3" />
              </button>
            </div>
          </div>
        ) : null}

        {/* Multimodal Command Input Bar */}
        <form
          onSubmit={handleQuickSubmit}
          className="relative flex items-center bg-[#11141A] border border-white/[0.08] hover:border-white/[0.12] rounded-xl p-1.5 shadow-md focus-within:border-[#3E9B9E]/50 transition-all"
        >
          <button
            type="button"
            className="p-2 text-slate-400 hover:text-slate-200 transition-colors rounded-lg"
            title="Attach file or context"
          >
            <Paperclip className="w-4 h-4" />
          </button>

          <input
            type="text"
            value={instruction}
            onChange={(e) => setInstruction(e.target.value)}
            placeholder="Ask A.U.R.A. anything in English or Roman Urdu..."
            className="flex-1 bg-transparent px-3 py-1 text-xs text-slate-100 placeholder-slate-500 focus:outline-none"
            aria-label="Direct command input"
          />

          <button
            type="button"
            onClick={handleToggleVoice}
            className={clsx(
              'p-2 transition-colors rounded-lg mr-1',
              isRecording
                ? 'bg-[#3E9B9E]/20 text-[#3E9B9E] animate-pulse border border-[#3E9B9E]/40'
                : 'text-slate-400 hover:text-[#3E9B9E]'
            )}
            title={isRecording ? 'Click to stop listening' : 'Start voice listening'}
          >
            {isRecording ? <MicOff className="w-4 h-4 text-[#3E9B9E]" /> : <Mic className="w-4 h-4" />}
          </button>

          <button
            type="submit"
            disabled={!instruction.trim() || isSubmitting}
            className={clsx(
              'px-3.5 py-1.5 rounded-lg text-xs font-medium tracking-tight transition-all flex items-center gap-1.5',
              instruction.trim()
                ? 'bg-[#3E9B9E] hover:bg-[#4EAAB0] text-[#0B0D11] font-semibold shadow-sm'
                : 'bg-[#1E232E] text-slate-500 cursor-not-allowed'
            )}
          >
            <span>Run</span>
            <Send className="w-3 h-3" />
          </button>
        </form>
      </div>

      {/* 4. Calm Grounded Status Row (Refined Editorial Layout) */}
      <div className="w-full pt-1 flex items-center justify-between text-xs text-slate-400">
        <div className="flex items-center gap-2">
          <span
            className={clsx(
              'w-1.5 h-1.5 rounded-full',
              pendingApprovals.length > 0 || activeTask?.state === 'WAITING_FOR_APPROVAL'
                ? 'bg-[#D98938]'
                : activeTask?.state === 'FAILED'
                ? 'bg-[#C04D4A]'
                : 'bg-[#43A077]'
            )}
          />
          <span data-testid="home-status-text">
            {pendingApprovals.length > 0 || activeTask?.state === 'WAITING_FOR_APPROVAL'
              ? 'Paused at safety gate'
              : activeTask?.state === 'FAILED'
              ? 'Execution interrupted'
              : 'System ready'}
          </span>
        </div>

        <div className="flex items-center gap-1.5 text-slate-500 text-[11px]" data-testid="home-task-metric">
          <Activity className="w-3.5 h-3.5 text-[#3E9B9E]" />
          <span>
            {pendingApprovals.length > 0 || inFlightTask?.state === 'WAITING_FOR_APPROVAL'
              ? `${Math.max(pendingApprovals.length, inFlightTask?.state === 'WAITING_FOR_APPROVAL' ? 1 : 0)} approval pending`
              : inFlightTask
              ? '1 task in flight'
              : 'No active tasks'}
          </span>
        </div>

        <div className="flex items-center gap-1.5 text-slate-500 text-[11px]">
          <Shield className="w-3.5 h-3.5 text-[#43A077]" />
          <span>Deterministic policy</span>
        </div>
      </div>

      {/* 5. Progressive Disclosure: Power-User Diagnostics Drawer */}
      <div className="w-full pt-1">
        <button
          onClick={() => setShowAdvancedDiagnostics(!showAdvancedDiagnostics)}
          className="w-full py-1 flex items-center justify-center gap-1.5 text-[11px] text-slate-500 hover:text-slate-300 transition-colors"
        >
          {showAdvancedDiagnostics ? <ChevronUp className="w-3 h-3" /> : <ChevronDown className="w-3 h-3" />}
          <span>{showAdvancedDiagnostics ? 'Hide system diagnostics' : 'Advanced system diagnostics'}</span>
        </button>

        {showAdvancedDiagnostics && health && (
          <div className="mt-2.5 p-3.5 rounded-xl bg-[#0B0D11] border border-white/[0.06] grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs font-mono text-slate-400 animate-fade-in">
            <div className="space-y-0.5">
              <span className="text-[10px] text-slate-600 uppercase block">Host CPU</span>
              <p className="text-slate-200">{health.resources.cpuUsagePercent}%</p>
            </div>
            <div className="space-y-0.5">
              <span className="text-[10px] text-slate-600 uppercase block">Host RAM</span>
              <p className="text-slate-200">{health.resources.ramUsedGb} GB / {health.resources.ramTotalGb} GB</p>
            </div>
            <div className="space-y-0.5">
              <span className="text-[10px] text-slate-600 uppercase block">Local Model</span>
              <p className="text-[#3E9B9E] truncate">{health.diagnostics.modelName}</p>
            </div>
            <div className="space-y-0.5">
              <span className="text-[10px] text-slate-600 uppercase block">Inference Speed</span>
              <p className="text-slate-200">{health.diagnostics.tokensPerSecond} tok/s</p>
            </div>
          </div>
        )}
      </div>
    </div>
  );
};

import React, { useState, useRef, useEffect } from 'react';
import { clsx } from 'clsx';
import { useBackend } from '@/adapters/backendContext';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { Button } from '@/components/primitives/Button/Button';
import { Badge } from '@/components/primitives/Badge/Badge';
import {
  Mic,
  MicOff,
  Radio,
  Activity,
  Cpu,
  Volume2,
  ShieldCheck,
  ChevronDown,
} from 'lucide-react';
import { SpeechLifecycleState } from '@/types/voice';

export const MicrophonePrivacyControl: React.FC = () => {
  const backend = useBackend();
  const queryClient = useQueryClient();
  const [isOpen, setIsOpen] = useState(false);
  const popoverRef = useRef<HTMLDivElement>(null);

  const voiceQuery = useQuery({
    queryKey: ['voice-state'],
    queryFn: () => backend.get_voice_state(),
    refetchInterval: 2500,
  });

  const toggleMuteMutation = useMutation({
    mutationFn: async (currentlyMuted: boolean) => {
      const nextState: SpeechLifecycleState = currentlyMuted ? 'MIC_READY' : 'MIC_OFF';
      return backend.set_voice_state({
        lifecycleState: nextState,
        isMuted: !currentlyMuted,
      });
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['voice-state'] });
    },
  });

  const voice = voiceQuery.data;
  const isMuted = voice?.lifecycleState === 'MIC_OFF' || voice?.isMuted;

  // Close on outside click
  useEffect(() => {
    const handleClickOutside = (e: MouseEvent) => {
      if (popoverRef.current && !popoverRef.current.contains(e.target as Node)) {
        setIsOpen(false);
      }
    };
    if (isOpen) {
      document.addEventListener('mousedown', handleClickOutside);
    }
    return () => document.removeEventListener('mousedown', handleClickOutside);
  }, [isOpen]);

  const stateConfig: Record<
    SpeechLifecycleState,
    { label: string; icon: React.ReactNode; colorClasses: string; description: string }
  > = {
    MIC_OFF: {
      label: 'Mic Disabled (Muted)',
      icon: <MicOff className="w-3.5 h-3.5 text-text-muted" />,
      colorClasses: 'bg-surface-sunken text-text-disabled border-border-subtle hover:border-border-medium',
      description: 'Microphone stream is stopped. Complete privacy guarantee.',
    },
    MIC_READY: {
      label: 'Mic Armed (Ready)',
      icon: <Mic className="w-3.5 h-3.5 text-accent-primary" />,
      colorClasses: 'bg-surface-raised text-text-primary border-border-medium hover:border-accent-primary/50',
      description: 'Ready for push-to-talk voice commands.',
    },
    LISTENING: {
      label: 'LISTENING NOW',
      icon: <Radio className="w-3.5 h-3.5 text-status-success animate-pulse" />,
      colorClasses: 'bg-status-success-bg text-status-success border-status-success-border font-bold animate-pulse',
      description: 'Actively capturing speech input from your microphone.',
    },
    TRANSCRIBING: {
      label: 'Transcribing Speech',
      icon: <Activity className="w-3.5 h-3.5 text-status-info animate-spin" />,
      colorClasses: 'bg-status-info-bg text-status-info border-status-info-border',
      description: 'Converting speech audio to Roman Urdu / English text locally.',
    },
    PROCESSING: {
      label: 'Processing Plan',
      icon: <Cpu className="w-3.5 h-3.5 text-status-warning animate-pulse" />,
      colorClasses: 'bg-status-warning-bg text-status-warning border-status-warning-border',
      description: 'Evaluating spoken request against deterministic execution policies.',
    },
    SPEAKING: {
      label: 'Playing Speech',
      icon: <Volume2 className="w-3.5 h-3.5 text-agent-browser animate-bounce" />,
      colorClasses: 'bg-accent-subtle text-accent-primary border-accent-primary/30',
      description: 'Synthesizing voice response through local audio speakers.',
    },
    IDLE: {
      label: 'Idle (Standby)',
      icon: <MicOff className="w-3.5 h-3.5 text-text-muted" />,
      colorClasses: 'bg-surface-sunken text-text-disabled border-border-subtle hover:border-border-medium',
      description: 'Microphone stream is idle. Complete privacy guarantee.',
    },
  };

  const currentState = voice?.lifecycleState ?? 'MIC_OFF';
  const currentConfig = stateConfig[currentState] || stateConfig.MIC_OFF;

  return (
    <div className="relative" ref={popoverRef}>
      {/* Pill Trigger */}
      <button
        onClick={() => setIsOpen(!isOpen)}
        aria-haspopup="dialog"
        aria-expanded={isOpen}
        className={clsx(
          'flex items-center gap-2 px-3 py-1 rounded-full text-xs font-medium border select-none transition-all cursor-pointer shadow-xs',
          currentConfig.colorClasses
        )}
        title="Microphone Privacy State (Click to manage)"
      >
        <span aria-hidden="true">{currentConfig.icon}</span>
        <span>{currentConfig.label}</span>
        <ChevronDown className={clsx('w-3 h-3 text-text-muted transition-transform', isOpen && 'rotate-180')} />
      </button>

      {/* Accessible Popover */}
      {isOpen && (
        <div
          role="dialog"
          aria-label="Microphone Privacy & Audio Controls"
          className="absolute right-0 mt-2 w-80 bg-surface-raised border border-border-medium rounded-xl shadow-2xl p-4 flex flex-col gap-3.5 z-50 animate-scale-in"
        >
          {/* Header */}
          <div className="flex items-center justify-between border-b border-border-subtle pb-2.5">
            <div className="flex items-center gap-2">
              <ShieldCheck className="w-4 h-4 text-status-success" />
              <span className="text-xs font-semibold text-text-primary">Microphone Privacy Control</span>
            </div>
            <Badge variant={isMuted ? 'default' : 'success'} size="sm">
              {isMuted ? 'OFFLINE' : 'ONLINE'}
            </Badge>
          </div>

          {/* Current State Explanation */}
          <div className="p-2.5 rounded-lg bg-surface-sunken border border-border-subtle flex flex-col gap-1">
            <span className="text-xs font-semibold text-text-primary flex items-center gap-1.5">
              {currentConfig.icon}
              <span>{currentConfig.label}</span>
            </span>
            <p className="text-[11px] text-text-secondary leading-normal">
              {currentConfig.description}
            </p>
          </div>

          {/* Controls */}
          <div className="flex flex-col gap-2">
            <div className="flex items-center justify-between text-xs">
              <span className="text-text-secondary font-medium">Master Audio Capture:</span>
              <Button
                size="sm"
                variant={isMuted ? 'primary' : 'destructive'}
                onClick={() => toggleMuteMutation.mutate(Boolean(isMuted))}
                leftIcon={isMuted ? <Mic className="w-3.5 h-3.5" /> : <MicOff className="w-3.5 h-3.5" />}
              >
                {isMuted ? 'Enable Mic' : 'Mute Mic Now'}
              </Button>
            </div>

            <div className="pt-2 border-t border-border-subtle text-xs space-y-1.5 text-text-muted">
              <div className="flex justify-between">
                <span>Input Device:</span>
                <span className="font-mono text-text-primary truncate max-w-[140px]">
                  {voice?.inputDevice.name || 'Default Microphone'}
                </span>
              </div>
              <div className="flex justify-between">
                <span>Language Detection:</span>
                <span className="text-text-primary font-semibold">Auto (Roman Urdu / English)</span>
              </div>
              <div className="flex justify-between">
                <span>Push-To-Talk Shortcut:</span>
                <kbd className="font-mono text-[10px] bg-surface-sunken px-1.5 py-0.5 rounded border border-border-subtle">
                  Space
                </kbd>
              </div>
            </div>
          </div>

          {/* Privacy Footnote */}
          <div className="pt-2 border-t border-border-subtle text-[10px] text-text-muted flex items-center gap-1.5">
            <ShieldCheck className="w-3.5 h-3.5 text-status-success shrink-0" />
            <span>Voice audio is processed locally by A.U.R.A. on this workstation.</span>
          </div>
        </div>
      )}
    </div>
  );
};

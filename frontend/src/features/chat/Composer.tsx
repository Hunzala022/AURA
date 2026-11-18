import React, { useState, useRef, useEffect } from 'react';
import { Button } from '@/components/primitives/Button/Button';
import { Card } from '@/components/primitives/Card/Card';
import { AttachmentModal } from './AttachmentModal';
import {
  Send,
  Mic,
  Paperclip,
  XSquare,
  X,
  FileText,
  Radio,
} from 'lucide-react';
import { useUiStore } from '@/store/uiStore';
import { useBackend } from '@/adapters/backendContext';
import { useChatStore } from './chatStore';

export interface ComposerProps {
  onSendMessage: (text: string, attachedPaths?: string[]) => Promise<void>;
  onStop: () => void;
  isGenerating: boolean;
}

export const Composer: React.FC<ComposerProps> = ({
  onSendMessage,
  onStop,
  isGenerating,
}) => {
  const backend = useBackend();
  const { addToast } = useUiStore();
  const [inputText, setInputText] = useState('');
  const [attachedPaths, setAttachedPaths] = useState<string[]>([]);
  const [isAttachmentModalOpen, setIsAttachmentModalOpen] = useState(false);
  const [isRecording, setIsRecording] = useState(false);
  const [voiceSessionId, setVoiceSessionId] = useState<string | null>(null);
  const textareaRef = useRef<HTMLTextAreaElement>(null);

  // Synchronize with backend Voice Engine events (Thin Client Presenter)
  useEffect(() => {
    const unsubscribe = backend.subscribe_events((event: any) => {
      if (
        event.category === 'voice.state' ||
        event.category === 'speech.state' ||
        event.type === 'SPEECH_STATE'
      ) {
        const state = event.state || event.speechState || event.payload?.state;
        if (state === 'LISTENING' || state === 'STARTING') {
          setIsRecording(true);
        } else if (state === 'IDLE' || state === 'MIC_OFF') {
          setIsRecording(false);
        }
      }

      // 2. Server-side finalized transcript events
      if (
        event.category === 'voice.transcript' ||
        event.type === 'VOICE_TRANSCRIPT' ||
        event.type === 'SPEECH_TRANSCRIPT'
      ) {
        const text = event.text ?? event.payload?.text ?? event.payload?.transcript;
        const taskId = event.taskId || event.task_id || event.payload?.task_id || event.payload?.taskId;
        if (text) {
          setInputText(text);
          // Ensure immediate height calculation on populated transcript
          if (textareaRef.current) {
            textareaRef.current.value = text;
            textareaRef.current.style.height = 'auto';
            textareaRef.current.style.height = `${Math.min(textareaRef.current.scrollHeight, 180)}px`;
          }
          try {
            useChatStore.getState().appendVoiceTranscript(text, taskId, backend);
          } catch {}
        }
      }
    });

    return () => unsubscribe();
  }, [backend]);

  // Clean auto-resize helper for textarea
  const adjustTextareaHeight = () => {
    if (textareaRef.current) {
      textareaRef.current.style.height = 'auto';
      textareaRef.current.style.height = `${Math.min(textareaRef.current.scrollHeight, 180)}px`;
    }
  };

  useEffect(() => {
    adjustTextareaHeight();
  }, [inputText]);

  const handleSubmit = async (e?: React.FormEvent) => {
    e?.preventDefault();
    const trimmed = inputText.trim();
    if (!trimmed && attachedPaths.length === 0) return;
    if (isGenerating) return;

    const paths = attachedPaths.length > 0 ? [...attachedPaths] : undefined;
    setInputText('');
    setAttachedPaths([]);

    if (textareaRef.current) {
      textareaRef.current.style.height = 'auto';
    }

    await onSendMessage(trimmed, paths);
  };

  const handleKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      handleSubmit();
    }
  };

  // Pure signal microphone control: Delegates 100% of audio I/O to backend Voice Engine
  const handleToggleVoice = async () => {
    if (!isRecording) {
      setIsRecording(true);
      try {
        const res = await backend.start_voice();
        if (res?.session_id) {
          setVoiceSessionId(res.session_id);
        }
        addToast({
          type: 'info',
          title: 'Voice Session Active',
          message: 'Backend Voice Engine is listening. Speak into your microphone.',
        });
      } catch (_err) {
        setIsRecording(false);
        addToast({
          type: 'warning',
          title: 'Voice Engine Offline',
          message: 'Could not connect to backend voice service.',
        });
      }
    } else {
      setIsRecording(false);
      try {
        await backend.stop_voice(voiceSessionId || undefined);
        setVoiceSessionId(null);
      } catch {}
    }
  };

  const handleAddAttachment = (path: string) => {
    if (!attachedPaths.includes(path)) {
      setAttachedPaths((prev) => [...prev, path]);
    }
  };

  const handleRemoveAttachment = (path: string) => {
    setAttachedPaths((prev) => prev.filter((p) => p !== path));
  };

  return (
    <>
      <Card variant="raised" className="p-3 border-border-medium rounded-xl shadow-lg flex flex-col gap-2">
        {/* Attached Files Chips */}
        {attachedPaths.length > 0 && (
          <div className="flex flex-wrap gap-2 pb-1.5 border-b border-border-subtle">
            {attachedPaths.map((p) => (
              <span
                key={p}
                className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md text-xs font-mono bg-surface-sunken border border-border-subtle text-text-primary"
              >
                <FileText className="w-3.5 h-3.5 text-accent-primary" />
                <span className="truncate max-w-xs">{p.split('\\').pop() || p}</span>
                <button
                  type="button"
                  onClick={() => handleRemoveAttachment(p)}
                  className="text-text-muted hover:text-text-primary p-0.5 rounded cursor-pointer"
                  title="Remove attachment"
                >
                  <X className="w-3 h-3" />
                </button>
              </span>
            ))}
          </div>
        )}

        {/* Text Input */}
        <textarea
          ref={textareaRef}
          value={inputText}
          onChange={(e) => setInputText(e.target.value)}
          onKeyDown={handleKeyDown}
          placeholder="Instruct A.U.R.A. in English or Roman Urdu (e.g., 'Downloads folder check kro aur Ali ko bolo kal 10 baje meeting hai')..."
          rows={2}
          className="w-full bg-transparent resize-none border-none outline-none text-sm text-text-primary placeholder:text-text-muted px-1 min-h-[44px]"
          aria-label="Message A.U.R.A."
        />

        {/* Controls Footer */}
        <div className="flex items-center justify-between border-t border-border-subtle pt-2 px-1">
          <div className="flex items-center gap-2">
            {/* Attachment Button */}
            <button
              type="button"
              onClick={() => setIsAttachmentModalOpen(true)}
              className="p-1.5 rounded-lg text-text-muted hover:text-text-primary hover:bg-surface-sunken cursor-pointer transition-colors"
              title="Attach local file path"
              aria-label="Attach file"
            >
              <Paperclip className="w-4 h-4" />
            </button>

            {/* Push-to-Talk Voice Button */}
            <button
              type="button"
              onClick={handleToggleVoice}
              className={`p-1.5 rounded-lg cursor-pointer transition-colors flex items-center gap-1.5 ${
                isRecording
                  ? 'bg-status-success-bg text-status-success border border-status-success-border animate-pulse'
                  : 'text-text-muted hover:text-text-primary hover:bg-surface-sunken'
              }`}
              title={isRecording ? 'Click to stop listening' : 'Push to talk'}
              aria-label={isRecording ? 'Stop voice recording' : 'Start voice recording'}
            >
              {isRecording ? <Radio className="w-4 h-4 animate-pulse" /> : <Mic className="w-4 h-4" />}
            </button>

            <span className="text-[11px] text-text-muted pl-1">
              Mode: <strong className="text-text-secondary">Auto (Roman Urdu / English)</strong>
            </span>
          </div>

          <div className="flex items-center gap-2.5">
            <span className="text-[10px] text-text-muted hidden sm:inline">
              Enter to send • Shift+Enter for newline
            </span>

            {/* Stop Button if generating */}
            {isGenerating && (
              <Button
                size="sm"
                variant="destructive"
                onClick={onStop}
                leftIcon={<XSquare className="w-3.5 h-3.5" />}
              >
                Stop
              </Button>
            )}

            {/* Send Button */}
            <Button
              size="sm"
              variant="primary"
              disabled={(!inputText.trim() && attachedPaths.length === 0) || isGenerating}
              isLoading={isGenerating}
              onClick={() => handleSubmit()}
              rightIcon={<Send className="w-3.5 h-3.5" />}
            >
              Send
            </Button>
          </div>
        </div>
      </Card>

      {/* Attachment Modal */}
      <AttachmentModal
        isOpen={isAttachmentModalOpen}
        onClose={() => setIsAttachmentModalOpen(false)}
        onAttachPath={handleAddAttachment}
      />
    </>
  );
};

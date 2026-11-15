import React, { useRef, useEffect } from 'react';
import { useChatStore } from '@/features/chat/chatStore';
import { useBackend } from '@/adapters/backendContext';
import { MessageItem } from '@/features/chat/MessageItem';
import { Composer } from '@/features/chat/Composer';
import { EmptyChatState } from '@/features/chat/EmptyChatState';
import { Trash2, MessageSquare } from 'lucide-react';

export const ChatPage: React.FC = () => {
  const backend = useBackend();
  const {
    messages,
    isGenerating,
    sendUserMessage,
    resolveApproval,
    retryTask,
    stopActiveTask,
    clearHistory,
  } = useChatStore();

  const messagesEndRef = useRef<HTMLDivElement>(null);

  // Auto-scroll to bottom on new message
  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages]);

  return (
    <div className="flex flex-col h-[calc(100vh-8.5rem)] max-w-4xl mx-auto">
      {/* Quiet Chat Sub-header */}
      <div className="flex items-center justify-between pb-2 mb-2 border-b border-white/[0.05] shrink-0 text-xs">
        <div className="flex items-center gap-2">
          <MessageSquare className="w-4 h-4 text-[#3E9B9E]" />
          <span className="font-semibold text-slate-200">Conversation Stream</span>
          <span className="text-slate-500 font-mono text-[11px]">
            ({messages.length} messages)
          </span>
        </div>

        <div className="flex items-center gap-2">
          {messages.length > 0 && (
            <button
              onClick={clearHistory}
              className="p-1 rounded text-slate-500 hover:text-slate-200 hover:bg-white/[0.05] cursor-pointer transition-colors"
              title="Clear conversation messages"
              aria-label="Clear chat history"
            >
              <Trash2 className="w-3.5 h-3.5" />
            </button>
          )}
        </div>
      </div>

      {/* Message Timeline or Empty State */}
      <div className="flex-1 overflow-y-auto space-y-4 pr-1 pb-4">
        {messages.length === 0 ? (
          <EmptyChatState
            onSelectPrompt={(prompt) => sendUserMessage(prompt, backend)}
          />
        ) : (
          <>
            {/* System boundary reminder */}
            <div className="flex justify-center my-1">
              <span className="text-[11px] font-mono text-text-muted bg-surface-sunken px-3 py-1 rounded-full border border-border-subtle text-center">
                Local AI inference via Qwen3.5-4B • High-risk actions require explicit user authorization
              </span>
            </div>

            {messages.map((msg) => (
              <MessageItem
                key={msg.id}
                message={msg}
                onApprove={(id) => resolveApproval(id, 'APPROVE', backend)}
                onDeny={(id) => resolveApproval(id, 'DENY', backend)}
                onRetry={(id) => retryTask(id, backend)}
              />
            ))}
          </>
        )}

        <div ref={messagesEndRef} />
      </div>

      {/* Multimodal Composer */}
      <div className="pt-2 shrink-0">
        <Composer
          onSendMessage={(text, paths) => sendUserMessage(text, backend, paths)}
          onStop={() => stopActiveTask(backend)}
          isGenerating={isGenerating}
        />
      </div>
    </div>
  );
};

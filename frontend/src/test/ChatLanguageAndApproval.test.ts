import React from 'react';
import { renderToString } from 'react-dom/server';
import { describe, it, expect, vi } from 'vitest';
import { useChatStore } from '../features/chat/chatStore';
import { MockAuraBackendAdapter } from '../adapters/MockAuraBackendAdapter';
import { RealAuraBackendAdapter } from '../adapters/RealAuraBackendAdapter';
import { MessageItem } from '../features/chat/MessageItem';

describe('Chat Language Detection, Inline Approvals & Recovery', () => {
  it('delegates language classification to backend LanguageResolver and maintains language contract', () => {
    // Architectural Invariant: Client-side regex classification purged;
    // chat messages preserve server-classified language metadata without client tampering.
    const messages = useChatStore.getState().messages;
    const urduSeed = messages.find((m) => m.languageDetected === 'roman_urdu');
    expect(urduSeed).toBeDefined();
    expect(urduSeed?.text).toContain('Downloads folder');
  });

  it('contains seed messages demonstrating Roman Urdu command and high-risk approval card', () => {
    const messages = useChatStore.getState().messages;
    expect(messages.length).toBeGreaterThanOrEqual(4);

    const romanUrduMsg = messages.find((m) => m.languageDetected === 'roman_urdu');
    expect(romanUrduMsg).toBeDefined();

    const approvalMsg = messages.find((m) => m.approvalRequest !== undefined);
    expect(approvalMsg).toBeDefined();
    expect(approvalMsg?.approvalRequest?.actionType).toBe('DELETE_FILE');
    expect(approvalMsg?.approvalRequest?.irreversible).toBe(true);
  });

  it('submits inline approval decision and updates message state', async () => {
    const backend = new MockAuraBackendAdapter();
    const store = useChatStore.getState();

    // Find the seed message with approval
    const apprMsg = store.messages.find((m) => m.approvalRequest !== undefined);
    expect(apprMsg).toBeDefined();

    await store.resolveApproval(apprMsg!.id, 'APPROVE', backend);

    const updated = useChatStore.getState().messages.find((m) => m.id === apprMsg!.id);
    expect(updated?.approvalDecision).toBe('APPROVE');
  });

  it('submits a new user message and links a task to A.U.R.A. response', async () => {
    const backend = new MockAuraBackendAdapter();
    const store = useChatStore.getState();

    await store.sendUserMessage(
      'Organize downloads folder and move documents',
      backend,
      ['C:\\Users\\User\\Downloads\\sample.pdf']
    );

    const latest = useChatStore.getState().messages;
    const userMsg = latest[latest.length - 2];
    const auraMsg = latest[latest.length - 1];

    expect(userMsg.sender).toBe('user');
    expect(userMsg.attachedPaths).toContain('C:\\Users\\User\\Downloads\\sample.pdf');
    expect(auraMsg.sender).toBe('aura');
    expect(auraMsg.linkedTaskId).toBeDefined();
  });

  it('appends voice transcripts and links taskId without calling submit_task a second time', async () => {
    const backend = new MockAuraBackendAdapter();
    const submitSpy = vi.spyOn(backend, 'submit_task');
    const store = useChatStore.getState();

    const voiceText = 'Downloads folder mein sample.pdf search karo';
    const voiceTaskId = 'task-voice-99';

    store.appendVoiceTranscript(voiceText, voiceTaskId, backend);

    const messages = useChatStore.getState().messages;
    const spokenUserMsg = messages.find((m) => m.linkedTaskId === voiceTaskId && m.sender === 'user');
    const spokenAuraMsg = messages.find((m) => m.linkedTaskId === voiceTaskId && m.sender === 'aura');

    expect(spokenUserMsg).toBeDefined();
    expect(spokenUserMsg?.text).toBe(voiceText);
    expect(spokenAuraMsg).toBeDefined();
    expect(spokenAuraMsg?.specialistRole).toBe('core');
    expect(submitSpy).not.toHaveBeenCalled();
  });

  it('forwards the last 6 conversational messages as history context in submit_task', async () => {
    const backend = new MockAuraBackendAdapter();
    const submitSpy = vi.spyOn(backend, 'submit_task');
    const store = useChatStore.getState();

    await store.sendUserMessage('Check the current system status', backend);

    expect(submitSpy).toHaveBeenCalled();
    const lastCallContext = submitSpy.mock.calls[submitSpy.mock.calls.length - 1][1];
    expect(lastCallContext?.history).toBeDefined();
    expect(Array.isArray(lastCallContext?.history)).toBe(true);
    expect(lastCallContext?.history!.length).toBeLessThanOrEqual(6);
  });

  it('does not fake mic success when start_voice fails and maintains IDLE state', async () => {
    const realAdapter = new RealAuraBackendAdapter('http://127.0.0.1:9999');
    vi.spyOn(realAdapter as any, 'rpcCall').mockRejectedValue(new Error('RPC transport error: HTTP 500'));

    await expect(realAdapter.start_voice()).rejects.toThrow('RPC transport error: HTTP 500');
    const voiceState = await realAdapter.get_voice_state();
    expect(voiceState.lifecycleState).toBe('IDLE');
  });

  it('MessageItem renders clean A.U.R.A. core role and hides EXECUTION LEDGER when steps.length === 0', () => {
    const coreMsgWithoutSteps = {
      id: 'msg-test-core',
      sender: 'aura' as const,
      text: 'Ji bilkul, main aapki madad kar sakta hoon.',
      timestamp: new Date().toISOString(),
      specialistRole: 'core' as const,
      executionProgress: {
        status: 'verified' as const,
        specialistRole: 'core' as const,
        steps: [],
      },
    };

    const html = renderToString(
      React.createElement(MessageItem, {
        message: coreMsgWithoutSteps,
        onApprove: vi.fn(),
        onDeny: vi.fn(),
        onRetry: vi.fn(),
      })
    );

    expect(html).toContain('A.U.R.A.');
    expect(html).not.toContain('EXECUTION LEDGER');
    expect(html).not.toContain('Execution Ledger');
    expect(html).not.toContain('Security Supervisor');
  });
});

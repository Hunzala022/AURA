import { describe, it, expect } from 'vitest';
import { detectLanguage, useChatStore } from '../features/chat/chatStore';
import { MockAuraBackendAdapter } from '../adapters/MockAuraBackendAdapter';

describe('Chat Language Detection, Inline Approvals & Recovery', () => {
  it('accurately identifies Roman Urdu text without Urdu script', () => {
    const urduSamples = [
      'Downloads folder check kro aur file open krdo',
      'Ali ko bolo ke kal 10 baje meeting hai',
      'Purani database backup archive delete krdo',
      'Han bilkul, may kaam shuru kr raha hun',
      'Downloads mein konsi file pari hai?',
    ];

    urduSamples.forEach((sample) => {
      expect(detectLanguage(sample)).toBe('roman_urdu');
    });

    const englishSamples = [
      'Please scan the Downloads directory for financial reports',
      'Delete the outdated database archive from disk',
      'Summarize quarterly research findings',
      'How much RAM is currently allocated to Qwen model?',
    ];

    englishSamples.forEach((sample) => {
      expect(detectLanguage(sample)).toBe('en');
    });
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
});

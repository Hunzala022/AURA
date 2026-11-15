import { describe, it, expect, beforeEach } from 'vitest';
import { MockAuraBackendAdapter } from '@/adapters/MockAuraBackendAdapter';
import { INITIAL_SETTINGS } from '@/mocks/mockData';

describe('Settings & Preferences Hierarchy (Phase UI-7)', () => {
  let adapter: MockAuraBackendAdapter;

  beforeEach(() => {
    adapter = new MockAuraBackendAdapter();
  });

  describe('Core Settings Retrieval & Mutations', () => {
    it('retrieves initial settings containing all 8 specification sections', async () => {
      const settings = await adapter.get_settings();

      expect(settings.general).toBeDefined();
      expect(settings.appearance).toBeDefined();
      expect(settings.voice).toBeDefined();
      expect(settings.privacy).toBeDefined();
      expect(settings.permissions).toBeDefined();
      expect(settings.specialists).toBeDefined();
      expect(settings.memory).toBeDefined();
      expect(settings.network).toBeDefined();
      expect(settings.advanced).toBeDefined();
    });

    it('updates general settings (workspace directory and startup options)', async () => {
      const updated = await adapter.update_settings({
        general: {
          ...INITIAL_SETTINGS.general,
          defaultWorkspaceFolder: 'D:\\CustomWorkspace',
          launchAtStartup: true,
        },
      });

      expect(updated.general.defaultWorkspaceFolder).toBe('D:\\CustomWorkspace');
      expect(updated.general.launchAtStartup).toBe(true);
    });

    it('updates voice settings across language modes and persona', async () => {
      const updated = await adapter.update_settings({
        voice: {
          ...INITIAL_SETTINGS.voice,
          languageMode: 'roman_urdu',
          persona: 'male',
          speechOutputEnabled: false,
        },
      });

      expect(updated.voice.languageMode).toBe('roman_urdu');
      expect(updated.voice.persona).toBe('male');
      expect(updated.voice.speechOutputEnabled).toBe(false);
    });
  });

  describe('Security & Policy Guardrails (Non-Negotiable)', () => {
    it('enforces mandatory human review for high-risk actions', async () => {
      const settings = await adapter.get_settings();
      expect(settings.privacy.requireApprovalForHighRisk).toBe(true);
      expect(settings.privacy.preventAllTelemetry).toBe(true);
      expect(settings.permissions.blockProtectedSystemFolders).toBe(true);
    });

    it('allows updating authorized local folder whitelist', async () => {
      const newAllowedFolders = ['D:\\Projects', 'C:\\Users\\User\\Workspace'];
      const updated = await adapter.update_settings({
        permissions: {
          ...INITIAL_SETTINGS.permissions,
          allowedFolders: newAllowedFolders,
        },
      });

      expect(updated.permissions.allowedFolders).toEqual(newAllowedFolders);
    });
  });

  describe('Specialist Agents Configuration', () => {
    it('configures all 5 specialist agents with supervisor immutability', async () => {
      const settings = await adapter.get_settings();
      const specialists = settings.specialists;

      expect(specialists).toBeDefined();
      expect(specialists?.supervisorEnabled).toBe(true);
      expect(specialists?.fileOsEnabled).toBe(true);
      expect(specialists?.browserEnabled).toBe(true);
      expect(specialists?.researchEnabled).toBe(true);
      expect(specialists?.communicationEnabled).toBe(true);

      // Disable a modular specialist
      const updated = await adapter.update_settings({
        specialists: {
          ...specialists!,
          browserEnabled: false,
        },
      });

      expect(updated.specialists?.browserEnabled).toBe(false);
      expect(updated.specialists?.supervisorEnabled).toBe(true);
    });
  });

  describe('Network & Airgap Sandboxing', () => {
    it('verifies local inference airgap enforcement and whitelisted tools', async () => {
      const settings = await adapter.get_settings();
      expect(settings.network?.airgapEnforced).toBe(true);
      expect(settings.network?.outboundWhitelistedToolsOnly).toBe(true);
      expect(settings.network?.ollamaHost).toContain('127.0.0.1');
    });
  });

  describe('Factory Reset Capability', () => {
    it('restores all preferences back to factory defaults', async () => {
      // Mutate settings first
      await adapter.update_settings({
        appearance: {
          ...INITIAL_SETTINGS.appearance,
          theme: 'light',
          density: 'compact',
        },
      });

      let current = await adapter.get_settings();
      expect(current.appearance.theme).toBe('light');

      // Reset
      const resetResult = await adapter.update_settings(INITIAL_SETTINGS);
      expect(resetResult.appearance.theme).toBe('dark');
      expect(resetResult.appearance.density).toBe('comfortable');
    });
  });
});

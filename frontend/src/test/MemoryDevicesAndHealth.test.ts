import { describe, it, expect, beforeEach } from 'vitest';
import { MockAuraBackendAdapter } from '@/adapters/MockAuraBackendAdapter';

describe('Memory, Devices & Health Architecture (Phase UI-6)', () => {
  let adapter: MockAuraBackendAdapter;

  beforeEach(() => {
    adapter = new MockAuraBackendAdapter();
  });

  describe('Memory Subsystem & Retention Semantics', () => {
    it('retrieves initial memories and partitions by category', async () => {
      const allMemories = await adapter.query_memory({});
      expect(allMemories.length).toBeGreaterThanOrEqual(4);

      const aboutYou = await adapter.query_memory({ category: 'about_you' });
      expect(aboutYou.every((m) => m.category === 'about_you')).toBe(true);
      expect(aboutYou.length).toBeGreaterThan(0);

      const workPrefs = await adapter.query_memory({ category: 'work_preferences' });
      expect(workPrefs.every((m) => m.category === 'work_preferences')).toBe(true);
    });

    it('searches memories by title and content keyword', async () => {
      const searchResults = await adapter.query_memory({ searchTerm: 'Roman Urdu' });
      expect(searchResults.length).toBeGreaterThan(0);
      expect(searchResults[0].title).toContain('Roman Urdu');
    });

    it('distinguishes deterministic facts from backend-pending semantic recall', async () => {
      const allMemories = await adapter.query_memory({});
      const pendingSemantic = allMemories.filter((m) => m.retentionType === 'semantic_recall');
      const deterministicFacts = allMemories.filter((m) => m.retentionType === 'deterministic_fact');

      expect(deterministicFacts.length).toBeGreaterThan(0);
      expect(pendingSemantic.length).toBeGreaterThan(0);
      expect(pendingSemantic[0].retentionType).toBe('semantic_recall');
      expect(pendingSemantic[0].title).toBe('Semantic Context Graph');
    });

    it('adds a new memory item and synchronizes memory summary', async () => {
      const initialSummary = await adapter.get_memory_summary();
      const initialCount = initialSummary.totalItems;

      const added = await adapter.add_memory_item({
        category: 'work_preferences',
        title: 'Terminal Font Size',
        content: 'Fira Code at 13px font size with ligatures enabled',
        isEditable: true,
        confidence: 1.0,
        retentionType: 'deterministic_fact',
      });

      expect(added.id).toBeDefined();
      expect(added.title).toBe('Terminal Font Size');

      const updatedSummary = await adapter.get_memory_summary();
      expect(updatedSummary.totalItems).toBe(initialCount + 1);
      expect(updatedSummary.categoryCounts.work_preferences).toBe(
        initialSummary.categoryCounts.work_preferences + 1
      );
    });

    it('updates an existing memory item', async () => {
      const memories = await adapter.query_memory({ category: 'about_you' });
      const target = memories[0];

      const updated = await adapter.update_memory_item(target.id, {
        title: 'Updated Identity',
        content: 'Senior Systems Architect on Windows 11',
      });

      expect(updated.title).toBe('Updated Identity');
      expect(updated.content).toBe('Senior Systems Architect on Windows 11');

      const refreshed = await adapter.query_memory({ category: 'about_you' });
      const found = refreshed.find((m) => m.id === target.id);
      expect(found?.title).toBe('Updated Identity');
    });

    it('deletes an individual memory record safely', async () => {
      const initialMemories = await adapter.query_memory({});
      const target = initialMemories[0];

      const res = await adapter.delete_memory_item(target.id);
      expect(res.success).toBe(true);

      const refreshed = await adapter.query_memory({});
      expect(refreshed.find((m) => m.id === target.id)).toBeUndefined();
      expect(refreshed.length).toBe(initialMemories.length - 1);
    });

    it('wipes a specific category without affecting others', async () => {
      const initialSummary = await adapter.get_memory_summary();
      const aboutYouCount = initialSummary.categoryCounts.about_you;
      expect(aboutYouCount).toBeGreaterThan(0);

      const res = await adapter.clear_memory('about_you');
      expect(res.success).toBe(true);

      const updatedSummary = await adapter.get_memory_summary();
      expect(updatedSummary.categoryCounts.about_you).toBe(0);
      expect(updatedSummary.categoryCounts.work_preferences).toBeGreaterThan(0);
    });
  });

  describe('Devices & Hardware Architecture', () => {
    it('initializes in 100% complete software-only mode with companion disconnected', async () => {
      const devices = await adapter.get_devices();
      expect(devices.isSoftwareOnlyMode).toBe(true);
      expect(devices.companionStatus).toBe('NOT_CONNECTED');
      expect(devices.hostPc.isConnected).toBe(true);
      expect(devices.microphone.isConnected).toBe(true);
      expect(devices.audioOutput.isConnected).toBe(true);
      expect(devices.companionDetails).toBeUndefined();
    });

    it('toggles companion hardware simulation on and off dynamically', async () => {
      // Connect companion
      const connectedDevices = await adapter.set_companion_simulation(true);
      expect(connectedDevices.companionStatus).toBe('CONNECTED');
      expect(connectedDevices.isSoftwareOnlyMode).toBe(false);
      expect(connectedDevices.companionDetails).toBeDefined();
      expect(connectedDevices.companionDetails?.fingerprintSensor).toBe('READY');
      expect(connectedDevices.companionDetails?.deskMicrophone).toBe('READY');
      expect(connectedDevices.companionDetails?.batteryPercent).toBeGreaterThan(0);

      // Verify health subsystem reflects companion readiness
      const healthWhileConnected = await adapter.health();
      expect(healthWhileConnected.subsystems.companion).toBe('READY');

      // Disconnect companion
      const disconnectedDevices = await adapter.set_companion_simulation(false);
      expect(disconnectedDevices.companionStatus).toBe('NOT_CONNECTED');
      expect(disconnectedDevices.isSoftwareOnlyMode).toBe(true);
      expect(disconnectedDevices.companionDetails).toBeUndefined();

      const healthWhileDisconnected = await adapter.health();
      expect(healthWhileDisconnected.subsystems.companion).toBe('NOT_CONNECTED');
    });
  });

  describe('System Health & Resource Telemetry', () => {
    it('returns valid hardware utilization and latency benchmarks', async () => {
      const health = await adapter.health();
      expect(health.overallStatus).toBeDefined();
      expect(health.resources.cpuUsagePercent).toBeGreaterThanOrEqual(0);
      expect(health.resources.ramUsedGb).toBeGreaterThan(0);
      expect(health.resources.ramTotalGb).toBeGreaterThan(health.resources.ramUsedGb);
      expect(health.resources.vramUsedGb).toBeGreaterThan(0);

      expect(health.diagnostics.tokensPerSecond).toBeGreaterThan(0);
      expect(health.diagnostics.timeToFirstTokenMs).toBeGreaterThan(0);
      expect(health.diagnostics.speechToTextLatencyMs).toBeGreaterThan(0);
      expect(health.diagnostics.textToSpeechLatencyMs).toBeGreaterThan(0);
      expect(health.diagnostics.modelName).toContain('Qwen3.5');
    });
  });
});

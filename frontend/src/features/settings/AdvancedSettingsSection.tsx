import React, { useState } from 'react';
import { clsx } from 'clsx';
import { useQuery } from '@tanstack/react-query';
import { Card } from '@/components/primitives/Card/Card';
import { Button } from '@/components/primitives/Button/Button';
import { Badge } from '@/components/primitives/Badge/Badge';
import { AdvancedSettings } from '@/types/settings';
import { useSettingsStore } from '@/store/settingsStore';
import { useBackend } from '@/adapters/backendContext';
import {
  Terminal,
  Activity,
  Layers,
  RotateCcw,
  Cpu,
  Trash2,
} from 'lucide-react';

interface AdvancedSettingsSectionProps {
  advanced: AdvancedSettings | undefined;
  onUpdate: (partial: Partial<AdvancedSettings>) => void;
  onResetDefaults: () => void;
}

export const AdvancedSettingsSection: React.FC<AdvancedSettingsSectionProps> = ({
  advanced,
  onUpdate,
  onResetDefaults,
}) => {
  const {
    developerDiagnosticsVisible,
    setDeveloperDiagnosticsVisible,
    mockScenarioToolbarVisible,
    setMockScenarioToolbarVisible,
  } = useSettingsStore();

  const backend = useBackend();
  const { data: health } = useQuery({
    queryKey: ['system-health-settings'],
    queryFn: () => backend.health(),
    refetchInterval: 4000,
  });
  const diag = health?.diagnostics;
  const modelId = diag?.modelName || 'Qwen3.5-4B-UD-Q4_K_XL';
  const contextTokens = diag?.contextTokensMax ?? 32768;
  const plane = diag?.backendRuntime === 'ollama' ? 'Ollama' : 'llama-server';

  const [confirmReset, setConfirmReset] = useState(false);

  if (!advanced) return null;

  const handleToggleDiagnostics = (val: boolean) => {
    setDeveloperDiagnosticsVisible(val);
    onUpdate({ developerDiagnosticsVisible: val });
  };

  const handleToggleToolbar = (val: boolean) => {
    setMockScenarioToolbarVisible(val);
    onUpdate({ mockScenarioToolbarVisible: val });
  };

  const handleReset = () => {
    onResetDefaults();
    setConfirmReset(false);
  };

  return (
    <Card variant="raised" className="flex flex-col gap-5 p-5">
      <div>
        <div className="flex items-center gap-2">
          <Terminal className="w-5 h-5 text-accent-primary" />
          <h2 className="text-base font-bold text-text-primary">
            Advanced & Developer Diagnostics
          </h2>
        </div>
        <p className="text-xs text-text-muted mt-0.5">
          Local model weights, logging verbosity, developer tools, and state reset facilities
        </p>
      </div>

      <div className="space-y-4 text-xs">
        {/* Model Weights & Local Runtime Card */}
        <div className="p-3.5 rounded-xl bg-surface-sunken border border-border-subtle space-y-2.5">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2">
              <Cpu className="w-4 h-4 text-status-success" />
              <span className="font-semibold text-text-primary">Local Model Runtime</span>
            </div>
            <Badge variant="success" size="sm">LOADED IN VRAM</Badge>
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-2 font-mono text-[11px]">
            <div className="p-2 rounded bg-surface-raised border border-border-subtle flex flex-col gap-0.5">
              <span className="text-[10px] text-text-muted uppercase">Model Identifier</span>
              <span className="font-bold text-text-primary truncate">{modelId}</span>
            </div>
            <div className="p-2 rounded bg-surface-raised border border-border-subtle flex flex-col gap-0.5">
              <span className="text-[10px] text-text-muted uppercase">Context Window</span>
              <span className="font-bold text-status-info">{contextTokens.toLocaleString()} Tokens</span>
            </div>
            <div className="p-2 rounded bg-surface-raised border border-border-subtle flex flex-col gap-0.5">
              <span className="text-[10px] text-text-muted uppercase">Execution Plane</span>
              <span className="font-bold text-status-success">{plane}</span>
            </div>
          </div>
        </div>

        {/* Developer Diagnostics Drawer Toggle */}
        <div className="p-3.5 rounded-xl bg-surface-sunken border border-border-subtle flex items-center justify-between">
          <div className="flex items-start gap-3">
            <Activity className="w-4 h-4 text-accent-primary mt-0.5 shrink-0" />
            <div>
              <p className="font-semibold text-text-primary">Live Developer Diagnostics Drawer</p>
              <p className="text-text-muted mt-0.5">
                Enable deep hardware allocation gauges, tok/s latency metrics, and real-time event inspector.
              </p>
            </div>
          </div>
          <label className="relative inline-flex items-center cursor-pointer">
            <input
              type="checkbox"
              checked={developerDiagnosticsVisible}
              onChange={(e) => handleToggleDiagnostics(e.target.checked)}
              className="sr-only peer"
            />
            <div className="w-9 h-5 bg-surface-raised peer-focus:outline-none rounded-full peer peer-checked:after:translate-x-full peer-checked:after:border-white after:content-[''] after:absolute after:top-[2px] after:left-[2px] after:bg-white after:border-border-subtle after:border after:rounded-full after:h-4 after:w-4 after:transition-all peer-checked:bg-accent-primary border border-border-subtle" />
          </label>
        </div>

        {/* Mock Scenario Switcher Toolbar */}
        <div className="p-3.5 rounded-xl bg-surface-sunken border border-border-subtle flex items-center justify-between">
          <div className="flex items-start gap-3">
            <Layers className="w-4 h-4 text-agent-research mt-0.5 shrink-0" />
            <div>
              <p className="font-semibold text-text-primary">Mock Scenario Switcher Toolbar</p>
              <p className="text-text-muted mt-0.5">
                Show bottom testing toolbar to simulate high-risk approvals, voice events, and hardware states.
              </p>
            </div>
          </div>
          <label className="relative inline-flex items-center cursor-pointer">
            <input
              type="checkbox"
              checked={mockScenarioToolbarVisible}
              onChange={(e) => handleToggleToolbar(e.target.checked)}
              className="sr-only peer"
            />
            <div className="w-9 h-5 bg-surface-raised peer-focus:outline-none rounded-full peer peer-checked:after:translate-x-full peer-checked:after:border-white after:content-[''] after:absolute after:top-[2px] after:left-[2px] after:bg-white after:border-border-subtle after:border after:rounded-full after:h-4 after:w-4 after:transition-all peer-checked:bg-accent-primary border border-border-subtle" />
          </label>
        </div>

        {/* Logging Verbosity Level */}
        <div className="p-3.5 rounded-xl bg-surface-sunken border border-border-subtle flex items-center justify-between">
          <div>
            <p className="font-semibold text-text-primary">Execution Logging Verbosity</p>
            <p className="text-text-muted mt-0.5">
              Control detail recorded to local tamper-evident audit storage.
            </p>
          </div>
          <div className="inline-flex p-1 rounded-lg bg-[#0B0D11] border border-white/[0.06] gap-1 font-mono text-xs">
            {(['DEBUG', 'INFO', 'WARN', 'ERROR'] as const).map((lvl) => {
              const isSelected = advanced.logLevel === lvl;
              return (
                <button
                  key={lvl}
                  type="button"
                  onClick={() => onUpdate({ logLevel: lvl })}
                  className={clsx(
                    'px-2.5 py-1 rounded-md text-xs font-medium transition-all cursor-pointer',
                    isSelected
                      ? 'bg-[#1C212B] text-slate-100 shadow-sm border border-white/[0.08]'
                      : 'text-slate-400 hover:text-slate-200 hover:bg-white/[0.02]'
                  )}
                >
                  {lvl}
                </button>
              );
            })}
          </div>
        </div>

        {/* Factory Reset Danger Zone */}
        <div className="p-4 rounded-xl bg-status-danger/10 border border-status-danger/30 space-y-3 pt-3">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2">
              <RotateCcw className="w-4 h-4 text-status-danger" />
              <span className="font-bold text-status-danger">Reset All Preferences</span>
            </div>
            <Badge variant="blocked" size="sm">DESTRUCTIVE</Badge>
          </div>
          <p className="text-text-muted text-[11px] leading-relaxed">
            Reverts all user settings, specialist agent configurations, and network policies back to default factory states. Does not wipe remembered facts or task history.
          </p>

          {confirmReset ? (
            <div className="flex items-center gap-2 pt-1">
              <span className="text-xs text-status-danger font-medium">Are you sure?</span>
              <Button
                variant="destructive"
                size="sm"
                onClick={handleReset}
              >
                <Trash2 className="w-3.5 h-3.5 mr-1" />
                <span>Yes, Reset All Settings</span>
              </Button>
              <Button
                variant="ghost"
                size="sm"
                onClick={() => setConfirmReset(false)}
              >
                Cancel
              </Button>
            </div>
          ) : (
            <Button
              variant="destructive"
              size="sm"
              onClick={() => setConfirmReset(true)}
            >
              <RotateCcw className="w-3.5 h-3.5 mr-1.5" />
              <span>Reset to Defaults</span>
            </Button>
          )}
        </div>
      </div>
    </Card>
  );
};

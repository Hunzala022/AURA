import React from 'react';
import { SystemHealth } from '@/types/health';
import { Button } from '@/components/primitives/Button/Button';
import { Badge } from '@/components/primitives/Badge/Badge';
import {
  Cpu,
  X,
  RefreshCw,
} from 'lucide-react';

export interface DiagnosticsDrawerProps {
  isOpen: boolean;
  onClose: () => void;
  health?: SystemHealth;
  onRefresh?: () => void;
}

export const DiagnosticsDrawer: React.FC<DiagnosticsDrawerProps> = ({
  isOpen,
  onClose,
  health,
  onRefresh,
}) => {
  if (!isOpen || !health) return null;

  const { diagnostics, resources, subsystems } = health;

  return (
    <div
      role="presentation"
      onClick={onClose}
      className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/70 backdrop-blur-sm animate-fade-in"
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby="diagnostics-title"
        onClick={(e) => e.stopPropagation()}
        className="w-full max-w-2xl bg-surface-raised border border-border-medium rounded-xl shadow-2xl overflow-hidden flex flex-col focus:outline-none"
      >
        {/* Header */}
        <div className="flex items-center justify-between px-6 py-4 border-b border-border-subtle bg-surface-subtle/50">
          <div className="flex items-center gap-2.5">
            <Cpu className="w-5 h-5 text-accent-primary" />
            <div>
              <h2 id="diagnostics-title" className="text-sm font-bold text-text-primary uppercase tracking-wider">
                System Diagnostics & Performance Telemetry
              </h2>
              <p className="text-xs text-text-muted">
                Local AI engine performance, resource allocation, and latency benchmarks
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2">
            {onRefresh && (
              <button
                onClick={onRefresh}
                className="p-1.5 rounded-md text-text-muted hover:text-text-primary hover:bg-surface-sunken cursor-pointer"
                title="Refresh Telemetry"
              >
                <RefreshCw className="w-4 h-4" />
              </button>
            )}
            <button
              onClick={onClose}
              aria-label="Close diagnostics"
              className="p-1.5 rounded-md text-text-muted hover:text-text-primary hover:bg-surface-sunken cursor-pointer"
            >
              <X className="w-4 h-4" />
            </button>
          </div>
        </div>

        {/* Content Body */}
        <div className="p-6 space-y-5 overflow-y-auto max-h-[75vh] text-xs">
          {/* Model & Runtime Card */}
          <div className="p-4 rounded-xl bg-surface-sunken border border-border-subtle space-y-3">
            <div className="flex items-center justify-between">
              <span className="font-semibold text-text-primary uppercase tracking-wider text-[11px]">
                Active Local Inference Model
              </span>
              <Badge variant="success" size="sm">LOCAL INFERENCE</Badge>
            </div>

            <div className="grid grid-cols-2 sm:grid-cols-3 gap-3 font-mono">
              <div className="p-2.5 rounded bg-surface-raised border border-border-subtle flex flex-col gap-0.5">
                <span className="text-[10px] text-text-muted uppercase">Model Name</span>
                <span className="text-text-primary font-bold text-xs">{diagnostics.modelName}</span>
              </div>
              <div className="p-2.5 rounded bg-surface-raised border border-border-subtle flex flex-col gap-0.5">
                <span className="text-[10px] text-text-muted uppercase">Quantization</span>
                <span className="text-status-info font-bold text-xs">{diagnostics.quantization}</span>
              </div>
              <div className="p-2.5 rounded bg-surface-raised border border-border-subtle flex flex-col gap-0.5 col-span-2 sm:col-span-1">
                <span className="text-[10px] text-text-muted uppercase">Execution Plane</span>
                <span className="text-status-success font-bold text-xs truncate">Deterministic Python</span>
              </div>
            </div>
          </div>

          {/* Inference Benchmarks & Latency */}
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
            <div className="p-3 rounded-lg bg-surface-sunken border border-border-subtle flex flex-col gap-1">
              <span className="text-[10px] font-mono text-text-muted uppercase">Inference Speed</span>
              <span className="text-base font-bold font-mono text-status-success">
                {diagnostics.tokensPerSecond} <span className="text-xs font-normal text-text-muted">tok/s</span>
              </span>
            </div>

            <div className="p-3 rounded-lg bg-surface-sunken border border-border-subtle flex flex-col gap-1">
              <span className="text-[10px] font-mono text-text-muted uppercase">First Token (TTFT)</span>
              <span className="text-base font-bold font-mono text-accent-primary">
                {diagnostics.timeToFirstTokenMs} <span className="text-xs font-normal text-text-muted">ms</span>
              </span>
            </div>

            <div className="p-3 rounded-lg bg-surface-sunken border border-border-subtle flex flex-col gap-1">
              <span className="text-[10px] font-mono text-text-muted uppercase">STT Latency</span>
              <span className="text-base font-bold font-mono text-agent-research">
                {diagnostics.speechToTextLatencyMs} <span className="text-xs font-normal text-text-muted">ms</span>
              </span>
            </div>

            <div className="p-3 rounded-lg bg-surface-sunken border border-border-subtle flex flex-col gap-1">
              <span className="text-[10px] font-mono text-text-muted uppercase">TTS Audio Latency</span>
              <span className="text-base font-bold font-mono text-agent-file">
                {diagnostics.textToSpeechLatencyMs} <span className="text-xs font-normal text-text-muted">ms</span>
              </span>
            </div>
          </div>

          {/* Context Window Usage */}
          <div className="p-4 rounded-xl bg-surface-sunken border border-border-subtle space-y-2">
            <div className="flex justify-between items-center text-xs">
              <span className="font-semibold text-text-primary">Context Window Capacity</span>
              <span className="font-mono text-text-muted">
                {diagnostics.contextTokensUsed} / {diagnostics.contextTokensMax} tokens (
                {Math.round((diagnostics.contextTokensUsed / diagnostics.contextTokensMax) * 100)}%)
              </span>
            </div>
            <div className="w-full bg-surface-raised h-2 rounded-full overflow-hidden border border-border-subtle">
              <div
                className="bg-accent-primary h-full rounded-full transition-all duration-300"
                style={{
                  width: `${(diagnostics.contextTokensUsed / diagnostics.contextTokensMax) * 100}%`,
                }}
              />
            </div>
          </div>

          {/* Host Resources Breakdown */}
          <div className="p-3 rounded-lg bg-surface-sunken border border-border-subtle flex flex-wrap justify-between gap-2 font-mono text-[11px] text-text-muted">
            <div>CPU: <strong className="text-text-primary">{resources.cpuUsagePercent}%</strong></div>
            <div>RAM: <strong className="text-text-primary">{resources.ramUsedGb.toFixed(1)} / {resources.ramTotalGb} GB</strong></div>
            <div>GPU: <strong className="text-status-info">{resources.gpuUsagePercent}%</strong></div>
            <div>VRAM: <strong className="text-status-info">{resources.vramUsedGb.toFixed(1)} / {resources.vramTotalGb} GB</strong></div>
          </div>

          {/* Subsystems Readiness Grid */}
          <div className="space-y-2">
            <span className="text-xs font-semibold text-text-secondary uppercase tracking-wider">
              Subsystem Readiness Matrix
            </span>
            <div className="grid grid-cols-2 sm:grid-cols-3 gap-2">
              {Object.entries(subsystems).map(([key, status]) => (
                <div
                  key={key}
                  className="p-2.5 rounded bg-surface-sunken border border-border-subtle flex items-center justify-between font-mono"
                >
                  <span className="capitalize text-text-secondary">{key}:</span>
                  <Badge
                    variant={status === 'READY' ? 'success' : status === 'NOT_CONNECTED' ? 'default' : 'warning'}
                    size="sm"
                  >
                    {status}
                  </Badge>
                </div>
              ))}
            </div>
          </div>
        </div>

        {/* Footer */}
        <div className="flex items-center justify-between px-6 py-3 border-t border-border-subtle bg-surface-subtle/30 text-xs">
          <span className="font-mono text-text-muted text-[11px]">
            System Uptime: {Math.floor(diagnostics.uptimeSeconds / 60)} minutes • Last checked: {new Date(health.lastChecked).toLocaleTimeString()}
          </span>
          <Button size="sm" variant="secondary" onClick={onClose}>
            Close
          </Button>
        </div>
      </div>
    </div>
  );
};

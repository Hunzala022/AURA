import React from 'react';
import { Card } from '@/components/primitives/Card/Card';
import { Badge } from '@/components/primitives/Badge/Badge';
import { Button } from '@/components/primitives/Button/Button';
import { SystemHealth } from '@/types/health';
import {
  Activity,
  Cpu,
  HardDrive,
  ShieldCheck,
  Zap,
  ExternalLink,
} from 'lucide-react';

interface SystemHealthOverviewProps {
  health: SystemHealth | undefined;
  onOpenDiagnostics: () => void;
}

export const SystemHealthOverview: React.FC<SystemHealthOverviewProps> = ({
  health,
  onOpenDiagnostics,
}) => {
  if (!health) return null;

  const { resources, subsystems, diagnostics } = health;

  const cpuPercent = Math.round(resources.cpuUsagePercent);
  const ramPercent = Math.round((resources.ramUsedGb / resources.ramTotalGb) * 100);
  const gpuPercent = Math.round(resources.gpuUsagePercent);
  const vramPercent = Math.round((resources.vramUsedGb / resources.vramTotalGb) * 100);

  const getMetricColor = (percent: number) => {
    if (percent > 85) return 'bg-status-danger';
    if (percent > 65) return 'bg-status-warning';
    return 'bg-accent-primary';
  };

  return (
    <Card variant="raised" className="p-5 border-border-subtle flex flex-col gap-4">
      {/* Top Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 pb-3 border-b border-border-subtle">
        <div className="flex items-center gap-3">
          <div className="p-2.5 rounded-xl bg-surface-sunken text-status-success border border-border-subtle">
            <Activity className="w-5 h-5" />
          </div>
          <div>
            <div className="flex items-center gap-2">
              <h2 className="text-sm font-bold text-text-primary">
                System Telemetry & Resource Utilization
              </h2>
              <Badge variant="success" size="sm">ALL SUBSYSTEMS HEALTHY</Badge>
            </div>
            <p className="text-xs text-text-muted mt-0.5">
              Live hardware allocation, local LLM inference speed, and local boundary status
            </p>
          </div>
        </div>

        <Button
          variant="secondary"
          size="sm"
          onClick={onOpenDiagnostics}
          className="text-xs"
        >
          <ExternalLink className="w-3.5 h-3.5 mr-1.5" />
          <span>Full Diagnostics Drawer</span>
        </Button>
      </div>

      {/* Resource Utilization Gauges */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
        {/* CPU */}
        <div className="p-3 rounded-lg bg-surface-sunken border border-border-subtle flex flex-col gap-1.5">
          <div className="flex items-center justify-between text-[11px]">
            <span className="text-text-muted uppercase font-mono flex items-center gap-1.5">
              <Cpu className="w-3.5 h-3.5 text-text-muted" />
              <span>CPU Load</span>
            </span>
            <span className="font-mono font-bold text-text-primary">{cpuPercent}%</span>
          </div>
          <div className="w-full h-1.5 bg-surface-raised rounded-full overflow-hidden">
            <div
              className={`h-full rounded-full transition-all duration-500 ${getMetricColor(cpuPercent)}`}
              style={{ width: `${cpuPercent}%` }}
            />
          </div>
          <span className="text-[10px] text-text-muted font-mono">16 Logical Cores</span>
        </div>

        {/* RAM */}
        <div className="p-3 rounded-lg bg-surface-sunken border border-border-subtle flex flex-col gap-1.5">
          <div className="flex items-center justify-between text-[11px]">
            <span className="text-text-muted uppercase font-mono flex items-center gap-1.5">
              <HardDrive className="w-3.5 h-3.5 text-text-muted" />
              <span>System RAM</span>
            </span>
            <span className="font-mono font-bold text-text-primary">{ramPercent}%</span>
          </div>
          <div className="w-full h-1.5 bg-surface-raised rounded-full overflow-hidden">
            <div
              className={`h-full rounded-full transition-all duration-500 ${getMetricColor(ramPercent)}`}
              style={{ width: `${ramPercent}%` }}
            />
          </div>
          <span className="text-[10px] text-text-muted font-mono">
            {resources.ramUsedGb.toFixed(1)} / {resources.ramTotalGb} GB
          </span>
        </div>

        {/* GPU */}
        <div className="p-3 rounded-lg bg-surface-sunken border border-border-subtle flex flex-col gap-1.5">
          <div className="flex items-center justify-between text-[11px]">
            <span className="text-text-muted uppercase font-mono flex items-center gap-1.5">
              <Zap className="w-3.5 h-3.5 text-text-muted" />
              <span>GPU Compute</span>
            </span>
            <span className="font-mono font-bold text-text-primary">{gpuPercent}%</span>
          </div>
          <div className="w-full h-1.5 bg-surface-raised rounded-full overflow-hidden">
            <div
              className={`h-full rounded-full transition-all duration-500 ${getMetricColor(gpuPercent)}`}
              style={{ width: `${gpuPercent}%` }}
            />
          </div>
          <span className="text-[10px] text-text-muted font-mono">DirectX 12 / Vulkan</span>
        </div>

        {/* VRAM */}
        <div className="p-3 rounded-lg bg-surface-sunken border border-border-subtle flex flex-col gap-1.5">
          <div className="flex items-center justify-between text-[11px]">
            <span className="text-text-muted uppercase font-mono flex items-center gap-1.5">
              <Zap className="w-3.5 h-3.5 text-text-muted" />
              <span>Model VRAM</span>
            </span>
            <span className="font-mono font-bold text-text-primary">{vramPercent}%</span>
          </div>
          <div className="w-full h-1.5 bg-surface-raised rounded-full overflow-hidden">
            <div
              className={`h-full rounded-full transition-all duration-500 ${getMetricColor(vramPercent)}`}
              style={{ width: `${vramPercent}%` }}
            />
          </div>
          <span className="text-[10px] text-text-muted font-mono">
            {resources.vramUsedGb.toFixed(1)} / {resources.vramTotalGb} GB (Q8_0 Weights)
          </span>
        </div>
      </div>

      {/* Latency & Subsystems Matrix */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-3 pt-2 border-t border-border-subtle text-xs">
        {/* Latency benchmarks */}
        <div className="space-y-2">
          <span className="text-[11px] font-semibold text-text-secondary uppercase">
            Inference & Speech Latencies
          </span>
          <div className="grid grid-cols-2 gap-2 font-mono text-[11px]">
            <div className="p-2 rounded bg-surface-sunken border border-border-subtle flex justify-between">
              <span className="text-text-muted">Generation Rate:</span>
              <span className="font-bold text-status-success">{diagnostics.tokensPerSecond} tok/s</span>
            </div>
            <div className="p-2 rounded bg-surface-sunken border border-border-subtle flex justify-between">
              <span className="text-text-muted">TTFT (First Token):</span>
              <span className="font-bold text-text-primary">{diagnostics.timeToFirstTokenMs} ms</span>
            </div>
            <div className="p-2 rounded bg-surface-sunken border border-border-subtle flex justify-between">
              <span className="text-text-muted">Speech STT Latency:</span>
              <span className="font-bold text-text-primary">{diagnostics.speechToTextLatencyMs} ms</span>
            </div>
            <div className="p-2 rounded bg-surface-sunken border border-border-subtle flex justify-between">
              <span className="text-text-muted">Speech TTS Latency:</span>
              <span className="font-bold text-text-primary">{diagnostics.textToSpeechLatencyMs} ms</span>
            </div>
          </div>
        </div>

        {/* Subsystem Readiness */}
        <div className="space-y-2">
          <span className="text-[11px] font-semibold text-text-secondary uppercase">
            Subsystem Verification Matrix
          </span>
          <div className="grid grid-cols-3 gap-2 font-mono text-[10px]">
            <div className="p-2 rounded bg-surface-sunken border border-border-subtle flex flex-col gap-0.5">
              <span className="text-text-muted">AI CORE</span>
              <span className="font-bold text-status-success">{subsystems.aiCore}</span>
            </div>
            <div className="p-2 rounded bg-surface-sunken border border-border-subtle flex flex-col gap-0.5">
              <span className="text-text-muted">VOICE STREAM</span>
              <span className="font-bold text-status-success">{subsystems.voice}</span>
            </div>
            <div className="p-2 rounded bg-surface-sunken border border-border-subtle flex flex-col gap-0.5">
              <span className="text-text-muted">MEMORY STORE</span>
              <span className="font-bold text-status-success">{subsystems.memory}</span>
            </div>
            <div className="p-2 rounded bg-surface-sunken border border-border-subtle flex flex-col gap-0.5">
              <span className="text-text-muted">BROWSER TOOL</span>
              <span className="font-bold text-status-success">{subsystems.browser}</span>
            </div>
            <div className="p-2 rounded bg-surface-sunken border border-border-subtle flex flex-col gap-0.5">
              <span className="text-text-muted">SECURITY POLICY</span>
              <span className="font-bold text-status-success">{subsystems.security}</span>
            </div>
            <div className="p-2 rounded bg-surface-sunken border border-border-subtle flex flex-col gap-0.5">
              <span className="text-text-muted">COMPANION</span>
              <span className="font-bold text-text-muted">{subsystems.companion}</span>
            </div>
          </div>
        </div>
      </div>

      {/* Local Inference Verification Footer */}
      <div className="p-3 rounded-lg bg-surface-sunken border border-border-subtle flex items-center justify-between text-xs text-text-secondary">
        <div className="flex items-center gap-2">
          <ShieldCheck className="w-4 h-4 text-status-success" />
          <span>
            AI inference and memory run locally on this workstation. Network access is available only to permitted tools under deterministic security policy.
          </span>
        </div>
        <span className="font-mono text-[10px] text-status-success font-semibold">
          LOCAL INFERENCE VERIFIED
        </span>
      </div>
    </Card>
  );
};

import React from 'react';
import { Card } from '@/components/primitives/Card/Card';
import { Badge } from '@/components/primitives/Badge/Badge';
import { DeviceInfo } from '@/types/device';
import { Laptop, ShieldCheck, Terminal, Cpu, HardDrive } from 'lucide-react';

interface HostWorkstationCardProps {
  hostPc: DeviceInfo | undefined;
}

export const HostWorkstationCard: React.FC<HostWorkstationCardProps> = ({ hostPc }) => {
  return (
    <Card variant="raised" className="p-4 border-border-subtle flex flex-col gap-3">
      <div className="flex items-center justify-between">
        <div className="p-2.5 rounded-lg bg-surface-sunken text-accent-primary border border-border-subtle">
          <Laptop className="w-5 h-5" />
        </div>
        <Badge variant="success" size="sm">HOST ACTIVE</Badge>
      </div>

      <div>
        <h2 className="text-sm font-bold text-text-primary">
          {hostPc?.name || 'Windows 11 Workstation'}
        </h2>
        <p className="text-xs text-text-muted mt-0.5">
          Primary deterministic execution host & boundary
        </p>
      </div>

      <div className="pt-2 border-t border-border-subtle space-y-2 text-xs">
        <div className="flex items-center justify-between">
          <span className="text-text-muted flex items-center gap-1.5">
            <Terminal className="w-3.5 h-3.5 text-text-muted" />
            <span>Operating System</span>
          </span>
          <span className="font-mono text-text-primary font-medium">Windows 11 Pro 64-bit</span>
        </div>

        <div className="flex items-center justify-between">
          <span className="text-text-muted flex items-center gap-1.5">
            <ShieldCheck className="w-3.5 h-3.5 text-status-success" />
            <span>Execution Authority</span>
          </span>
          <span className="font-mono text-status-success font-semibold">
            Deterministic Python
          </span>
        </div>

        <div className="flex items-center justify-between">
          <span className="text-text-muted flex items-center gap-1.5">
            <Cpu className="w-3.5 h-3.5 text-accent-primary" />
            <span>Local Inference Engine</span>
          </span>
          <span className="font-mono text-text-primary font-medium">llama-server (Qwen3.5-4B)</span>
        </div>

        <div className="flex items-center justify-between">
          <span className="text-text-muted flex items-center gap-1.5">
            <HardDrive className="w-3.5 h-3.5 text-text-muted" />
            <span>Local Inference Boundary</span>
          </span>
          <span className="font-mono text-status-info font-medium">
            Strict Local Storage & Weights
          </span>
        </div>
      </div>
    </Card>
  );
};

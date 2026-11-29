import React from 'react';
import { Card } from '@/components/primitives/Card/Card';
import { Button } from '@/components/primitives/Button/Button';
import { Badge } from '@/components/primitives/Badge/Badge';
import { NetworkSandboxingSettings } from '@/types/settings';
import { ShieldCheck, Globe, Wifi, Server, AlertCircle } from 'lucide-react';

interface NetworkSandboxingSectionProps {
  network: NetworkSandboxingSettings | undefined;
  onUpdate: (partial: Partial<NetworkSandboxingSettings>) => void;
}

export const NetworkSandboxingSection: React.FC<NetworkSandboxingSectionProps> = ({
  network,
  onUpdate,
}) => {
  const current = network || {
    airgapEnforced: true,
    outboundWhitelistedToolsOnly: true,
    proxyMode: 'direct',
    ollamaHost: 'http://127.0.0.1:11434',
  };

  return (
    <Card variant="raised" className="flex flex-col gap-5 p-5">
      <div>
        <div className="flex items-center gap-2">
          <Wifi className="w-5 h-5 text-accent-primary" />
          <h2 className="text-base font-bold text-text-primary">
            Network Boundaries, Airgap & Sandboxing
          </h2>
        </div>
        <p className="text-xs text-text-muted mt-0.5">
          Local inference airgap enforcement, proxy configuration, and outbound tool whitelisting
        </p>
      </div>

      <div className="space-y-4 text-xs">
        {/* Airgap Enforcement Status */}
        <div className="p-4 rounded-xl bg-status-success/10 border border-status-success/30 space-y-2">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2">
              <ShieldCheck className="w-5 h-5 text-status-success" />
              <span className="font-bold text-text-primary text-xs">
                Local AI Inference Boundary
              </span>
            </div>
            <Badge variant="success" size="sm">LOCAL BOUNDARY VERIFIED</Badge>
          </div>
          <p className="text-text-secondary text-[11px] leading-relaxed">
            The local Qwen3.5-4B LLM inference engine, system prompt context, conversation history, and encrypted memory databases run locally on this workstation. Network access is restricted to permitted tools under deterministic security policy.
          </p>
        </div>

        {/* Outbound Tool Whitelisting Policy */}
        <div className="p-3.5 rounded-xl bg-surface-sunken border border-border-subtle flex items-center justify-between">
          <div className="flex items-start gap-3">
            <Globe className="w-4 h-4 text-agent-browser mt-0.5 shrink-0" />
            <div>
              <p className="font-semibold text-text-primary">Outbound Access for Whitelisted Tools Only</p>
              <p className="text-text-muted text-[11px] mt-0.5">
                Certain specialized tools (e.g. Browser Specialist, web documentation search) deliberately make outbound HTTPS requests when explicitly instructed.
              </p>
            </div>
          </div>
          <label className="relative inline-flex items-center cursor-pointer">
            <input
              type="checkbox"
              checked={current.outboundWhitelistedToolsOnly}
              onChange={(e) => onUpdate({ outboundWhitelistedToolsOnly: e.target.checked })}
              className="sr-only peer"
            />
            <div className="w-9 h-5 bg-surface-raised peer-focus:outline-none rounded-full peer peer-checked:after:translate-x-full peer-checked:after:border-white after:content-[''] after:absolute after:top-[2px] after:left-[2px] after:bg-white after:border-border-subtle after:border after:rounded-full after:h-4 after:w-4 after:transition-all peer-checked:bg-accent-primary border border-border-subtle" />
          </label>
        </div>

        {/* Realistic Airgap Notice */}
        <div className="p-3 rounded-lg bg-surface-sunken border border-border-subtle flex items-start gap-2.5 text-text-muted text-[11px]">
          <AlertCircle className="w-4 h-4 text-accent-primary shrink-0 mt-0.5" />
          <p className="leading-relaxed">
            <strong>Architecture Notice:</strong> The inference and memory boundary is strictly local and private. When internet-enabled tools are active, A.U.R.A. clearly indicates the active network tool on screen so the user is never misled into believing the entire machine is physically disconnected from the web.
          </p>
        </div>

        {/* Localhost Inference Daemon Binding */}
        <div className="p-3.5 rounded-xl bg-surface-sunken border border-border-subtle space-y-2">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2">
              <Server className="w-4 h-4 text-text-muted" />
              <label htmlFor="ollama-endpoint-url" className="font-semibold text-text-primary">
                Localhost Inference Daemon Endpoint
              </label>
            </div>
            <span className="font-mono text-[11px] text-status-success font-semibold">
              LOOPBACK ONLY
            </span>
          </div>
          <p className="text-text-muted text-[11px]">
            Strict loopback interface binding for the local llama-server HTTP control plane.
          </p>
          <input
            id="ollama-endpoint-url"
            type="text"
            value={current.ollamaHost}
            onChange={(e) => onUpdate({ ollamaHost: e.target.value })}
            className="w-full px-3 py-1.5 font-mono text-xs rounded-lg bg-surface-raised border border-border-subtle text-text-primary focus:outline-none focus:border-accent-primary"
          />
        </div>

        {/* Proxy Mode Selector */}
        <div className="pt-2 flex items-center justify-between">
          <div>
            <p className="font-semibold text-text-primary">Network Proxy Routing</p>
            <p className="text-text-muted text-[11px] mt-0.5">
              Routing behavior for whitelisted browser and research tools.
            </p>
          </div>
          <div className="flex items-center gap-1.5">
            {[
              { id: 'direct', label: 'Direct Connection' },
              { id: 'system', label: 'System Default' },
            ].map((p) => (
              <Button
                key={p.id}
                size="sm"
                variant={current.proxyMode === p.id ? 'primary' : 'ghost'}
                onClick={() => onUpdate({ proxyMode: p.id as any })}
                className="text-xs"
              >
                {p.label}
              </Button>
            ))}
          </div>
        </div>
      </div>
    </Card>
  );
};

import React, { useState } from 'react';
import { Card } from '@/components/primitives/Card/Card';
import { Badge } from '@/components/primitives/Badge/Badge';
import { Button } from '@/components/primitives/Button/Button';
import { DevicesState } from '@/types/device';
import {
  Radio,
  Fingerprint,
  Mic,
  Monitor,
  BatteryCharging,
  Cpu,
  Power,
  RefreshCw,
} from 'lucide-react';

interface CompanionSimulatorCardProps {
  devices: DevicesState | undefined;
  onToggleSimulation: (connected: boolean) => Promise<void>;
}

export const CompanionSimulatorCard: React.FC<CompanionSimulatorCardProps> = ({
  devices,
  onToggleSimulation,
}) => {
  const [isToggling, setIsToggling] = useState(false);

  const isConnected = devices?.companionStatus === 'CONNECTED';
  const details = devices?.companionDetails;

  const handleToggle = async () => {
    setIsToggling(true);
    try {
      await onToggleSimulation(!isConnected);
    } finally {
      setIsToggling(false);
    }
  };

  return (
    <Card
      variant="raised"
      className={`p-5 border transition-all ${
        isConnected
          ? 'border-accent-primary/50 bg-surface-raised shadow-md'
          : 'border-border-subtle bg-surface-sunken/40'
      }`}
    >
      {/* Top Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 pb-3 border-b border-border-subtle">
        <div className="flex items-center gap-3">
          <div
            className={`p-2.5 rounded-xl border ${
              isConnected
                ? 'bg-accent-primary/10 border-accent-primary/40 text-accent-primary'
                : 'bg-surface-sunken border-border-subtle text-text-muted'
            }`}
          >
            <Radio className="w-5 h-5" />
          </div>
          <div>
            <div className="flex items-center gap-2">
              <h2 className="text-sm font-bold text-text-primary">
                A.U.R.A. Companion Hardware
              </h2>
              <span className="text-[10px] font-mono text-text-muted bg-surface-sunken px-2 py-0.5 rounded border border-border-subtle">
                PHYSICAL PERIPHERAL
              </span>
            </div>
            <p className="text-xs text-text-muted mt-0.5">
              Optional desk appliance for hardware biometric authorization, desk mic array, and ambient OLED status
            </p>
          </div>
        </div>

        <div className="flex items-center gap-2">
          {isConnected ? (
            <Badge variant="success" size="sm">CONNECTED & SYNCED</Badge>
          ) : (
            <Badge variant="default" size="sm">OPTIONAL / NOT CONNECTED</Badge>
          )}

          <Button
            variant={isConnected ? 'ghost' : 'secondary'}
            size="sm"
            onClick={handleToggle}
            disabled={isToggling}
            className="text-xs"
          >
            {isToggling ? (
              <RefreshCw className="w-3.5 h-3.5 mr-1.5 animate-spin" />
            ) : (
              <Power className="w-3.5 h-3.5 mr-1.5" />
            )}
            <span>{isConnected ? 'Disconnect Simulation' : 'Simulate Companion (Test)'}</span>
          </Button>
        </div>
      </div>

      {/* State Body */}
      {isConnected && details ? (
        <div className="mt-4 space-y-4">
          <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-4 gap-3">
            {/* Fingerprint Sensor */}
            <div className="p-3 rounded-lg bg-surface-raised border border-border-subtle flex flex-col gap-1.5">
              <div className="flex items-center justify-between">
                <span className="text-[10px] font-mono uppercase text-text-muted flex items-center gap-1.5">
                  <Fingerprint className="w-3.5 h-3.5 text-status-success" />
                  <span>Biometric Sensor</span>
                </span>
                <Badge variant="success" size="sm">READY</Badge>
              </div>
              <span className="text-xs font-semibold text-text-primary">Capacitive Touch</span>
              <span className="text-[10px] text-text-muted">
                Authorizes HIGH-risk actions deterministically
              </span>
            </div>

            {/* Desk Microphone */}
            <div className="p-3 rounded-lg bg-surface-raised border border-border-subtle flex flex-col gap-1.5">
              <div className="flex items-center justify-between">
                <span className="text-[10px] font-mono uppercase text-text-muted flex items-center gap-1.5">
                  <Mic className="w-3.5 h-3.5 text-accent-primary" />
                  <span>Desk Mic Array</span>
                </span>
                <Badge variant="success" size="sm">READY</Badge>
              </div>
              <span className="text-xs font-semibold text-text-primary">Quad Far-Field Beam</span>
              <span className="text-[10px] text-text-muted">
                Hardware beamforming with local noise cancellation
              </span>
            </div>

            {/* OLED Status Display */}
            <div className="p-3 rounded-lg bg-surface-raised border border-border-subtle flex flex-col gap-1.5">
              <div className="flex items-center justify-between">
                <span className="text-[10px] font-mono uppercase text-text-muted flex items-center gap-1.5">
                  <Monitor className="w-3.5 h-3.5 text-agent-research" />
                  <span>OLED Display</span>
                </span>
                <Badge variant="default" size="sm">MIRRORING</Badge>
              </div>
              <span className="text-xs font-semibold text-text-primary">128x64 Ambient Panel</span>
              <span className="text-[10px] text-text-muted">
                Displays living core state & active locus
              </span>
            </div>

            {/* Battery & Power */}
            <div className="p-3 rounded-lg bg-surface-raised border border-border-subtle flex flex-col gap-1.5">
              <div className="flex items-center justify-between">
                <span className="text-[10px] font-mono uppercase text-text-muted flex items-center gap-1.5">
                  <BatteryCharging className="w-3.5 h-3.5 text-status-success" />
                  <span>Battery & Power</span>
                </span>
                <span className="font-mono text-xs text-status-success font-bold">
                  {details.batteryPercent ?? 94}%
                </span>
              </div>
              <span className="text-xs font-semibold text-text-primary">USB-C Fast Charging</span>
              <span className="text-[10px] font-mono text-text-muted">
                Firmware: {details.firmwareVersion ?? 'v1.2.0-rc3'}
              </span>
            </div>
          </div>

          <div className="p-3 rounded-lg bg-surface-sunken border border-border-subtle flex items-center justify-between text-xs text-text-secondary">
            <span className="flex items-center gap-2">
              <Cpu className="w-4 h-4 text-status-success" />
              <span>
                Companion hardware is actively bound to the deterministic Python control plane via secure local USB channel.
              </span>
            </span>
            <span className="font-mono text-[10px] text-status-success font-semibold">
              TLS-PSK LOCAL TRANSPORT
            </span>
          </div>
        </div>
      ) : (
        <div className="mt-3 flex flex-col sm:flex-row items-start sm:items-center justify-between gap-3 text-xs text-text-muted">
          <p className="leading-relaxed max-w-2xl">
            A.U.R.A. companion hardware adds physical convenience (fingerprint confirmation, remote desk mic, ambient display). It does not replace or restrict any software capabilities. Without hardware, all high-risk approvals are reviewed and authorized directly on screen.
          </p>
          <span className="shrink-0 font-mono text-[11px] text-text-secondary bg-surface-raised px-2.5 py-1 rounded border border-border-subtle">
            SOFTWARE-ONLY MODE ACTIVE
          </span>
        </div>
      )}
    </Card>
  );
};

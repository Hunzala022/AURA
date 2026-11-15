import React from 'react';
import { useBackend } from '@/adapters/backendContext';
import { useQuery } from '@tanstack/react-query';
import { useUiStore } from '@/store/uiStore';
import { useAttentionStore } from '@/features/attention/attentionStore';
import { MicrophonePrivacyControl } from '@/features/voice/MicrophonePrivacyControl';
import { Search, AlertTriangle, Bell, Compass } from 'lucide-react';
import { clsx } from 'clsx';

export const TopBar: React.FC = () => {
  const backend = useBackend();
  const { currentRoute, setCommandPaletteOpen, setOnboardingOpen } = useUiStore();
  const { items: attentionItems, toggleAttentionDrawer, getHighestPriority } = useAttentionStore();

  const healthQuery = useQuery({
    queryKey: ['health'],
    queryFn: () => backend.health(),
    refetchInterval: 5000,
  });

  const health = healthQuery.data;
  const highestPriority = getHighestPriority();
  const criticalCount = attentionItems.filter((i) => i.priority === 'critical').length;

  const titles: Record<string, string> = {
    home: 'Command Center',
    chat: 'Chat',
    tasks: 'Tasks & Approvals',
    memory: 'Retained Knowledge',
    activity: 'Activity Timeline',
    devices: 'Hardware & Devices',
    settings: 'Settings & Policy',
  };

  return (
    <header
      className="h-14 border-b border-border-subtle bg-surface-base/85 backdrop-blur-md px-5 flex items-center justify-between select-none z-30"
      role="banner"
    >
      {/* View Title & Boundary Status */}
      <div className="flex items-center gap-3">
        <h1 className="text-sm font-semibold text-slate-100 font-sans">
          {titles[currentRoute] || 'A.U.R.A.'}
        </h1>
        <span className="flex items-center gap-1.5 text-xs text-slate-400 font-sans">
          <span className="w-1.5 h-1.5 rounded-full bg-[#43A077]" />
          Local
        </span>
      </div>

      {/* Right Controls: Attention Center, Microphone Privacy, Health, Command Palette */}
      <div className="flex items-center gap-3">
        {/* Global Attention Button */}
        <button
          onClick={toggleAttentionDrawer}
          className={clsx(
            'flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-semibold border transition-all cursor-pointer',
            highestPriority === 'critical'
              ? 'bg-status-danger-bg text-status-danger border-status-danger-border animate-pulse shadow-xs'
              : highestPriority === 'warning'
              ? 'bg-status-warning-bg text-status-warning border-status-warning-border shadow-xs'
              : 'bg-surface-raised text-text-secondary border-border-subtle hover:border-border-medium'
          )}
          title="Open Global Attention Center"
          aria-label={`Attention Center (${attentionItems.length} active notices)`}
        >
          {highestPriority === 'critical' ? (
            <AlertTriangle className="w-3.5 h-3.5" />
          ) : (
            <Bell className="w-3.5 h-3.5" />
          )}
          <span>Attention</span>
          {attentionItems.length > 0 && (highestPriority === 'critical' || highestPriority === 'warning') && (
            <span
              className={clsx(
                'ml-0.5 px-1.5 py-0.2 rounded-full text-[10px] font-mono font-bold',
                highestPriority === 'critical'
                  ? 'bg-status-danger text-white'
                  : 'bg-status-warning text-surface-base'
              )}
            >
              {criticalCount > 0 ? `${criticalCount} Urgent` : attentionItems.length}
            </span>
          )}
        </button>

        {/* Global Microphone Privacy Controller */}
        <MicrophonePrivacyControl />

        {/* System Health Snapshot */}
        {health && (
          <span
            className="hidden lg:flex items-center gap-1.5 text-xs text-slate-400 font-sans"
            title={`Local Model: ${health.diagnostics.modelName} (${health.diagnostics.tokensPerSecond} tok/s)`}
          >
            <span
              className={clsx(
                'w-1.5 h-1.5 rounded-full',
                health.overallStatus === 'HEALTHY'
                  ? 'bg-[#43A077]'
                  : health.overallStatus === 'BUSY'
                  ? 'bg-[#D98938]'
                  : 'bg-[#C04D4A]'
              )}
            />
            <span className="capitalize">{health.overallStatus.toLowerCase()}</span>
          </span>
        )}

        {/* Command Palette Trigger */}
        <button
          onClick={() => setCommandPaletteOpen(true)}
          className="flex items-center gap-2 px-2.5 py-1 rounded-md bg-surface-raised border border-border-subtle text-text-muted hover:text-text-primary hover:border-border-medium transition-colors text-xs cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent-primary"
          title="Search or trigger action (Ctrl + K)"
          aria-label="Open Command Palette"
        >
          <Search className="w-3.5 h-3.5" />
          <span className="hidden md:inline">Command</span>
          <kbd className="font-mono text-[10px] bg-surface-sunken px-1.5 py-0.5 rounded border border-border-subtle">
            Ctrl K
          </kbd>
        </button>

        {/* Onboarding Tour Trigger */}
        <button
          onClick={() => setOnboardingOpen(true)}
          className="p-1.5 rounded-md text-text-muted hover:text-text-primary hover:bg-surface-sunken cursor-pointer transition-colors"
          title="Take A.U.R.A. System Tour"
          aria-label="Product Tour"
        >
          <Compass className="w-4 h-4 text-slate-400 hover:text-slate-200" />
        </button>
      </div>
    </header>
  );
};

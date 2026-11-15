import React, { useState } from 'react';
import { useBackend } from '@/adapters/backendContext';
import { useQuery } from '@tanstack/react-query';
import { AlertTriangle, RefreshCw, Wrench } from 'lucide-react';
import { useUiStore } from '@/store/uiStore';
import { InferenceOfflineModal } from '@/features/health/InferenceOfflineModal';

export const DegradedServiceBanner: React.FC = () => {
  const backend = useBackend();
  const { setCurrentRoute } = useUiStore();
  const [isTroubleshootOpen, setIsTroubleshootOpen] = useState(false);

  const healthQuery = useQuery({
    queryKey: ['health'],
    queryFn: () => backend.health(),
    refetchInterval: 4000,
  });

  const health = healthQuery.data;

  if (!health) return null;

  const isDegraded =
    health.overallStatus === 'DEGRADED' ||
    health.subsystems.aiCore === 'DEGRADED' ||
    health.subsystems.aiCore === 'OFFLINE' ||
    health.subsystems.security === 'DEGRADED' ||
    health.subsystems.security === 'OFFLINE';

  if (!isDegraded) return null;

  return (
    <>
      <div
        role="alert"
        className="bg-status-danger-bg border-b border-status-danger-border px-4 py-2 flex items-center justify-between text-xs text-text-primary z-40"
      >
        <div className="flex items-center gap-2">
          <AlertTriangle className="w-4 h-4 text-status-danger shrink-0" aria-hidden="true" />
          <span className="font-semibold text-status-danger">Subsystem Degraded:</span>
          <span className="text-text-secondary">
            Local Python control plane or AI engine reported offline status. Re-establishing connection...
          </span>
        </div>

        <div className="flex items-center gap-2">
          <button
            onClick={() => healthQuery.refetch()}
            className="flex items-center gap-1.5 px-2.5 py-1 rounded-md bg-surface-raised border border-border-subtle hover:bg-surface-overlay text-text-primary text-[11px] font-medium cursor-pointer"
          >
            <RefreshCw className="w-3 h-3" />
            <span>Retry Handshake</span>
          </button>
          <button
            onClick={() => setIsTroubleshootOpen(true)}
            className="flex items-center gap-1 px-2.5 py-1 rounded-md bg-accent-primary text-white text-[11px] font-semibold cursor-pointer hover:bg-accent-hover transition-colors"
          >
            <Wrench className="w-3 h-3" />
            <span>Troubleshoot</span>
          </button>
          <button
            onClick={() => setCurrentRoute('settings')}
            className="text-[11px] text-accent-primary hover:underline px-1 cursor-pointer"
          >
            Diagnostics
          </button>
        </div>
      </div>

      <InferenceOfflineModal
        isOpen={isTroubleshootOpen}
        onClose={() => setIsTroubleshootOpen(false)}
        onRetrySuccess={() => healthQuery.refetch()}
      />
    </>
  );
};


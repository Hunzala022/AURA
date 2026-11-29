import React, { useState } from 'react';
import { Dialog } from '@/components/primitives/Dialog/Dialog';
import { Button } from '@/components/primitives/Button/Button';
import { Badge } from '@/components/primitives/Badge/Badge';
import { useBackend } from '@/adapters/backendContext';
import { useUiStore } from '@/store/uiStore';
import {
  AlertTriangle,
  RefreshCw,
  Terminal,
  Server,
  ShieldCheck,
  Check,
  ExternalLink,
} from 'lucide-react';

interface InferenceOfflineModalProps {
  isOpen: boolean;
  onClose: () => void;
  onRetrySuccess?: () => void;
}

export const InferenceOfflineModal: React.FC<InferenceOfflineModalProps> = ({
  isOpen,
  onClose,
  onRetrySuccess,
}) => {
  const backend = useBackend();
  const { setCurrentRoute, addToast } = useUiStore();
  const [isRetrying, setIsRetrying] = useState(false);
  const [copiedCmd, setCopiedCmd] = useState<string | null>(null);

  const handleRetry = async () => {
    setIsRetrying(true);
    try {
      const health = await backend.health();
      if (health.subsystems.aiCore !== 'OFFLINE' && health.subsystems.aiCore !== 'DEGRADED') {
        addToast({
          type: 'success',
          title: 'Handshake Restored',
          message: 'Local llama-server inference engine reconnected successfully.',
        });
        onRetrySuccess?.();
        onClose();
      } else {
        addToast({
          type: 'warning',
          title: 'Still Unreachable',
          message: 'Local daemon did not acknowledge loopback ping on port 8080.',
        });
      }
    } catch (_err) {
      addToast({
        type: 'warning',
        title: 'Connection Refused',
        message: 'Could not establish TCP socket with 127.0.0.1:8080.',
      });
    } finally {
      setIsRetrying(false);
    }
  };

  const copyToClipboard = (text: string) => {
    navigator.clipboard?.writeText(text);
    setCopiedCmd(text);
    setTimeout(() => setCopiedCmd(null), 2000);
  };

  return (
    <Dialog
      isOpen={isOpen}
      onClose={onClose}
      title="Inference Engine Troubleshooting"
      description="Local llama-server connection diagnostic and recovery guide"
      footer={
        <div className="flex items-center justify-between w-full">
          <Button
            variant="ghost"
            size="sm"
            onClick={() => {
              onClose();
              setCurrentRoute('settings');
            }}
          >
            <ExternalLink className="w-3.5 h-3.5 mr-1" />
            <span>Open Network Settings</span>
          </Button>

          <div className="flex items-center gap-2">
            <Button variant="ghost" size="sm" onClick={onClose}>
              Dismiss
            </Button>
            <Button
              variant="primary"
              size="sm"
              onClick={handleRetry}
              disabled={isRetrying}
            >
              <RefreshCw className={`w-3.5 h-3.5 mr-1.5 ${isRetrying ? 'animate-spin' : ''}`} />
              <span>{isRetrying ? 'Pinging Loopback...' : 'Retry Handshake'}</span>
            </Button>
          </div>
        </div>
      }
    >
      <div className="space-y-4 py-1 text-xs">
        {/* Warning Banner */}
        <div className="p-3.5 rounded-xl bg-status-danger/10 border border-status-danger/30 flex items-start gap-3">
          <AlertTriangle className="w-5 h-5 text-status-danger shrink-0 mt-0.5" />
          <div className="flex flex-col gap-0.5">
            <div className="flex items-center gap-2">
              <span className="font-bold text-text-primary text-xs">
                Local AI Engine Unreachable (Port 8080)
              </span>
              <Badge variant="blocked" size="sm">OFFLINE</Badge>
            </div>
            <p className="text-[11px] text-text-secondary leading-relaxed">
              A.U.R.A.'s deterministic Python control plane could not establish a connection with the local llama-server service at <code className="font-mono text-status-danger">127.0.0.1:8080</code>.
            </p>
          </div>
        </div>

        {/* Step-by-Step Recovery Instructions */}
        <div className="space-y-2.5">
          <span className="font-semibold text-text-primary uppercase tracking-wider text-[11px]">
            Actionable Resolution Steps:
          </span>

          {/* Step 1: Start llama-server */}
          <div className="p-3 rounded-lg bg-surface-sunken border border-border-subtle space-y-1.5">
            <div className="flex items-center justify-between">
              <span className="font-semibold text-text-primary flex items-center gap-1.5">
                <Terminal className="w-3.5 h-3.5 text-accent-primary" />
                <span>1. Verify llama-server is Running</span>
              </span>
              <button
                type="button"
                onClick={() => copyToClipboard('cd /d D:\\AURA 1.0 && START_BRAIN_SERVER.bat')}
                className="text-[10px] text-accent-primary hover:underline flex items-center gap-1 cursor-pointer"
              >
                {copiedCmd === 'cd /d D:\\AURA 1.0 && START_BRAIN_SERVER.bat' ? <Check className="w-3 h-3 text-status-success" /> : null}
                <span>{copiedCmd === 'cd /d D:\\AURA 1.0 && START_BRAIN_SERVER.bat' ? 'Copied' : 'Copy'}</span>
              </button>
            </div>
            <p className="text-text-muted text-[11px]">
              Open PowerShell or Windows Terminal and launch the local brain server:
            </p>
            <pre className="p-2 rounded bg-surface-raised border border-border-subtle font-mono text-[11px] text-text-primary overflow-x-auto">
              cd /d D:\AURA 1.0 &amp;&amp; START_BRAIN_SERVER.bat
            </pre>
          </div>

          {/* Step 2: Model weights */}
          <div className="p-3 rounded-lg bg-surface-sunken border border-border-subtle space-y-1.5">
            <div className="flex items-center justify-between">
              <span className="font-semibold text-text-primary flex items-center gap-1.5">
                <Server className="w-3.5 h-3.5 text-status-info" />
                <span>2. Confirm Qwen3.5-4B Weights Are Loaded</span>
              </span>
              <button
                type="button"
                onClick={() => copyToClipboard('dir D:\\AURA 1.0\\models\\Qwen3.5-4B-UD-Q4_K_XL.gguf')}
                className="text-[10px] text-accent-primary hover:underline flex items-center gap-1 cursor-pointer"
              >
                {copiedCmd === 'dir D:\\AURA 1.0\\models\\Qwen3.5-4B-UD-Q4_K_XL.gguf' ? <Check className="w-3 h-3 text-status-success" /> : null}
                <span>{copiedCmd === 'dir D:\\AURA 1.0\\models\\Qwen3.5-4B-UD-Q4_K_XL.gguf' ? 'Copied' : 'Copy'}</span>
              </button>
            </div>
            <p className="text-text-muted text-[11px]">
              Confirm the Qwen3.5-4B Q4_K_XL weights exist on disk:
            </p>
            <pre className="p-2 rounded bg-surface-raised border border-border-subtle font-mono text-[11px] text-text-primary overflow-x-auto">
              dir D:\AURA 1.0\models\Qwen3.5-4B-UD-Q4_K_XL.gguf
            </pre>
          </div>
        </div>

        {/* Local inference reminder */}
        <div className="p-2.5 rounded-lg bg-surface-sunken border border-border-subtle flex items-center justify-between text-[11px] text-text-muted">
          <span className="flex items-center gap-1.5">
            <ShieldCheck className="w-3.5 h-3.5 text-status-success" />
            <span>AI inference runs locally on this workstation.</span>
          </span>
          <span className="font-mono text-[10px] text-status-success font-semibold">
            STRICT LOCAL ONLY
          </span>
        </div>
      </div>
    </Dialog>
  );
};

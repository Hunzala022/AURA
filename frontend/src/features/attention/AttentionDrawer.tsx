import React from 'react';
import { clsx } from 'clsx';
import { useAttentionStore } from './attentionStore';
import { useUiStore, PrimaryRoute } from '@/store/uiStore';
import { useBackend } from '@/adapters/backendContext';
import { Button } from '@/components/primitives/Button/Button';
import { Badge } from '@/components/primitives/Badge/Badge';
import {
  AlertTriangle,
  XCircle,
  Radio,
  ShieldAlert,
  HardDrive,
  CheckCircle2,
  X,
  ArrowRight,
  Trash2,
} from 'lucide-react';
import { AttentionItem, AttentionPriority } from '@/types/attention';

export const AttentionDrawer: React.FC = () => {
  const { items, isAttentionDrawerOpen, setAttentionDrawerOpen, removeAttentionItem, clearAll } =
    useAttentionStore();
  const { setCurrentRoute, setActiveApprovalModalId } = useUiStore();
  const backend = useBackend();

  if (!isAttentionDrawerOpen) return null;

  const handleAction = async (item: AttentionItem) => {
    if (item.type === 'APPROVAL_REQUIRED' && item.payload?.approvalId) {
      setActiveApprovalModalId(item.payload.approvalId);
      setCurrentRoute('tasks');
    } else if (item.type === 'MIC_LISTENING') {
      await backend.set_voice_state({ lifecycleState: 'MIC_OFF', isMuted: true });
    } else if (item.targetRoute) {
      setCurrentRoute(item.targetRoute as PrimaryRoute);
    }
    setAttentionDrawerOpen(false);
  };

  const getItemIcon = (_priority: AttentionPriority, type: AttentionItem['type']) => {
    switch (type) {
      case 'APPROVAL_REQUIRED':
        return <AlertTriangle className="w-4 h-4 text-status-warning shrink-0" />;
      case 'TASK_FAILURE':
        return <XCircle className="w-4 h-4 text-status-danger shrink-0" />;
      case 'MIC_LISTENING':
        return <Radio className="w-4 h-4 text-status-success animate-pulse shrink-0" />;
      case 'SECURITY_WARNING':
        return <ShieldAlert className="w-4 h-4 text-status-blocked shrink-0" />;
      case 'COMPANION_DISCONNECTED':
        return <HardDrive className="w-4 h-4 text-text-muted shrink-0" />;
      case 'TASK_COMPLETED':
        return <CheckCircle2 className="w-4 h-4 text-status-success shrink-0" />;
      default:
        return <AlertTriangle className="w-4 h-4 text-accent-primary shrink-0" />;
    }
  };

  const getPriorityBadge = (priority: AttentionPriority) => {
    switch (priority) {
      case 'critical':
        return <Badge variant="danger" size="sm">CRITICAL</Badge>;
      case 'warning':
        return <Badge variant="warning" size="sm">ATTENTION</Badge>;
      case 'privacy':
        return <Badge variant="info" size="sm">PRIVACY ACTIVE</Badge>;
      case 'info':
        return <Badge variant="default" size="sm">NOTICE</Badge>;
    }
  };

  return (
    <div
      className="fixed inset-0 z-50 flex justify-end bg-black/60 backdrop-blur-xs animate-fade-in"
      role="presentation"
      onClick={() => setAttentionDrawerOpen(false)}
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby="attention-drawer-title"
        onClick={(e) => e.stopPropagation()}
        className="w-full max-w-md h-full bg-surface-raised border-l border-border-medium shadow-2xl flex flex-col justify-between overflow-hidden"
      >
        {/* Header */}
        <div className="p-4 border-b border-border-subtle bg-surface-subtle/50 flex items-center justify-between">
          <div className="flex items-center gap-2">
            <AlertTriangle className="w-4 h-4 text-status-warning" />
            <h2 id="attention-drawer-title" className="text-sm font-semibold text-text-primary">
              Global Attention Center ({items.length})
            </h2>
          </div>
          <div className="flex items-center gap-1">
            {items.some((i) => i.isDismissible) && (
              <button
                onClick={clearAll}
                className="text-[11px] text-text-muted hover:text-text-primary px-2 py-1 rounded cursor-pointer"
                title="Clear dismissible items"
              >
                Clear Dismissible
              </button>
            )}
            <button
              onClick={() => setAttentionDrawerOpen(false)}
              aria-label="Close attention drawer"
              className="p-1.5 rounded-md text-text-muted hover:text-text-primary hover:bg-surface-sunken cursor-pointer"
            >
              <X className="w-4 h-4" />
            </button>
          </div>
        </div>

        {/* List of Attention Items */}
        <div className="flex-1 overflow-y-auto p-4 space-y-3">
          {items.length === 0 ? (
            <div className="h-full flex flex-col items-center justify-center text-center text-text-muted py-12">
              <CheckCircle2 className="w-10 h-10 text-status-success mb-2 opacity-80" />
              <p className="text-sm font-semibold text-text-secondary">All Clear</p>
              <p className="text-xs max-w-xs mt-1">
                No active approvals, errors, or security notices require your attention.
              </p>
            </div>
          ) : (
            items.map((item) => (
              <div
                key={item.id}
                className={clsx(
                  'p-3.5 rounded-xl border flex flex-col gap-2.5 transition-colors',
                  item.priority === 'critical'
                    ? 'bg-status-danger-bg/20 border-status-danger-border/60'
                    : item.priority === 'warning'
                    ? 'bg-status-warning-bg/20 border-status-warning-border/60'
                    : item.priority === 'privacy'
                    ? 'bg-status-info-bg/20 border-status-info-border/60'
                    : 'bg-surface-sunken border-border-subtle'
                )}
              >
                <div className="flex items-start justify-between gap-2">
                  <div className="flex items-center gap-2">
                    {getItemIcon(item.priority, item.type)}
                    <span className="text-xs font-semibold text-text-primary">{item.title}</span>
                  </div>
                  {getPriorityBadge(item.priority)}
                </div>

                <p className="text-xs text-text-secondary leading-relaxed pl-6">
                  {item.message}
                </p>

                <div className="flex items-center justify-between pt-1 border-t border-border-subtle/50 pl-6">
                  <span className="text-[10px] font-mono text-text-muted">
                    {new Date(item.timestamp).toLocaleTimeString()}
                  </span>

                  <div className="flex items-center gap-2">
                    {item.isDismissible && (
                      <button
                        onClick={() => removeAttentionItem(item.id)}
                        className="text-text-muted hover:text-text-primary p-1 rounded cursor-pointer"
                        title="Dismiss"
                      >
                        <Trash2 className="w-3.5 h-3.5" />
                      </button>
                    )}
                    {item.actionLabel && (
                      <Button
                        size="sm"
                        variant={item.priority === 'critical' ? 'destructive' : 'primary'}
                        onClick={() => handleAction(item)}
                        rightIcon={<ArrowRight className="w-3 h-3" />}
                      >
                        {item.actionLabel}
                      </Button>
                    )}
                  </div>
                </div>
              </div>
            ))
          )}
        </div>

        {/* Footer */}
        <div className="p-3 border-t border-border-subtle bg-surface-subtle/30 text-[11px] text-text-muted text-center">
          Attention gravity prioritizes high-risk execution gates and privacy streaming.
        </div>
      </div>
    </div>
  );
};

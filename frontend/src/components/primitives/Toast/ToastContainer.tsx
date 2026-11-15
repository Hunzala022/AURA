import React, { useEffect } from 'react';
import { clsx } from 'clsx';
import { useUiStore, ToastMessage } from '@/store/uiStore';
import { Button } from '@/components/primitives/Button/Button';
import {
  Info,
  CheckCircle2,
  AlertTriangle,
  AlertCircle,
  ShieldAlert,
  X,
} from 'lucide-react';

interface ToastItemProps {
  toast: ToastMessage;
  onDismiss: (id: string) => void;
}

const ToastItem: React.FC<ToastItemProps> = ({ toast, onDismiss }) => {
  // Auto-dismiss info and success toasts after 5 seconds
  useEffect(() => {
    if (toast.type === 'info' || toast.type === 'success') {
      const timer = setTimeout(() => {
        onDismiss(toast.id);
      }, 5000);
      return () => clearTimeout(timer);
    }
  }, [toast.id, toast.type, onDismiss]);

  const config: Record<
    ToastMessage['type'],
    { borderClass: string; bgClass: string; icon: React.ReactNode; role: 'status' | 'alert' }
  > = {
    info: {
      borderClass: 'border-border-medium',
      bgClass: 'bg-surface-raised',
      icon: <Info className="w-4 h-4 text-accent-primary shrink-0 mt-0.5" />,
      role: 'status',
    },
    success: {
      borderClass: 'border-status-success-border',
      bgClass: 'bg-surface-raised',
      icon: <CheckCircle2 className="w-4 h-4 text-status-success shrink-0 mt-0.5" />,
      role: 'status',
    },
    attention: {
      borderClass: 'border-status-warning-border',
      bgClass: 'bg-surface-raised shadow-lg ring-1 ring-status-warning-border/50',
      icon: <AlertTriangle className="w-4 h-4 text-status-warning shrink-0 mt-0.5" />,
      role: 'alert',
    },
    warning: {
      borderClass: 'border-status-warning-border/80',
      bgClass: 'bg-surface-raised shadow-lg',
      icon: <AlertCircle className="w-4 h-4 text-status-warning shrink-0 mt-0.5" />,
      role: 'alert',
    },
    critical: {
      borderClass: 'border-status-danger-border',
      bgClass: 'bg-status-danger-bg/40 shadow-xl ring-1 ring-status-danger-border',
      icon: <ShieldAlert className="w-4 h-4 text-status-danger shrink-0 mt-0.5" />,
      role: 'alert',
    },
  };

  const current = config[toast.type] || config.info;

  return (
    <div
      role={current.role}
      className={clsx(
        'w-full max-w-sm p-4 rounded-xl border backdrop-blur-md flex flex-col gap-2 pointer-events-auto shadow-md transition-all animate-slide-up',
        current.bgClass,
        current.borderClass
      )}
    >
      <div className="flex items-start justify-between gap-3">
        <div className="flex items-start gap-2.5">
          {current.icon}
          <div className="flex flex-col gap-0.5">
            <h3 className="text-xs font-semibold text-text-primary leading-tight">
              {toast.title}
            </h3>
            <p className="text-[11px] text-text-secondary leading-normal">
              {toast.message}
            </p>
          </div>
        </div>

        <button
          type="button"
          onClick={() => onDismiss(toast.id)}
          aria-label="Dismiss notification"
          className="text-text-muted hover:text-text-primary p-0.5 rounded cursor-pointer shrink-0"
        >
          <X className="w-3.5 h-3.5" />
        </button>
      </div>

      {toast.actionLabel && toast.onAction && (
        <div className="flex justify-end pt-1 border-t border-border-subtle/40">
          <Button
            size="sm"
            variant={toast.type === 'critical' || toast.type === 'attention' ? 'primary' : 'ghost'}
            onClick={() => {
              toast.onAction?.();
              onDismiss(toast.id);
            }}
          >
            {toast.actionLabel}
          </Button>
        </div>
      )}
    </div>
  );
};

export const ToastContainer: React.FC = () => {
  const { toasts, removeToast } = useUiStore();

  if (toasts.length === 0) return null;

  return (
    <div
      role="region"
      aria-label="Notifications Container"
      className="fixed bottom-14 right-6 z-50 flex flex-col gap-2 max-w-sm pointer-events-none"
    >
      {toasts.map((toast) => (
        <ToastItem key={toast.id} toast={toast} onDismiss={removeToast} />
      ))}
    </div>
  );
};

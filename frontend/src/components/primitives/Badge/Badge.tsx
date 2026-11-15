import React from 'react';
import { clsx } from 'clsx';

export type BadgeVariant =
  | 'default'
  | 'info'
  | 'success'
  | 'warning'
  | 'danger'
  | 'blocked'
  | 'agent'
  | 'boundary';

export interface BadgeProps {
  children: React.ReactNode;
  variant?: BadgeVariant;
  size?: 'sm' | 'md';
  icon?: React.ReactNode;
  className?: string;
}

export const Badge: React.FC<BadgeProps> = ({
  children,
  variant = 'default',
  size = 'md',
  icon,
  className,
}) => {
  const sizeStyles = {
    sm: 'text-[11px] px-2 py-0.5 gap-1',
    md: 'text-xs px-2.5 py-1 gap-1.5',
  };

  const variantStyles: Record<BadgeVariant, string> = {
    default: 'bg-surface-raised text-text-secondary border-border-subtle',
    info: 'bg-status-info-bg text-status-info border-status-info-border',
    success: 'bg-status-success-bg text-status-success border-status-success-border',
    warning: 'bg-status-warning-bg text-status-warning border-status-warning-border',
    danger: 'bg-status-danger-bg text-status-danger border-status-danger-border font-medium',
    blocked: 'bg-status-blocked-bg text-status-blocked border-status-blocked-border font-medium',
    agent: 'bg-surface-sunken text-accent-primary border-border-subtle',
    boundary: 'bg-surface-sunken text-boundary-local border-boundary-local/30 font-medium',
  };

  return (
    <span
      className={clsx(
        'inline-flex items-center font-mono rounded-md border select-none tracking-tight',
        sizeStyles[size],
        variantStyles[variant],
        className
      )}
    >
      {icon && <span aria-hidden="true" className="shrink-0">{icon}</span>}
      <span>{children}</span>
    </span>
  );
};

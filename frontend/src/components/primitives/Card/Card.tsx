import React from 'react';
import { clsx } from 'clsx';

export interface CardProps extends React.HTMLAttributes<HTMLDivElement> {
  variant?: 'base' | 'raised' | 'sunken' | 'overlay';
  isInteractive?: boolean;
}

export const Card: React.FC<CardProps> = ({
  children,
  className,
  variant = 'raised',
  isInteractive = false,
  ...props
}) => {
  const variantStyles = {
    base: 'bg-surface-base border-border-subtle',
    raised: 'bg-surface-raised border-border-subtle shadow-sm',
    sunken: 'bg-surface-sunken border-border-subtle',
    overlay: 'bg-surface-overlay border-border-medium shadow-md',
  };

  return (
    <div
      className={clsx(
        'rounded-lg border p-4 transition-colors',
        variantStyles[variant],
        isInteractive &&
          'hover:border-border-strong hover:bg-surface-overlay cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent-primary',
        className
      )}
      {...props}
    >
      {children}
    </div>
  );
};

import React from 'react';
import { Shield, Loader2 } from 'lucide-react';

export interface ColdBootLoaderProps {
  message?: string;
}

export const ColdBootLoader: React.FC<ColdBootLoaderProps> = ({
  message = 'Initializing A.U.R.A. Local Desktop Environment...',
}) => {
  return (
    <div
      role="status"
      aria-live="polite"
      className="h-screen w-screen flex flex-col items-center justify-center bg-surface-base text-text-primary select-none"
    >
      <div className="relative flex items-center justify-center mb-6">
        <div className="w-20 h-20 rounded-full border-2 border-accent-primary/30 flex items-center justify-center animate-pulse">
          <div className="w-14 h-14 rounded-full bg-surface-raised border border-border-medium flex items-center justify-center shadow-lg">
            <Shield className="w-7 h-7 text-accent-primary" />
          </div>
        </div>
        <Loader2 className="absolute w-24 h-24 text-accent-primary/20 animate-spin" />
      </div>

      <h1 className="text-base font-bold tracking-wider text-text-primary uppercase font-mono mb-1">
        A.U.R.A.
      </h1>
      <p className="text-xs text-text-muted mb-4 font-mono">
        Air-gapped Unified Responsive Agent
      </p>

      <div className="flex items-center gap-2 text-xs text-text-secondary bg-surface-sunken px-4 py-2 rounded-full border border-border-subtle">
        <Loader2 className="w-3.5 h-3.5 animate-spin text-accent-primary" />
        <span>{message}</span>
      </div>
    </div>
  );
};

import React, { createContext, useContext, useMemo } from 'react';
import { AuraBackendAdapter } from '@/types/adapter';
import { MockAuraBackendAdapter } from './MockAuraBackendAdapter';
import { RealAuraBackendAdapter } from './RealAuraBackendAdapter';

export { MockAuraBackendAdapter } from './MockAuraBackendAdapter';
export { RealAuraBackendAdapter } from './RealAuraBackendAdapter';

const BackendContext = createContext<AuraBackendAdapter | null>(null);

export interface BackendProviderProps {
  adapter?: AuraBackendAdapter;
  children: React.ReactNode;
}

export const BackendProvider: React.FC<BackendProviderProps> = ({ adapter, children }) => {
  // Always default to RealAuraBackendAdapter (connected to 127.0.0.1:8765)
  // unless VITE_AURA_USE_MOCK is explicitly configured as 'true'.
  const activeAdapter = useMemo(() => {
    if (adapter) return adapter;
    const meta = import.meta as any;
    const forceMock = meta?.env?.VITE_AURA_USE_MOCK === 'true';
    if (forceMock) {
      console.warn('[A.U.R.A.] Running in MOCK Adapter mode');
      return new MockAuraBackendAdapter();
    }
    console.info('[A.U.R.A.] Connecting to Real A.U.R.A. Backend Daemon (127.0.0.1:8765)');
    return new RealAuraBackendAdapter();
  }, [adapter]);

  if (typeof window !== 'undefined') {
    (window as any).__aura_backend__ = activeAdapter;
  }

  return (
    <BackendContext.Provider value={activeAdapter}>
      {children}
    </BackendContext.Provider>
  );
};

export function useBackend(): AuraBackendAdapter {
  const ctx = useContext(BackendContext);
  if (!ctx) {
    throw new Error('useBackend must be used within a BackendProvider');
  }
  return ctx;
}

import React, { useState } from 'react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { BackendProvider } from '@/adapters/backendContext';
import { LiveAnnouncerProvider } from '@/components/primitives/LiveAnnouncer';
import { ErrorBoundary } from './ErrorBoundary';
import { AuraBackendAdapter } from '@/types/adapter';

export interface AppProvidersProps {
  adapter?: AuraBackendAdapter;
  children: React.ReactNode;
}

export const AppProviders: React.FC<AppProvidersProps> = ({ adapter, children }) => {
  const [queryClient] = useState(
    () =>
      new QueryClient({
        defaultOptions: {
          queries: {
            staleTime: 1000 * 5,
            retry: 1,
            refetchOnWindowFocus: false,
          },
        },
      })
  );

  if (typeof window !== 'undefined') {
    (window as any).__aura_queryClient__ = queryClient;
  }

  return (
    <ErrorBoundary>
      <QueryClientProvider client={queryClient}>
        <BackendProvider adapter={adapter}>
          <LiveAnnouncerProvider>
            {children}
          </LiveAnnouncerProvider>
        </BackendProvider>
      </QueryClientProvider>
    </ErrorBoundary>
  );
};

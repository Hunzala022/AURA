import React from 'react';
import { AppProviders } from './AppProviders';
import { AppShell } from '@/layouts/AppShell';
import { AuraBackendAdapter } from '@/types/adapter';

export interface AppProps {
  adapter?: AuraBackendAdapter;
}

export const App: React.FC<AppProps> = ({ adapter }) => {
  return (
    <AppProviders adapter={adapter}>
      <AppShell />
    </AppProviders>
  );
};

export default App;

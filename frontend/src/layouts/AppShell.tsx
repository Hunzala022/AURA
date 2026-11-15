import React, { useEffect } from 'react';
import { Sidebar } from './Sidebar';
import { TopBar } from './TopBar';
import { DegradedServiceBanner } from './DegradedServiceBanner';
import { CommandPalette } from '@/features/commands/CommandPalette';
import { AttentionDrawer } from '@/features/attention/AttentionDrawer';
import { useAttentionSync } from '@/features/attention/useAttentionSync';
import { OnboardingModal } from '@/features/onboarding/OnboardingModal';
import { ToastContainer } from '@/components/primitives/Toast/ToastContainer';
import { DevScenarioBar } from '@/visualizations/DevScenarioBar';
import { useUiStore } from '@/store/uiStore';
import { HomePage } from '@/pages/HomePage';
import { ChatPage } from '@/pages/ChatPage';
import { TasksPage } from '@/pages/TasksPage';
import { MemoryPage } from '@/pages/MemoryPage';
import { ActivityPage } from '@/pages/ActivityPage';
import { DevicesPage } from '@/pages/DevicesPage';
import { SettingsPage } from '@/pages/SettingsPage';
import { DirectionGallery } from '@/visual-experiments/DirectionGallery';

export const AppShell: React.FC = () => {
  const { currentRoute, setCommandPaletteOpen, isOnboardingOpen, setOnboardingOpen } = useUiStore();

  // Run global attention synchronization
  useAttentionSync();

  // Check first-run onboarding status on mount and sync route from URL
  useEffect(() => {
    const completed = localStorage.getItem('aura_onboarding_completed');
    if (!completed) {
      setOnboardingOpen(true);
    }
    const path = window.location.pathname.replace(/^\//, '').toLowerCase();
    if (['chat', 'tasks', 'memory', 'activity', 'devices', 'settings'].includes(path)) {
      useUiStore.getState().setCurrentRoute(path as any);
    }
  }, [setOnboardingOpen]);

  // Global keyboard shortcut listener for Ctrl+K
  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        setCommandPaletteOpen(true);
      }
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [setCommandPaletteOpen]);

  const renderContent = () => {
    switch (currentRoute) {
      case 'home':
        return <HomePage />;
      case 'chat':
        return <ChatPage />;
      case 'tasks':
        return <TasksPage />;
      case 'memory':
        return <MemoryPage />;
      case 'activity':
        return <ActivityPage />;
      case 'devices':
        return <DevicesPage />;
      case 'settings':
        return <SettingsPage />;
      case 'experiments':
        return <DirectionGallery />;
      default:
        return <HomePage />;
    }
  };

  return (
    <div className="flex h-screen w-screen overflow-hidden bg-surface-base text-text-primary antialiased font-sans">
      {/* Primary Sidebar Navigation */}
      <Sidebar />

      {/* Main Content Region */}
      <div className="flex-1 flex flex-col h-full overflow-hidden relative">
        {/* Degraded service notification banner if Python backend is offline */}
        <DegradedServiceBanner />

        {/* Subtle Direction B Ambient Resonance Horizon */}
        <div className="h-[2px] w-full bg-gradient-to-r from-transparent via-teal-500/40 to-transparent shadow-[0_0_8px_rgba(20,184,166,0.3)] transition-all duration-700 pointer-events-none z-40" />

        {/* Global Top Status Region */}
        <TopBar />

        {/* Dynamic Route View Content */}
        <main
          className="flex-1 overflow-y-auto p-6 focus:outline-none focus-visible:ring-1 focus-visible:ring-accent-primary"
          tabIndex={-1}
          role="main"
          id="main-content"
        >
          {renderContent()}
        </main>

        {/* Developer Scenario Switcher Toolbar */}
        <DevScenarioBar />
      </div>

      {/* Ctrl+K Command Palette Modal */}
      <CommandPalette />

      {/* Global Attention Center Drawer */}
      <AttentionDrawer />

      {/* 5-Tier Semantic Toast Layer */}
      <ToastContainer />

      {/* First-Run Onboarding Walkthrough */}
      <OnboardingModal
        isOpen={isOnboardingOpen}
        onClose={() => {
          localStorage.setItem('aura_onboarding_completed', 'true');
          setOnboardingOpen(false);
        }}
      />
    </div>
  );
};

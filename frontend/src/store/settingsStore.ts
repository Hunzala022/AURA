import { create } from 'zustand';
import { ThemeMode, UiDensity, ExperienceMode } from '@/types/settings';

interface SettingsStoreState {
  theme: ThemeMode;
  density: UiDensity;
  experienceMode: ExperienceMode;
  developerDiagnosticsVisible: boolean;
  mockScenarioToolbarVisible: boolean;

  setTheme: (theme: ThemeMode) => void;
  setDensity: (density: UiDensity) => void;
  setExperienceMode: (mode: ExperienceMode) => void;
  setDeveloperDiagnosticsVisible: (visible: boolean) => void;
  setMockScenarioToolbarVisible: (visible: boolean) => void;
}

export const useSettingsStore = create<SettingsStoreState>((set) => ({
  theme: 'dark',
  density: 'comfortable',
  experienceMode: 'aura_command',
  developerDiagnosticsVisible: false,
  mockScenarioToolbarVisible: true,

  setTheme: (theme) => {
    document.documentElement.setAttribute('data-theme', theme);
    set({ theme });
  },
  setDensity: (density) => {
    document.documentElement.setAttribute('data-density', density);
    set({ density });
  },
  setExperienceMode: (experienceMode) => {
    document.documentElement.setAttribute('data-experience-mode', experienceMode);
    set({ experienceMode });
  },
  setDeveloperDiagnosticsVisible: (developerDiagnosticsVisible) =>
    set({ developerDiagnosticsVisible }),
  setMockScenarioToolbarVisible: (mockScenarioToolbarVisible) =>
    set({ mockScenarioToolbarVisible }),
}));

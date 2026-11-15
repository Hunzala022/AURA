import React, { useState } from 'react';
import { useBackend } from '@/adapters/backendContext';
import { useQuery, useMutation } from '@tanstack/react-query';
import { Tabs } from '@/components/primitives/Tabs/Tabs';
import { useUiStore } from '@/store/uiStore';
import { useSettingsStore } from '@/store/settingsStore';
import { AppearanceSettingsSection } from '@/features/settings/AppearanceSettingsSection';
import { VoiceLanguageSettingsSection } from '@/features/settings/VoiceLanguageSettingsSection';
import { SecurityPolicySettingsSection } from '@/features/settings/SecurityPolicySettingsSection';
import { NetworkSandboxingSection } from '@/features/settings/NetworkSandboxingSection';
import { AdvancedSettingsSection } from '@/features/settings/AdvancedSettingsSection';
import { INITIAL_SETTINGS } from '@/mocks/mockData';
import { AuraSettings } from '@/types/settings';
import {
  Mic,
  Shield,
  Palette,
  Terminal,
  Settings,
} from 'lucide-react';

export const SettingsPage: React.FC = () => {
  const backend = useBackend();
  const { addToast } = useUiStore();
  const { setTheme, setDensity, setExperienceMode } = useSettingsStore();

  const [activeTab, setActiveTab] = useState('voice');

  // Query settings from backend
  const settingsQuery = useQuery({
    queryKey: ['settings'],
    queryFn: () => backend.get_settings(),
  });

  // Mutation to persist settings partial
  const updateMutation = useMutation({
    mutationFn: (partial: Partial<AuraSettings>) => backend.update_settings(partial),
    onSuccess: () => {
      settingsQuery.refetch();
      addToast({
        type: 'success',
        title: 'Preferences Persisted',
        message: 'Settings saved to local encrypted configuration vault.',
      });
    },
    onError: () => {
      addToast({
        type: 'warning',
        title: 'Save Failed',
        message: 'Could not write settings to local configuration file.',
      });
    },
  });

  const settings = settingsQuery.data;

  const handleUpdate = (section: keyof AuraSettings, partial: any) => {
    if (!settings) return;
    const currentSection = settings[section] || {};
    updateMutation.mutate({
      [section]: {
        ...currentSection,
        ...partial,
      },
    });
  };

  const handleResetDefaults = async () => {
    try {
      await backend.update_settings(INITIAL_SETTINGS);
      setTheme(INITIAL_SETTINGS.appearance.theme);
      setDensity(INITIAL_SETTINGS.appearance.density);
      setExperienceMode(INITIAL_SETTINGS.appearance.experienceMode);
      settingsQuery.refetch();
      addToast({
        type: 'info',
        title: 'Settings Reset',
        message: 'All configuration values have been restored to factory defaults.',
      });
    } catch (_err) {
      addToast({
        type: 'warning',
        title: 'Reset Failed',
        message: 'Unable to restore factory settings.',
      });
    }
  };

  // Grouped by human intent (Prompt Section 16)
  const tabs = [
    { id: 'voice', label: 'How A.U.R.A. talks with you', icon: <Mic className="w-3.5 h-3.5 text-[#3E9B9E]" /> },
    { id: 'privacy', label: 'Privacy & security', icon: <Shield className="w-3.5 h-3.5 text-[#43A077]" /> },
    { id: 'appearance', label: 'Appearance', icon: <Palette className="w-3.5 h-3.5 text-[#8A7DB8]" /> },
    { id: 'advanced', label: 'Advanced', icon: <Terminal className="w-3.5 h-3.5 text-slate-400" /> },
  ];

  return (
    <div className="flex flex-col gap-5 max-w-4xl mx-auto py-2 font-sans animate-fade-in text-slate-100">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 pb-3 border-b border-white/5">
        <div>
          <h1 className="text-base font-bold text-slate-100 flex items-center gap-2">
            <Settings className="w-4 h-4 text-[#3E9B9E]" />
            Settings & preferences
          </h1>
          <p className="text-xs text-slate-400 mt-0.5">
            Personalize language, voice synthesis, security boundaries, appearance, and local runtime
          </p>
        </div>
      </div>

      {/* Human-Intent Tabs */}
      <div className="overflow-x-auto">
        <Tabs tabs={tabs} activeTabId={activeTab} onTabChange={setActiveTab} />
      </div>

      {/* Settings Section Panels */}
      <div className="flex flex-col gap-4">
        {activeTab === 'voice' && (
          <VoiceLanguageSettingsSection
            settings={settings?.voice}
            onUpdate={(partial) => handleUpdate('voice', partial)}
          />
        )}

        {activeTab === 'privacy' && (
          <div className="space-y-4">
            <SecurityPolicySettingsSection
              privacy={settings?.privacy}
              permissions={settings?.permissions}
              onUpdatePrivacy={(partial) => handleUpdate('privacy', partial)}
              onUpdatePermissions={(partial) => handleUpdate('permissions', partial)}
            />
            <NetworkSandboxingSection
              network={settings?.network}
              onUpdate={(partial) => handleUpdate('network', partial)}
            />
          </div>
        )}

        {activeTab === 'appearance' && (
          <AppearanceSettingsSection
            settings={settings?.appearance}
            onUpdate={(partial) => handleUpdate('appearance', partial)}
          />
        )}

        {activeTab === 'advanced' && (
          <AdvancedSettingsSection
            advanced={settings?.advanced}
            onUpdate={(partial) => handleUpdate('advanced', partial)}
            onResetDefaults={() => {
              void handleResetDefaults();
            }}
          />
        )}
      </div>
    </div>
  );
};

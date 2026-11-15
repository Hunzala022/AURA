import React from 'react';
import { clsx } from 'clsx';
import { Card } from '@/components/primitives/Card/Card';
import { AppearanceSettings, ExperienceMode, ThemeMode, UiDensity } from '@/types/settings';
import { useSettingsStore } from '@/store/settingsStore';
import { Check, Sun, Moon, Laptop, Eye } from 'lucide-react';

interface AppearanceSettingsSectionProps {
  settings: AppearanceSettings | undefined;
  onUpdate: (partial: Partial<AppearanceSettings>) => void;
}

export const AppearanceSettingsSection: React.FC<AppearanceSettingsSectionProps> = ({
  settings,
  onUpdate,
}) => {
  const {
    theme,
    setTheme,
    density,
    setDensity,
    experienceMode,
    setExperienceMode,
  } = useSettingsStore();

  const handleThemeChange = (newTheme: ThemeMode) => {
    setTheme(newTheme);
    onUpdate({ theme: newTheme });
  };

  const handleDensityChange = (newDensity: UiDensity) => {
    setDensity(newDensity);
    onUpdate({ density: newDensity });
  };

  const handleExperienceChange = (mode: ExperienceMode) => {
    setExperienceMode(mode);
    onUpdate({ experienceMode: mode });
  };

  const currentScale = settings?.fontSizeScale ?? 1.0;

  return (
    <Card variant="raised" className="flex flex-col gap-5 p-5">
      <div>
        <h2 className="text-base font-bold text-text-primary">Appearance & visual hierarchy</h2>
        <p className="text-xs text-text-muted mt-0.5">
          Token-driven visual customization, UI density scaling, and ergonomic presentation modes
        </p>
      </div>

      <div className="space-y-5 text-xs">
        {/* Color Theme Selector */}
        <div className="space-y-2">
          <label className="text-xs font-semibold text-slate-200 block">
            Color theme
          </label>
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
            {[
              { id: 'dark' as ThemeMode, label: 'Dark Mode', icon: <Moon className="w-4 h-4" />, desc: 'High-contrast dark obsidian palette for focus' },
              { id: 'light' as ThemeMode, label: 'Light Mode', icon: <Sun className="w-4 h-4" />, desc: 'Clean, crisp daytime readability' },
              { id: 'system' as ThemeMode, label: 'System Sync', icon: <Laptop className="w-4 h-4" />, desc: 'Matches Windows OS appearance preference' },
            ].map((t) => {
              const isSelected = theme === t.id;
              return (
                <button
                  key={t.id}
                  type="button"
                  onClick={() => handleThemeChange(t.id)}
                  className={clsx(
                    'p-3.5 rounded-xl border text-left cursor-pointer transition-all',
                    isSelected
                      ? 'border-white/[0.16] bg-[#161B24] shadow-sm'
                      : 'border-white/[0.05] bg-[#0E1116] hover:border-white/[0.1] hover:bg-[#12151C]'
                  )}
                >
                  <div className="flex items-center justify-between mb-1">
                    <div className="flex items-center gap-2 text-text-primary font-semibold">
                      {t.icon}
                      <span>{t.label}</span>
                    </div>
                    {isSelected && <Check className="w-3.5 h-3.5 text-[#3E9B9E]" />}
                  </div>
                  <p className="text-[11px] text-text-muted leading-relaxed">{t.desc}</p>
                </button>
              );
            })}
          </div>
        </div>

        {/* UI Density Selector */}
        <div className="pt-4 border-t border-border-subtle space-y-2">
          <label className="text-xs font-semibold text-slate-200 block">
            Interface density & compactness
          </label>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            {[
              {
                id: 'comfortable' as UiDensity,
                label: 'Comfortable Density',
                desc: 'Generous padding, larger touch targets, and balanced white space.',
              },
              {
                id: 'compact' as UiDensity,
                label: 'Compact Density',
                desc: 'Tight line spacing, maximum data density for power workflows.',
              },
            ].map((d) => {
              const isSelected = density === d.id;
              return (
                <button
                  key={d.id}
                  type="button"
                  onClick={() => handleDensityChange(d.id)}
                  className={clsx(
                    'p-3.5 rounded-xl border text-left cursor-pointer transition-all',
                    isSelected
                      ? 'border-white/[0.16] bg-[#161B24] shadow-sm'
                      : 'border-white/[0.05] bg-[#0E1116] hover:border-white/[0.1] hover:bg-[#12151C]'
                  )}
                >
                  <div className="flex items-center justify-between mb-1">
                    <span className="font-semibold text-text-primary">{d.label}</span>
                    {isSelected && <Check className="w-3.5 h-3.5 text-[#3E9B9E]" />}
                  </div>
                  <p className="text-[11px] text-text-muted leading-relaxed">{d.desc}</p>
                </button>
              );
            })}
          </div>
        </div>

        {/* Font Scaling */}
        <div className="pt-4 border-t border-border-subtle space-y-2">
          <div className="flex items-center justify-between">
            <label className="text-xs font-semibold text-slate-200 block">
              Typography scale
            </label>
            <span className="font-mono text-xs font-semibold text-[#3E9B9E]">
              {Math.round(currentScale * 100)}%
            </span>
          </div>
          <div className="inline-flex p-1 rounded-lg bg-[#0B0D11] border border-white/[0.06] gap-1">
            {[0.9, 1.0, 1.1, 1.25].map((scale) => {
              const isSelected = currentScale === scale;
              return (
                <button
                  key={scale}
                  type="button"
                  onClick={() => onUpdate({ fontSizeScale: scale })}
                  className={clsx(
                    'px-2.5 py-1 rounded-md text-xs font-mono font-medium transition-all cursor-pointer',
                    isSelected
                      ? 'bg-[#1C212B] text-slate-100 shadow-sm border border-white/[0.08]'
                      : 'text-slate-400 hover:text-slate-200 hover:bg-white/[0.02]'
                  )}
                >
                  {Math.round(scale * 100)}%
                </button>
              );
            })}
          </div>
        </div>

        {/* Experience Mode Presentation */}
        <div className="pt-4 border-t border-border-subtle space-y-2">
          <label className="text-xs font-semibold text-slate-200 block">
            Experience presentation
          </label>
          <p className="text-[11px] text-text-muted">
            Switches the interactive presentation mode while preserving identical deterministic backend execution logic.
          </p>

          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 mt-1">
            {[
              {
                id: 'aura_command' as ExperienceMode,
                title: 'AURA Command',
                desc: 'Technical command center optimized for developer execution and audit transparency.',
              },
              {
                id: 'aura_companion' as ExperienceMode,
                title: 'AURA Companion',
                desc: 'Ambient, conversational presentation emphasizing living agent progression.',
              },
              {
                id: 'aura_focus' as ExperienceMode,
                title: 'AURA Focus',
                desc: 'Distraction-free minimalist view focusing solely on active task locus.',
              },
            ].map((mode) => {
              const isSelected = experienceMode === mode.id;
              return (
                <button
                  key={mode.id}
                  type="button"
                  onClick={() => handleExperienceChange(mode.id)}
                  className={clsx(
                    'p-3.5 rounded-xl border text-left cursor-pointer transition-all',
                    isSelected
                      ? 'border-white/[0.16] bg-[#161B24] shadow-sm'
                      : 'border-white/[0.05] bg-[#0E1116] hover:border-white/[0.1] hover:bg-[#12151C]'
                  )}
                >
                  <div className="flex items-center justify-between mb-1">
                    <span className="font-semibold text-text-primary">{mode.title}</span>
                    {isSelected && <Check className="w-3.5 h-3.5 text-[#3E9B9E]" />}
                  </div>
                  <p className="text-[11px] text-text-muted leading-relaxed">{mode.desc}</p>
                </button>
              );
            })}
          </div>
        </div>

        {/* Reduced Motion Toggle */}
        <div className="pt-4 border-t border-border-subtle flex items-center justify-between">
          <div className="flex items-start gap-3">
            <Eye className="w-4 h-4 text-text-muted mt-0.5 shrink-0" />
            <div>
              <p className="font-semibold text-text-primary">Reduced motion transitions</p>
              <p className="text-text-muted text-[11px] mt-0.5">
                Disable living core particle pulses and transition animations for accessibility compliance.
              </p>
            </div>
          </div>
          <div className="inline-flex p-1 rounded-lg bg-[#0B0D11] border border-white/[0.06] gap-1">
            {['auto', 'reduce', 'no-preference'].map((opt) => {
              const isSelected = settings?.reducedMotion === opt;
              return (
                <button
                  key={opt}
                  type="button"
                  onClick={() => onUpdate({ reducedMotion: opt as any })}
                  className={clsx(
                    'px-2.5 py-1 rounded-md text-xs font-medium capitalize transition-all cursor-pointer',
                    isSelected
                      ? 'bg-[#1C212B] text-slate-100 shadow-sm border border-white/[0.08]'
                      : 'text-slate-400 hover:text-slate-200 hover:bg-white/[0.02]'
                  )}
                >
                  {opt === 'no-preference' ? 'Off' : opt}
                </button>
              );
            })}
          </div>
        </div>
      </div>
    </Card>
  );
};

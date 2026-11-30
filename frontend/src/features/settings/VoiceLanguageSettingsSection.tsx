import React from 'react';
import { clsx } from 'clsx';
import { Card } from '@/components/primitives/Card/Card';
import { VoiceLanguageSettings } from '@/types/settings';
import { LanguageMode, VoicePersona } from '@/types/voice';
import { Mic, Check, ShieldAlert } from 'lucide-react';

interface VoiceLanguageSettingsSectionProps {
  settings: VoiceLanguageSettings | undefined;
  onUpdate: (partial: Partial<VoiceLanguageSettings>) => void;
}

export const VoiceLanguageSettingsSection: React.FC<VoiceLanguageSettingsSectionProps> = ({
  settings,
  onUpdate,
}) => {
  if (!settings) return null;

  return (
    <Card variant="raised" className="flex flex-col gap-5 p-5">
      <div>
        <h2 className="text-base font-bold text-text-primary">Voice & language configuration</h2>
        <p className="text-xs text-text-muted mt-0.5">
          Conversational code-switching, Roman Urdu Latin script support, and local neural synthesis
        </p>
      </div>

      <div className="space-y-5 text-xs">
        {/* Interaction Language Mode */}
        <div className="space-y-2">
          <label className="text-xs font-semibold text-slate-200 block">
            Interaction language mode
          </label>
          <p className="text-[11px] text-text-muted">
            Roman Urdu uses Latin/English characters (e.g. <em>"Downloads folder check kro aur latest report open krdo"</em>). Urdu Arabic script is deliberately not used.
          </p>

          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 mt-1">
            {[
              {
                id: 'auto' as LanguageMode,
                label: 'Auto (Recommended)',
                desc: 'Dynamically adapts between English and Roman Urdu based on user prompt context.',
              },
              {
                id: 'en' as LanguageMode,
                label: 'English Only',
                desc: 'Strictly standard English grammar and technical terminology.',
              },
              {
                id: 'roman_urdu' as LanguageMode,
                label: 'Roman Urdu Only',
                desc: 'All conversational verbal feedback delivered in Roman Urdu Latin phrasing.',
              },
            ].map((lang) => {
              const isSelected = settings.languageMode === lang.id;
              return (
                <button
                  key={lang.id}
                  type="button"
                  onClick={() => onUpdate({ languageMode: lang.id })}
                  className={clsx(
                    'p-3.5 rounded-xl border text-left cursor-pointer transition-all',
                    isSelected
                      ? 'border-white/[0.16] bg-[#161B24] shadow-sm'
                      : 'border-white/[0.05] bg-[#0E1116] hover:border-white/[0.1] hover:bg-[#12151C]'
                  )}
                >
                  <div className="flex items-center justify-between mb-1">
                    <span className="font-semibold text-text-primary">{lang.label}</span>
                    {isSelected && (
                      <Check className="w-3.5 h-3.5 text-[#3E9B9E]" />
                    )}
                  </div>
                  <p className="text-[11px] text-text-muted leading-relaxed">{lang.desc}</p>
                </button>
              );
            })}
          </div>
        </div>

        {/* Voice Persona Selection */}
        <div className="pt-4 border-t border-border-subtle space-y-2">
          <label className="text-xs font-semibold text-slate-200 block">
            Speech synthesis persona
          </label>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            {[
              {
                id: 'female' as VoicePersona,
                name: 'AURA Primary (Female)',
                desc: 'Balanced, articulate, neutral-pitch vocal profile with clear phoneme rendering.',
              },
              {
                id: 'male' as VoicePersona,
                name: 'AURA Resonant (Male)',
                desc: 'Deeper, authoritative resonant timbre suited for audio confirmations.',
              },
            ].map((p) => {
              const isSelected = settings.persona === p.id;
              return (
                <button
                  key={p.id}
                  type="button"
                  onClick={() => onUpdate({ persona: p.id })}
                  className={clsx(
                    'p-3.5 rounded-xl border text-left cursor-pointer transition-all',
                    isSelected
                      ? 'border-white/[0.16] bg-[#161B24] shadow-sm'
                      : 'border-white/[0.05] bg-[#0E1116] hover:border-white/[0.1] hover:bg-[#12151C]'
                  )}
                >
                  <div className="flex items-center justify-between mb-1">
                    <span className="font-semibold text-text-primary">{p.name}</span>
                    {isSelected && <Check className="w-3.5 h-3.5 text-[#3E9B9E]" />}
                  </div>
                  <p className="text-[11px] text-text-muted leading-relaxed">{p.desc}</p>
                </button>
              );
            })}
          </div>
        </div>

        {/* Verbal Feedback Toggle */}
        <div className="pt-4 border-t border-border-subtle flex items-center justify-between">
          <div className="flex items-start gap-3">
            <Mic className="w-4 h-4 text-status-info mt-0.5 shrink-0" />
            <div>
              <p className="font-semibold text-text-primary">Verbal Audio Feedback (TTS)</p>
              <p className="text-text-muted text-[11px] mt-0.5">
                Enable local neural speech synthesis (Kokoro / Piper) to read responses aloud upon task completion.
              </p>
            </div>
          </div>
          <label className="relative inline-flex items-center cursor-pointer">
            <input
              type="checkbox"
              checked={settings.speechOutputEnabled}
              onChange={(e) => onUpdate({ speechOutputEnabled: e.target.checked })}
              className="sr-only peer"
            />
            <div className="w-9 h-5 bg-surface-raised peer-focus:outline-none rounded-full peer peer-checked:after:translate-x-full peer-checked:after:border-white after:content-[''] after:absolute after:top-[2px] after:left-[2px] after:bg-white after:border-border-subtle after:border after:rounded-full after:h-4 after:w-4 after:transition-all peer-checked:bg-accent-primary border border-border-subtle" />
          </label>
        </div>

        {/* Full-Duplex AEC, Mid-Speech Barge-In, Wake Word & Proactive Companion */}
        <div className="pt-4 border-t border-border-subtle space-y-3">
          {[
            {
              key: 'aecEnabled' as const,
              val: settings.aecEnabled ?? true,
              title: 'Full-Duplex Echo Cancellation (AEC)',
              desc: 'Filters speaker playback from the microphone so voice input stays active while A.U.R.A. speaks.',
            },
            {
              key: 'bargeInEnabled' as const,
              val: settings.bargeInEnabled ?? true,
              title: 'Mid-Speech Voice Barge-In',
              desc: 'Immediately stops A.U.R.A. speech output when local Silero VAD detects you speaking.',
            },
            {
              key: 'wakeWordEnabled' as const,
              val: settings.wakeWordEnabled ?? false,
              title: 'Local Wake-Word Detection ("Hey Jarvis")',
              desc: 'Offline CPU openWakeWord listener (opt-in; off by default for microphone privacy).',
            },
            {
              key: 'proactiveCompanionEnabled' as const,
              val: settings.proactiveCompanionEnabled ?? false,
              title: 'Proactive Companion Reminders',
              desc: 'Allows background scheduled reminders and helpful nudges in the local UI.',
            },
            {
              key: 'proactiveScreenContextConsent' as const,
              val: settings.proactiveScreenContextConsent ?? false,
              title: 'Screen Context Awareness (Explicit Consent)',
              desc: 'Opt-in read-only active browser title/URL awareness for proactive companion context (off by default).',
            },
          ].map((item) => (
            <div key={item.key} className="flex items-center justify-between gap-4">
              <div>
                <p className="font-semibold text-text-primary">{item.title}</p>
                <p className="text-text-muted text-[11px] mt-0.5">{item.desc}</p>
              </div>
              <label className="relative inline-flex items-center cursor-pointer shrink-0">
                <input
                  type="checkbox"
                  checked={item.val}
                  onChange={(e) => onUpdate({ [item.key]: e.target.checked })}
                  className="sr-only peer"
                />
                <div className="w-9 h-5 bg-surface-raised peer-focus:outline-none rounded-full peer peer-checked:after:translate-x-full peer-checked:after:border-white after:content-[''] after:absolute after:top-[2px] after:left-[2px] after:bg-white after:border-border-subtle after:border after:rounded-full after:h-4 after:w-4 after:transition-all peer-checked:bg-accent-primary border border-border-subtle" />
              </label>
            </div>
          ))}
        </div>

        {/* Push-to-Talk Key & Speech Rate */}
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 pt-4 border-t border-border-subtle">
          <div className="p-3.5 rounded-xl bg-[#0E1116] border border-white/[0.05] space-y-1.5">
            <span className="text-xs font-semibold text-text-primary block">Push-to-talk shortcut key</span>
            <p className="text-[11px] text-text-muted">
              Hold key down to capture speech; release to trigger transcription.
            </p>
            <div className="inline-flex p-1 rounded-lg bg-[#0B0D11] border border-white/[0.06] gap-1 mt-1">
              {['Space', 'Alt', 'Control', 'F2'].map((key) => {
                const isSelected = settings.pushToTalkKey === key;
                return (
                  <button
                    key={key}
                    type="button"
                    onClick={() => onUpdate({ pushToTalkKey: key })}
                    className={clsx(
                      'px-2.5 py-1 rounded-md text-xs font-medium transition-all cursor-pointer',
                      isSelected
                        ? 'bg-[#1C212B] text-slate-100 shadow-sm border border-white/[0.08]'
                        : 'text-slate-400 hover:text-slate-200 hover:bg-white/[0.02]'
                    )}
                  >
                    {key}
                  </button>
                );
              })}
            </div>
          </div>

          <div className="p-3.5 rounded-xl bg-[#0E1116] border border-white/[0.05] space-y-1.5">
            <span className="text-xs font-semibold text-text-primary block">Speech cadence & rate</span>
            <p className="text-[11px] text-text-muted">
              Adjust tempo of local neural voice synthesis.
            </p>
            <div className="inline-flex p-1 rounded-lg bg-[#0B0D11] border border-white/[0.06] gap-1 mt-1">
              {(['slower', 'natural', 'faster'] as const).map((rate) => {
                const isSelected = settings.speechRate === rate;
                return (
                  <button
                    key={rate}
                    type="button"
                    onClick={() => onUpdate({ speechRate: rate })}
                    className={clsx(
                      'px-2.5 py-1 rounded-md text-xs font-medium capitalize transition-all cursor-pointer',
                      isSelected
                        ? 'bg-[#1C212B] text-slate-100 shadow-sm border border-white/[0.08]'
                        : 'text-slate-400 hover:text-slate-200 hover:bg-white/[0.02]'
                    )}
                  >
                    {rate}
                  </button>
                );
              })}
            </div>
          </div>
        </div>

        {/* Security Warning on Voice Authorizations */}
        <div className="p-3 rounded-lg bg-surface-sunken border border-border-subtle flex items-start gap-2.5 text-text-muted text-[11px]">
          <ShieldAlert className="w-4 h-4 text-status-warning shrink-0 mt-0.5" />
          <p className="leading-relaxed">
            <strong>Security Boundary:</strong> Voice utterances (such as saying <em>"yes, do it"</em>) will <strong>never</strong> authorize high-risk actions. Explicit on-screen confirmation or companion biometric touch is strictly required.
          </p>
        </div>
      </div>
    </Card>
  );
};

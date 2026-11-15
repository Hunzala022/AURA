import React, { useState } from 'react';
import { Dialog } from '@/components/primitives/Dialog/Dialog';
import { Button } from '@/components/primitives/Button/Button';
import { Badge } from '@/components/primitives/Badge/Badge';
import { useBackend } from '@/adapters/backendContext';
import { useUiStore } from '@/store/uiStore';
import { LanguageMode, VoicePersona } from '@/types/voice';
import {
  ShieldCheck,
  Globe,
  Radio,
  Check,
  ArrowRight,
  ArrowLeft,
  Lock,
  Volume2,
  AlertTriangle,
  Compass,
} from 'lucide-react';

interface OnboardingModalProps {
  isOpen: boolean;
  onClose: () => void;
}

export const OnboardingModal: React.FC<OnboardingModalProps> = ({ isOpen, onClose }) => {
  const backend = useBackend();
  const { setCurrentRoute, addToast } = useUiStore();
  const [currentStep, setCurrentStep] = useState(1);

  // Step 3 state
  const [selectedLanguage, setSelectedLanguage] = useState<LanguageMode>('auto');
  const [selectedPersona, setSelectedPersona] = useState<VoicePersona>('female');

  const totalSteps = 5;

  const handleFinish = async () => {
    try {
      await backend.update_settings({
        voice: {
          languageMode: selectedLanguage,
          persona: selectedPersona,
          speechOutputEnabled: true,
          inputDeviceId: 'default_mic',
          outputDeviceId: 'default_speakers',
          pushToTalkKey: 'Space',
          speechRate: 'natural',
        },
      });
    } catch (_err) {
      console.warn('Failed to persist onboarding preferences to backend', _err);
    }

    localStorage.setItem('aura_onboarding_completed', 'true');
    onClose();
    setCurrentRoute('home');
    addToast({
      type: 'success',
      title: 'Welcome to A.U.R.A.',
      message: 'Onboarding completed. Your workstation is verified and ready.',
    });
  };

  const steps = [
    { num: 1, title: 'Welcome' },
    { num: 2, title: 'Local AI & Security' },
    { num: 3, title: 'Language & Voice' },
    { num: 4, title: 'Security Model' },
    { num: 5, title: 'Get Started' },
  ];

  return (
    <Dialog
      isOpen={isOpen}
      onClose={onClose}
      title="Welcome to A.U.R.A."
      description="Air-gapped Unified Responsive Agent • First-Run System Orientation"
      footer={
        <div className="flex items-center justify-between w-full">
          {/* Step indicator */}
          <div className="flex items-center gap-1.5 font-mono text-xs text-text-muted">
            <span>Step {currentStep} of {totalSteps}</span>
            <div className="flex items-center gap-1 ml-2">
              {steps.map((s) => (
                <div
                  key={s.num}
                  className={`h-1.5 rounded-full transition-all duration-300 ${
                    s.num === currentStep
                      ? 'w-6 bg-accent-primary'
                      : s.num < currentStep
                      ? 'w-2 bg-status-success'
                      : 'w-2 bg-surface-raised'
                  }`}
                />
              ))}
            </div>
          </div>

          <div className="flex items-center gap-2 shrink-0">
            <Button
              variant="ghost"
              size="sm"
              onClick={handleFinish}
              className="inline-flex flex-row items-center whitespace-nowrap shrink-0 text-text-muted hover:text-text-primary"
            >
              Skip
            </Button>

            {currentStep > 1 && (
              <Button
                variant="ghost"
                size="sm"
                leftIcon={<ArrowLeft className="w-3.5 h-3.5 shrink-0" />}
                onClick={() => setCurrentStep((s) => s - 1)}
                className="inline-flex flex-row items-center whitespace-nowrap shrink-0"
              >
                Back
              </Button>
            )}

            {currentStep < totalSteps ? (
              <Button
                variant="primary"
                size="sm"
                rightIcon={<ArrowRight className="w-3.5 h-3.5 shrink-0" />}
                onClick={() => setCurrentStep((s) => s + 1)}
                className="inline-flex flex-row items-center whitespace-nowrap shrink-0"
              >
                Continue
              </Button>
            ) : (
              <Button
                variant="primary"
                size="sm"
                leftIcon={<Compass className="w-3.5 h-3.5 shrink-0" />}
                onClick={handleFinish}
                className="inline-flex flex-row items-center whitespace-nowrap shrink-0"
              >
                Launch A.U.R.A.
              </Button>
            )}
          </div>
        </div>
      }
    >
      <div className="py-2 text-xs text-text-secondary min-h-[300px] flex flex-col justify-center">
        {/* STEP 1: WELCOME & PHILOSOPHY */}
        {currentStep === 1 && (
          <div className="space-y-4 animate-fade-in">
            <div className="p-5 rounded-2xl bg-slate-900 border border-slate-800 flex items-start gap-3.5 shadow-sm">
              <div className="p-3 rounded-xl bg-teal-500/10 border border-teal-500/30 text-teal-400 shrink-0 mt-0.5">
                <ShieldCheck className="w-6 h-6 text-teal-400" />
              </div>
              <div className="space-y-1.5">
                <h3 className="text-base font-bold text-slate-100">
                  Meet A.U.R.A.
                </h3>
                <p className="text-xs text-slate-300 leading-relaxed font-medium">
                  Your private AI assistant that can understand, act, and work on your computer.
                </p>
                <div className="pt-2 space-y-1 text-xs text-slate-400">
                  <p className="flex items-center gap-2">
                    <span className="w-1.5 h-1.5 rounded-full bg-emerald-400" />
                    <span><strong>AI stays local:</strong> All reasoning runs entirely on your workstation.</span>
                  </p>
                  <p className="flex items-center gap-2">
                    <span className="w-1.5 h-1.5 rounded-full bg-teal-400" />
                    <span><strong>Actions stay under your control:</strong> Sensitive actions pause for your decision.</span>
                  </p>
                </div>
              </div>
            </div>

            <div className="p-3.5 rounded-xl bg-slate-900/60 border border-slate-800 flex items-start gap-3">
              <Radio className="w-5 h-5 text-teal-400 shrink-0 mt-0.5" />
              <div className="space-y-0.5">
                <span className="font-semibold text-slate-200 text-xs">
                  Standalone Software Architecture
                </span>
                <p className="text-[11px] text-slate-400 leading-relaxed">
                  All features are fully operational on this PC. No external hardware appliance is required.
                </p>
              </div>
            </div>
          </div>
        )}

        {/* STEP 2: PRIVACY & LOCAL PROCESSING */}
        {currentStep === 2 && (
          <div className="space-y-4 animate-fade-in">
            <div className="p-4 rounded-xl bg-emerald-500/10 border border-emerald-500/30 flex items-start gap-3">
              <ShieldCheck className="w-5 h-5 text-emerald-400 shrink-0 mt-0.5" />
              <div>
                <h3 className="text-sm font-bold text-slate-100">
                  Your Data Stays on This Computer
                </h3>
                <p className="text-xs text-slate-300 mt-1 leading-relaxed">
                  Your files, notes, and instructions never leave your machine. A.U.R.A. operates locally with encrypted storage and zero cloud telemetry.
                </p>
              </div>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5 text-xs">
              <div className="p-3 rounded-xl bg-slate-900 border border-slate-800 flex flex-col gap-1">
                <span className="text-[10px] text-slate-500 uppercase font-mono">Local Intelligence</span>
                <span className="text-slate-200 font-semibold">On-Device AI</span>
                <span className="text-[10px] text-emerald-400">Local AI inference</span>
              </div>
              <div className="p-3 rounded-xl bg-slate-900 border border-slate-800 flex flex-col gap-1">
                <span className="text-[10px] text-slate-500 uppercase font-mono">Private Memory</span>
                <span className="text-slate-200 font-semibold">Local Encrypted Store</span>
                <span className="text-[10px] text-emerald-400">Protected on disk</span>
              </div>
              <div className="p-3 rounded-xl bg-slate-900 border border-slate-800 flex flex-col gap-1">
                <span className="text-[10px] text-slate-500 uppercase font-mono">Privacy Guarantee</span>
                <span className="text-slate-200 font-semibold">Zero Telemetry</span>
                <span className="text-[10px] text-emerald-400">Private by design</span>
              </div>
            </div>
          </div>
        )}

        {/* STEP 3: LANGUAGE & VOICE */}
        {currentStep === 3 && (
          <div className="space-y-4 animate-fade-in">
            <div className="space-y-1.5">
              <div className="flex items-center gap-2">
                <Globe className="w-4 h-4 text-accent-primary" />
                <h3 className="text-xs font-bold text-text-primary uppercase tracking-wider">
                  Select Interaction Language Mode
                </h3>
              </div>
              <p className="text-[11px] text-text-muted">
                Roman Urdu uses English/Latin characters (e.g. <em>"Downloads folder check kro"</em>). Arabic script is not used.
              </p>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5">
              {[
                { id: 'auto' as LanguageMode, label: 'Auto (Recommended)', desc: 'Seamless code-switching between English and Roman Urdu' },
                { id: 'en' as LanguageMode, label: 'English Only', desc: 'Standard technical English' },
                { id: 'roman_urdu' as LanguageMode, label: 'Roman Urdu Only', desc: 'Urdu written in Latin characters' },
              ].map((l) => (
                <button
                  key={l.id}
                  type="button"
                  onClick={() => setSelectedLanguage(l.id)}
                  className={`p-3 rounded-xl border text-left cursor-pointer transition-all ${
                    selectedLanguage === l.id
                      ? 'border-accent-primary bg-accent-primary/10'
                      : 'border-border-subtle bg-surface-sunken hover:border-border-medium'
                  }`}
                >
                  <div className="flex items-center justify-between mb-1">
                    <span className="font-semibold text-text-primary text-xs">{l.label}</span>
                    {selectedLanguage === l.id && <Check className="w-3.5 h-3.5 text-accent-primary" />}
                  </div>
                  <p className="text-[11px] text-text-muted">{l.desc}</p>
                </button>
              ))}
            </div>

            <div className="pt-2 border-t border-border-subtle space-y-1.5">
              <div className="flex items-center gap-2">
                <Volume2 className="w-4 h-4 text-agent-comm" />
                <h3 className="text-xs font-bold text-text-primary uppercase tracking-wider">
                  Speech Synthesis Persona
                </h3>
              </div>
              <div className="grid grid-cols-2 gap-2.5">
                {[
                  { id: 'female' as VoicePersona, label: 'AURA Primary (Female)', desc: 'Articulate, neutral-pitch voice' },
                  { id: 'male' as VoicePersona, label: 'AURA Resonant (Male)', desc: 'Warm, deeper resonant timbre' },
                ].map((p) => (
                  <button
                    key={p.id}
                    type="button"
                    onClick={() => setSelectedPersona(p.id)}
                    className={`p-2.5 rounded-xl border text-left cursor-pointer transition-all ${
                      selectedPersona === p.id
                        ? 'border-accent-primary bg-accent-primary/10'
                        : 'border-border-subtle bg-surface-sunken hover:border-border-medium'
                    }`}
                  >
                    <div className="flex items-center justify-between">
                      <span className="font-semibold text-text-primary text-xs">{p.label}</span>
                      {selectedPersona === p.id && <Check className="w-3.5 h-3.5 text-accent-primary" />}
                    </div>
                  </button>
                ))}
              </div>
            </div>
          </div>
        )}

        {/* STEP 4: SECURITY ORIENTATION */}
        {currentStep === 4 && (
          <div className="space-y-3.5 animate-fade-in">
            <div className="space-y-1">
              <div className="flex items-center gap-2">
                <Lock className="w-4 h-4 text-status-warning" />
                <h3 className="text-xs font-bold text-text-primary uppercase tracking-wider">
                  Deterministic Security & Approval Gates
                </h3>
              </div>
              <p className="text-[11px] text-text-muted">
                A.U.R.A. will <strong>never</strong> execute high-risk actions without your explicit approval. Below is what an approval card looks like:
              </p>
            </div>

            {/* Interactive Mock High-Risk Card */}
            <div className="p-3.5 rounded-xl bg-surface-raised border border-status-warning/40 shadow-sm space-y-2.5">
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-2">
                  <AlertTriangle className="w-4 h-4 text-status-warning" />
                  <span className="font-bold text-text-primary text-xs">
                    Sample Review: Permanent File Deletion
                  </span>
                </div>
                <Badge variant="warning" size="sm">High-risk</Badge>
              </div>

              <div className="p-2 rounded bg-surface-sunken border border-border-subtle font-mono text-[11px] space-y-1 text-text-secondary">
                <div className="flex justify-between">
                  <span className="text-text-muted">Target Path:</span>
                  <span className="text-text-primary font-bold">C:\Users\User\Downloads\cache.zip</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-text-muted">Impact:</span>
                  <span className="text-status-danger">Permanent deletion from disk</span>
                </div>
              </div>

              <div className="flex items-center justify-end gap-2 pt-1 border-t border-border-subtle">
                <span className="text-[10px] text-text-muted mr-auto">
                  Voice saying "yes" is never accepted as authorization.
                </span>
                <span className="px-2.5 py-1 rounded bg-surface-sunken border border-border-subtle text-text-muted text-[11px] font-medium">
                  Deny
                </span>
                <span className="px-2.5 py-1 rounded bg-status-warning text-black text-[11px] font-bold">
                  Approve
                </span>
              </div>
            </div>
          </div>
        )}

        {/* STEP 5: READY TO BEGIN */}
        {currentStep === 5 && (
          <div className="space-y-4 animate-fade-in text-center py-4">
            <div className="w-12 h-12 rounded-2xl bg-accent-primary/10 border border-accent-primary/30 text-accent-primary flex items-center justify-center mx-auto">
              <Check className="w-6 h-6 text-accent-primary" />
            </div>

            <div className="space-y-1 max-w-md mx-auto">
              <h3 className="text-base font-bold text-text-primary">
                Your Workstation is Configured
              </h3>
              <p className="text-xs text-text-muted leading-relaxed">
                You are ready to command A.U.R.A. You can use the chat input, trigger voice transcription, or summon the command palette anytime with <kbd className="font-mono bg-surface-sunken px-1.5 py-0.5 rounded border border-border-subtle text-text-primary">Ctrl+K</kbd>.
              </p>
            </div>

            <div className="pt-2 flex justify-center">
              <span className="text-[11px] font-mono text-status-success bg-surface-sunken px-3 py-1 rounded-full border border-border-subtle">
                Local Inference Verified • Deterministic Security Enforced • System Ready
              </span>
            </div>
          </div>
        )}
      </div>
    </Dialog>
  );
};

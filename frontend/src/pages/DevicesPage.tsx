import React, { useState } from 'react';
import { useBackend } from '@/adapters/backendContext';
import { useQuery } from '@tanstack/react-query';
import { useUiStore } from '@/store/uiStore';
import {
  HardDrive,
  Mic,
  Volume2,
  Radio,
  ShieldCheck,
  Power,
  ChevronDown,
  ChevronUp,
} from 'lucide-react';

export const DevicesPage: React.FC = () => {
  const backend = useBackend();
  const { addToast } = useUiStore();
  const [showDiagnostics, setShowDiagnostics] = useState(false);
  const [isTogglingCompanion, setIsTogglingCompanion] = useState(false);

  const devicesQuery = useQuery({
    queryKey: ['devices'],
    queryFn: () => backend.get_devices(),
    refetchInterval: 3000,
  });

  const healthQuery = useQuery({
    queryKey: ['system-health'],
    queryFn: () => backend.health(),
    refetchInterval: 2500,
  });

  const devices = devicesQuery.data;
  const health = healthQuery.data;
  const isCompanionConnected = devices?.companionStatus === 'CONNECTED';

  const handleToggleCompanion = async () => {
    setIsTogglingCompanion(true);
    try {
      await backend.set_companion_simulation(!isCompanionConnected);
      devicesQuery.refetch();
      healthQuery.refetch();
      addToast({
        type: !isCompanionConnected ? 'success' : 'info',
        title: !isCompanionConnected ? 'Companion Connected (Test)' : 'Companion Disconnected',
        message: !isCompanionConnected
          ? 'Companion peripheral simulated for testing.'
          : 'Reverted to standalone software-only workstation mode.',
      });
    } catch (_err) {
      addToast({
        type: 'warning',
        title: 'Simulation Error',
        message: 'Could not toggle companion peripheral state.',
      });
    } finally {
      setIsTogglingCompanion(false);
    }
  };

  return (
    <div className="flex flex-col gap-5 max-w-4xl mx-auto py-2 font-sans animate-fade-in text-slate-100">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 pb-3 border-b border-white/[0.06]">
        <div>
          <h1 className="text-base font-semibold text-slate-100 flex items-center gap-2">
            <HardDrive className="w-4 h-4 text-[#3E9B9E]" />
            Devices & hardware environment
          </h1>
          <p className="text-xs text-slate-400 mt-0.5">
            Software-first architecture: all intelligence, execution, and safety gates run on this PC
          </p>
        </div>
      </div>

      {/* Software-First Philosophy Reassurance Card */}
      <div className="p-4 rounded-xl bg-[#11141A] border border-white/[0.04] flex items-start gap-3.5 shadow-sm">
        <div className="p-2 rounded-lg bg-[#43A077]/10 text-[#43A077] shrink-0 mt-0.5">
          <ShieldCheck className="w-4 h-4" />
        </div>
        <div className="space-y-1">
          <h2 className="text-xs font-semibold text-slate-100">
            Operational as standalone desktop software
          </h2>
          <p className="text-xs text-slate-400 leading-relaxed">
            All capabilities—including local model inference, deterministic file and OS tool execution, Roman Urdu voice understanding, and explicit on-screen safety gates—operate entirely on this PC without requiring an external hardware appliance.
          </p>
        </div>
      </div>

      {/* Primary Workstation Devices Grid */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-3.5 items-start">
        {/* 1. This PC */}
        <div className="p-4 rounded-xl bg-[#11141A] border border-white/[0.04] flex flex-col justify-between space-y-3">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2.5">
              <div className="p-2 rounded-lg bg-white/[0.04] text-[#3E9B9E]">
                <HardDrive className="w-4 h-4" />
              </div>
              <div>
                <h3 className="text-xs font-semibold text-slate-100">This PC (Host Workstation)</h3>
                <span className="text-[11px] text-slate-400">
                  {devices?.hostPc.name || 'Windows Workstation'} • Local Host
                </span>
              </div>
            </div>
            <span className="text-[10px] font-sans font-medium text-[#43A077] bg-[#43A077]/10 border border-[#43A077]/25 px-2 py-0.5 rounded-full">
              Connected
            </span>
          </div>

          <p className="text-xs text-slate-400 leading-relaxed">
            Hosts local LLM weights, deterministic tool runner, and encrypted memory storage.
          </p>
        </div>

        {/* 2. Microphone */}
        <div className="p-4 rounded-xl bg-[#11141A] border border-white/[0.04] flex flex-col justify-between space-y-3">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2.5">
              <div className="p-2 rounded-lg bg-white/[0.04] text-[#3E9B9E]">
                <Mic className="w-4 h-4" />
              </div>
              <div>
                <h3 className="text-xs font-semibold text-slate-100">Microphone</h3>
                <span className="text-[11px] text-slate-400 truncate max-w-[180px] block">
                  {devices?.microphone.name || 'System Default Microphone'}
                </span>
              </div>
            </div>
            <span className="text-[10px] font-sans font-medium text-[#43A077] bg-[#43A077]/10 border border-[#43A077]/25 px-2 py-0.5 rounded-full">
              Ready
            </span>
          </div>

          <p className="text-xs text-slate-400 leading-relaxed">
            Audio captured locally with hardware-safe software privacy mute and push-to-talk.
          </p>
        </div>

        {/* 3. Speakers */}
        <div className="p-4 rounded-xl bg-[#11141A] border border-white/[0.04] flex flex-col justify-between space-y-3">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2.5">
              <div className="p-2 rounded-lg bg-white/[0.04] text-[#3E9B9E]">
                <Volume2 className="w-4 h-4" />
              </div>
              <div>
                <h3 className="text-xs font-semibold text-slate-100">Speakers</h3>
                <span className="text-[11px] text-slate-400 truncate max-w-[180px] block">
                  {devices?.audioOutput.name || 'System Default Audio Out'}
                </span>
              </div>
            </div>
            <span className="text-[10px] font-sans font-medium text-[#43A077] bg-[#43A077]/10 border border-[#43A077]/25 px-2 py-0.5 rounded-full">
              Ready
            </span>
          </div>

          <p className="text-xs text-slate-400 leading-relaxed">
            Synthesizes spoken bilingual responses in English or Roman Urdu locally.
          </p>
        </div>

        {/* 4. A.U.R.A. Companion (Section 9 Truthfulness) */}
        <div className="p-4 rounded-xl bg-[#11141A] border border-white/[0.04] flex flex-col justify-between space-y-3">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2.5">
              <div className="p-2 rounded-lg bg-white/[0.04] text-slate-400">
                <Radio className="w-4 h-4" />
              </div>
              <div>
                <h3 className="text-xs font-semibold text-slate-100">A.U.R.A. Companion</h3>
                <span className="text-[11px] text-slate-400">Optional Desk Accessory</span>
              </div>
            </div>

            <div className="flex items-center gap-1.5">
              {isCompanionConnected && (
                <span className="text-[9px] font-mono tracking-wider text-[#D98938] bg-[#D98938]/10 border border-[#D98938]/30 px-1.5 py-0.5 rounded">
                  DEVELOPMENT SIMULATION
                </span>
              )}
              <span
                className={`text-[10px] font-sans px-2 py-0.5 rounded-full border ${
                  isCompanionConnected
                    ? 'text-[#43A077] bg-[#43A077]/10 border-[#43A077]/25 font-medium'
                    : 'text-slate-500 bg-white/[0.02] border-white/[0.06]'
                }`}
              >
                {isCompanionConnected ? 'Connected' : 'Not Connected'}
              </span>
            </div>
          </div>

          {/* Capabilities breakdown */}
          <div className="space-y-1 py-1 border-y border-white/[0.04] text-[11px] text-slate-300">
            <div className="flex items-center justify-between">
              <span className="text-slate-400">Fingerprint authorization:</span>
              <span className={isCompanionConnected ? 'text-[#43A077]' : 'text-slate-500'}>
                {isCompanionConnected ? 'Ready (Simulated)' : 'On-screen fallback'}
              </span>
            </div>
            <div className="flex items-center justify-between">
              <span className="text-slate-400">Desk microphone:</span>
              <span className={isCompanionConnected ? 'text-[#43A077]' : 'text-slate-500'}>
                {isCompanionConnected ? 'Ready' : 'Workstation mic active'}
              </span>
            </div>
            <div className="flex items-center justify-between">
              <span className="text-slate-400">Companion display:</span>
              <span className={isCompanionConnected ? 'text-[#43A077]' : 'text-slate-500'}>
                {isCompanionConnected ? 'Ready' : 'Desktop UI only'}
              </span>
            </div>
          </div>

          <p className="text-xs text-slate-400">
            {isCompanionConnected
              ? 'Companion simulation active for developer testing. Standalone mode remains fully operational.'
              : 'Optional future hardware accessory. All core software features operate standalone on this PC.'}
          </p>

          <div className="pt-1 flex justify-end">
            <button
              onClick={handleToggleCompanion}
              disabled={isTogglingCompanion}
              className="text-xs text-slate-400 hover:text-slate-200 flex items-center gap-1.5 transition-colors font-sans cursor-pointer"
            >
              <Power className="w-3 h-3" />
              <span>{isCompanionConnected ? 'Disconnect Simulation' : 'Simulate Connected Companion'}</span>
            </button>
          </div>
        </div>
      </div>

      {/* Progressive Diagnostics Disclosure */}
      <div className="pt-2">
        <button
          onClick={() => setShowDiagnostics(!showDiagnostics)}
          className="text-[11px] font-mono text-slate-500 hover:text-slate-300 flex items-center gap-1 transition-colors"
        >
          {showDiagnostics ? <ChevronUp className="w-3 h-3" /> : <ChevronDown className="w-3 h-3" />}
          <span>{showDiagnostics ? 'Hide Workstation Telemetry' : 'Show Workstation Telemetry'}</span>
        </button>

        {showDiagnostics && health && (
          <div className="mt-2.5 p-4 rounded-2xl bg-slate-950 border border-slate-800 grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs font-mono text-slate-400 animate-fade-in">
            <div>
              <span className="text-[10px] text-slate-600 uppercase block">CPU Utilization</span>
              <p className="text-slate-200">{health.resources.cpuUsagePercent}%</p>
            </div>
            <div>
              <span className="text-[10px] text-slate-600 uppercase block">RAM Allocated</span>
              <p className="text-slate-200">{health.resources.ramUsedGb} GB / {health.resources.ramTotalGb} GB</p>
            </div>
            <div>
              <span className="text-[10px] text-slate-600 uppercase block">Filesystem Mode</span>
              <p className="text-teal-400">NTFS Local</p>
            </div>
            <div>
              <span className="text-[10px] text-slate-600 uppercase block">Inference Process</span>
              <p className="text-slate-200">{health.diagnostics.modelName}</p>
            </div>
          </div>
        )}
      </div>
    </div>
  );
};

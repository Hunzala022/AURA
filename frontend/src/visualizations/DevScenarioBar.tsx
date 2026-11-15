import React from 'react';
import { useBackend } from '@/adapters/backendContext';
import { useQueryClient } from '@tanstack/react-query';
import { useSettingsStore } from '@/store/settingsStore';
import { useUiStore } from '@/store/uiStore';
import { useAttentionStore } from '@/features/attention/attentionStore';
import {
  Wrench,
  AlertTriangle,
  Play,
  Mic,
  ShieldAlert,
  EyeOff,
} from 'lucide-react';

export const DevScenarioBar: React.FC = () => {
  const backend = useBackend();
  const queryClient = useQueryClient();
  const { mockScenarioToolbarVisible, setMockScenarioToolbarVisible } = useSettingsStore();
  const { addToast, setCurrentRoute } = useUiStore();
  const { addAttentionItem } = useAttentionStore();

  const [isExpanded, setIsExpanded] = React.useState(false);

  if (!mockScenarioToolbarVisible) return null;

  if (!isExpanded) {
    return (
      <div className="fixed bottom-3 right-3 z-40">
        <button
          onClick={() => setIsExpanded(true)}
          className="px-2.5 py-1 rounded-full text-[11px] font-mono text-slate-400 hover:text-slate-200 bg-[#0E1116]/90 hover:bg-[#161B22] border border-white/[0.08] shadow-lg backdrop-blur-md flex items-center gap-1.5 transition-colors cursor-pointer"
          title="Open Developer Mock Scenario Toolbar"
        >
          <Wrench className="w-3 h-3 text-slate-400" />
          <span>Dev ▾</span>
        </button>
      </div>
    );
  }

  const handleSimulateApproval = async () => {
    await backend.submit_task('Delete temporary audit cache and logs from drive');
    queryClient.invalidateQueries();
    addToast({
      type: 'attention',
      title: 'Mock Scenario: High-Risk Approval',
      message: 'Triggered deterministic approval request for DELETE_FILE.',
    });
  };

  const handleSimulateTask = async () => {
    await backend.submit_task('Organize Documents folder and categorize notes');
    queryClient.invalidateQueries();
    addToast({
      type: 'info',
      title: 'Mock Scenario: Multi-step Task',
      message: 'Triggered standard task progression flow.',
    });
  };

  const handleSimulateMicCycle = async () => {
    const current = await backend.get_voice_state();
    const states: any[] = ['MIC_READY', 'LISTENING', 'TRANSCRIBING', 'PROCESSING', 'SPEAKING', 'MIC_OFF'];
    const nextIdx = (states.indexOf(current.lifecycleState) + 1) % states.length;
    await backend.set_voice_state({ lifecycleState: states[nextIdx], isMuted: states[nextIdx] === 'MIC_OFF' });
    queryClient.invalidateQueries({ queryKey: ['voice-state'] });
  };

  const handleSimulateSecurityAlert = () => {
    addAttentionItem({
      type: 'SECURITY_WARNING',
      priority: 'critical',
      title: 'Protected Directory Access Blocked',
      message: 'Deterministic Python policy blocked attempt to access C:\\Windows\\System32.',
      actionLabel: 'View Audit Log',
      targetRoute: 'activity',
      isDismissible: true,
    });
    addToast({
      type: 'critical',
      title: 'Security Warning',
      message: 'Hard safety policy triggered block.',
    });
  };

  return (
    <div
      role="region"
      aria-label="Developer Mock Scenario Toolbar"
      className="sticky bottom-0 z-40 bg-[#0B0D11]/95 border-t border-white/[0.08] px-4 py-1.5 backdrop-blur-md flex items-center justify-between text-xs select-none"
    >
      <div className="flex items-center gap-2">
        <span className="px-2 py-0.5 rounded text-[10px] font-mono tracking-wider text-slate-400 bg-white/[0.04] border border-white/[0.07] flex items-center gap-1">
          <Wrench className="w-2.5 h-2.5 text-slate-400" />
          DEV SUITE
        </span>
        <span className="text-[11px] text-slate-500 hidden md:inline">
          Mock Scenarios & Diagnostics:
        </span>
      </div>

      <div className="flex items-center gap-1.5 overflow-x-auto">
        <button
          onClick={() => setCurrentRoute('experiments')}
          className="px-2.5 py-1 rounded-md text-[11px] font-medium text-slate-300 hover:text-slate-100 bg-white/[0.03] hover:bg-white/[0.07] border border-white/[0.06] flex items-center gap-1.5 transition-colors cursor-pointer"
        >
          <span>UI-11 Directions</span>
        </button>

        <button
          onClick={handleSimulateApproval}
          className="px-2.5 py-1 rounded-md text-[11px] font-medium text-slate-300 hover:text-slate-100 bg-white/[0.03] hover:bg-white/[0.07] border border-white/[0.06] flex items-center gap-1.5 transition-colors cursor-pointer"
        >
          <AlertTriangle className="w-3 h-3 text-[#D98938]" />
          <span>Mock Approval</span>
        </button>

        <button
          onClick={handleSimulateTask}
          className="px-2.5 py-1 rounded-md text-[11px] font-medium text-slate-300 hover:text-slate-100 bg-white/[0.03] hover:bg-white/[0.07] border border-white/[0.06] flex items-center gap-1.5 transition-colors cursor-pointer"
        >
          <Play className="w-3 h-3 text-[#45A6B3]" />
          <span>Mock Task Flow</span>
        </button>

        <button
          onClick={handleSimulateMicCycle}
          className="px-2.5 py-1 rounded-md text-[11px] font-medium text-slate-300 hover:text-slate-100 bg-white/[0.03] hover:bg-white/[0.07] border border-white/[0.06] flex items-center gap-1.5 transition-colors cursor-pointer"
        >
          <Mic className="w-3 h-3 text-slate-400" />
          <span>Cycle Mic</span>
        </button>

        <button
          onClick={handleSimulateSecurityAlert}
          className="px-2.5 py-1 rounded-md text-[11px] font-medium text-slate-300 hover:text-slate-100 bg-white/[0.03] hover:bg-white/[0.07] border border-white/[0.06] flex items-center gap-1.5 transition-colors cursor-pointer"
        >
          <ShieldAlert className="w-3 h-3 text-[#C04D4A]" />
          <span>Security Alert</span>
        </button>

        <button
          onClick={() => setIsExpanded(false)}
          title="Collapse dev toolbar"
          className="px-2 py-1 rounded text-slate-400 hover:text-slate-200 text-[11px] font-mono cursor-pointer transition-colors"
        >
          Collapse ▴
        </button>

        <button
          onClick={() => setMockScenarioToolbarVisible(false)}
          title="Hide dev toolbar completely (re-enable in Settings -> Advanced)"
          className="p-1 rounded text-slate-500 hover:text-slate-300 ml-1 cursor-pointer transition-colors"
        >
          <EyeOff className="w-3.5 h-3.5" />
        </button>
      </div>
    </div>
  );
};

import React from 'react';
import { Card } from '@/components/primitives/Card/Card';
import { Badge } from '@/components/primitives/Badge/Badge';
import { SpecialistAgentSettings } from '@/types/settings';
import {
  Compass,
  FolderOpen,
  Globe,
  BookOpen,
  Send,
  Cpu,
} from 'lucide-react';

interface SpecialistAgentsSectionProps {
  specialists: SpecialistAgentSettings | undefined;
  onUpdate: (partial: Partial<SpecialistAgentSettings>) => void;
}

export const SpecialistAgentsSection: React.FC<SpecialistAgentsSectionProps> = ({
  specialists,
  onUpdate,
}) => {
  const current = specialists || {
    supervisorEnabled: true,
    fileOsEnabled: true,
    browserEnabled: true,
    researchEnabled: true,
    communicationEnabled: true,
  };

  const agents = [
    {
      id: 'supervisorEnabled' as keyof SpecialistAgentSettings,
      name: 'Supervisor Agent',
      role: 'Orchestration & Verification',
      color: 'text-accent-primary',
      borderColor: 'border-accent-primary/40',
      bgColor: 'bg-accent-primary/10',
      icon: <Compass className="w-5 h-5 text-accent-primary" />,
      desc: 'Decomposes complex requests into deterministic steps, enforces state transitions, and verifies execution outcomes.',
      tools: ['plan_task', 'verify_outcome', 'recover_step'],
      canDisable: false, // Supervisor cannot be disabled
    },
    {
      id: 'fileOsEnabled' as keyof SpecialistAgentSettings,
      name: 'File & OS Specialist',
      role: 'Filesystem & Process Execution',
      color: 'text-agent-file',
      borderColor: 'border-agent-file/40',
      bgColor: 'bg-agent-file/10',
      icon: <FolderOpen className="w-5 h-5 text-agent-file" />,
      desc: 'Executes verified NTFS file operations, lists directories, inspects local paths, and safely moves/deletes files with approval.',
      tools: ['list_directory', 'read_file', 'write_file', 'delete_file'],
      canDisable: true,
    },
    {
      id: 'browserEnabled' as keyof SpecialistAgentSettings,
      name: 'Browser Specialist',
      role: 'Headless Web Automation',
      color: 'text-agent-browser',
      borderColor: 'border-agent-browser/40',
      bgColor: 'bg-agent-browser/10',
      icon: <Globe className="w-5 h-5 text-agent-browser" />,
      desc: 'Opens any app or site in the user browser (WhatsApp, Facebook, YouTube, or any URL), switches tabs, and fills/clicks pages with human-like curved pointer movement under human review.',
      tools: ['open_url', 'open_browser', 'focus_browser_tab', 'browser_click', 'browser_fill', 'navigate_and_read'],
      canDisable: true,
    },
    {
      id: 'researchEnabled' as keyof SpecialistAgentSettings,
      name: 'Research Specialist',
      role: 'Document & Knowledge Extraction',
      color: 'text-agent-research',
      borderColor: 'border-agent-research/40',
      bgColor: 'bg-agent-research/10',
      icon: <BookOpen className="w-5 h-5 text-agent-research" />,
      desc: 'Runs web research across Reddit, GitHub, Hugging Face, X and general sources with per-source icons, plus local PDF/Markdown extraction and multi-source synthesis.',
      tools: ['research_web', 'fetch_source', 'read_document', 'synthesize_summary', 'extract_tables'],
      canDisable: true,
    },
    {
      id: 'communicationEnabled' as keyof SpecialistAgentSettings,
      name: 'Communication Specialist',
      role: 'Desktop & Messaging Dispatch',
      color: 'text-agent-comm',
      borderColor: 'border-agent-comm/40',
      bgColor: 'bg-agent-comm/10',
      icon: <Send className="w-5 h-5 text-agent-comm" />,
      desc: 'Prepares messaging drafts, schedules reminders, and sends desktop push notifications with explicit parameter confirmation.',
      tools: ['compose_draft', 'send_message', 'notify_desktop'],
      canDisable: true,
    },
  ];

  return (
    <Card variant="raised" className="flex flex-col gap-5 p-5">
      <div>
        <div className="flex items-center gap-2">
          <Cpu className="w-5 h-5 text-accent-primary" />
          <h2 className="text-base font-bold text-text-primary">
            Logical Specialist Agents Architecture
          </h2>
        </div>
        <p className="text-xs text-text-muted mt-0.5">
          Specialized personas running under one shared local intelligence with deterministic tool boundaries
        </p>
      </div>

      <div className="space-y-3.5 text-xs">
        {agents.map((agent) => {
          const isEnabled = Boolean(current[agent.id]);
          return (
            <div
              key={agent.id}
              className={`p-4 rounded-xl border transition-all ${
                isEnabled
                  ? 'bg-surface-raised border-border-subtle hover:border-border-medium'
                  : 'bg-surface-sunken/60 border-border-subtle/50 opacity-60'
              }`}
            >
              <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
                <div className="flex items-start gap-3">
                  <div className={`p-2.5 rounded-xl border ${agent.bgColor} ${agent.borderColor} shrink-0 mt-0.5`}>
                    {agent.icon}
                  </div>
                  <div>
                    <div className="flex items-center gap-2 flex-wrap">
                      <h3 className="font-bold text-text-primary text-sm">{agent.name}</h3>
                      <Badge variant="default" size="sm">
                        {agent.role}
                      </Badge>
                      {!agent.canDisable && (
                        <span className="text-[10px] font-mono text-status-success bg-surface-sunken px-2 py-0.5 rounded border border-border-subtle">
                          CORE SUPERVISOR
                        </span>
                      )}
                    </div>
                    <p className="text-text-muted text-[11px] leading-relaxed mt-1">
                      {agent.desc}
                    </p>
                  </div>
                </div>

                <div className="flex items-center gap-2 shrink-0">
                  {agent.canDisable ? (
                    <label className="relative inline-flex items-center cursor-pointer">
                      <input
                        type="checkbox"
                        checked={isEnabled}
                        onChange={(e) => onUpdate({ [agent.id]: e.target.checked })}
                        className="sr-only peer"
                      />
                      <div className="w-9 h-5 bg-surface-sunken peer-focus:outline-none rounded-full peer peer-checked:after:translate-x-full peer-checked:after:border-white after:content-[''] after:absolute after:top-[2px] after:left-[2px] after:bg-white after:border-border-subtle after:border after:rounded-full after:h-4 after:w-4 after:transition-all peer-checked:bg-accent-primary border border-border-subtle" />
                    </label>
                  ) : (
                    <Badge variant="success" size="sm">MANDATORY</Badge>
                  )}
                </div>
              </div>

              {/* Tools row */}
              <div className="mt-3 pt-2.5 border-t border-border-subtle flex items-center justify-between gap-2 flex-wrap font-mono text-[10px]">
                <div className="flex items-center gap-1.5 flex-wrap">
                  <span className="text-text-muted uppercase">Bound Tools:</span>
                  {agent.tools.map((tool) => (
                    <span
                      key={tool}
                      className="px-2 py-0.5 rounded bg-surface-sunken border border-border-subtle text-text-secondary"
                    >
                      {tool}
                    </span>
                  ))}
                </div>
                <span className="text-text-muted">Deterministic Execution Only</span>
              </div>
            </div>
          );
        })}
      </div>
    </Card>
  );
};

import React from 'react';
import { Card } from '@/components/primitives/Card/Card';
import { Badge } from '@/components/primitives/Badge/Badge';
import {
  Sparkles,
  FolderOpen,
  BookOpen,
  Cpu,
  Send,
  ArrowRight,
  ShieldCheck,
} from 'lucide-react';

interface EmptyChatStateProps {
  onSelectPrompt: (prompt: string) => void;
}

export const EmptyChatState: React.FC<EmptyChatStateProps> = ({ onSelectPrompt }) => {
  const suggestions = [
    {
      category: 'File & OS Specialist',
      role: 'file_os',
      icon: <FolderOpen className="w-4 h-4 text-agent-file" />,
      language: 'Roman Urdu',
      langBadge: 'ROMAN URDU',
      prompt: 'Downloads folder check kro aur duplicate files identify krdo',
      desc: 'Inspects local NTFS filesystem safely under Python deterministic boundaries',
    },
    {
      category: 'Research Specialist',
      role: 'research',
      icon: <BookOpen className="w-4 h-4 text-agent-research" />,
      language: 'English',
      langBadge: 'ENGLISH',
      prompt: 'Summarize recent project files and technical notes',
      desc: 'Extracts markdown files and local notes into a synthesized summary',
    },
    {
      category: 'System Diagnostics',
      role: 'supervisor',
      icon: <Cpu className="w-4 h-4 text-accent-primary" />,
      language: 'English',
      langBadge: 'ENGLISH',
      prompt: 'Check local system health, VRAM utilization, and llama-server tok/s latency',
      desc: 'Queries the deterministic control plane for live hardware benchmarks',
    },
    {
      category: 'Communication Specialist',
      role: 'communication',
      icon: <Send className="w-4 h-4 text-agent-comm" />,
      language: 'Bilingual',
      langBadge: 'BILINGUAL',
      prompt: 'Draft an engineering standup update with Roman Urdu conversational tone',
      desc: 'Composes reviewable message drafts without automatic dispatch',
    },
  ];

  return (
    <div className="flex flex-col items-center justify-center py-6 px-4 max-w-2xl mx-auto text-center space-y-6 animate-fade-in">
      {/* Central Living Core Welcome */}
      <div className="space-y-2">
        <div className="w-12 h-12 rounded-2xl bg-accent-primary/10 border border-accent-primary/30 text-accent-primary flex items-center justify-center mx-auto shadow-sm">
          <Sparkles className="w-6 h-6 text-accent-primary" />
        </div>
        <h2 className="text-base font-bold text-text-primary tracking-tight">
          How can A.U.R.A. assist your workstation today?
        </h2>
        <p className="text-xs text-text-muted max-w-md mx-auto leading-relaxed">
          Ask questions, inspect files, or trigger multi-step deterministic agent workflows. Speaks both English and Roman Urdu.
        </p>
      </div>

      {/* Suggestion Cards Grid */}
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 w-full text-left">
        {suggestions.map((s, idx) => (
          <Card
            key={idx}
            variant="raised"
            onClick={() => onSelectPrompt(s.prompt)}
            className="p-3.5 border-border-subtle hover:border-accent-primary/60 hover:bg-surface-raised/80 cursor-pointer transition-all flex flex-col justify-between gap-2.5 group"
          >
            <div className="space-y-1.5">
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-1.5">
                  {s.icon}
                  <span className="text-[11px] font-semibold text-text-muted">
                    {s.category}
                  </span>
                </div>
                <Badge variant="default" size="sm">
                  {s.langBadge}
                </Badge>
              </div>

              <p className="text-xs font-semibold text-text-primary group-hover:text-accent-primary transition-colors leading-snug">
                "{s.prompt}"
              </p>
            </div>

            <div className="flex items-center justify-between text-[10px] text-text-muted pt-1 border-t border-border-subtle/60">
              <span className="truncate max-w-[180px]">{s.desc}</span>
              <ArrowRight className="w-3.5 h-3.5 text-text-muted group-hover:text-accent-primary group-hover:translate-x-0.5 transition-all shrink-0" />
            </div>
          </Card>
        ))}
      </div>

      {/* Local AI & Security Assurance Footer */}
      <div className="flex items-center gap-2 text-[11px] text-text-muted bg-surface-sunken px-3.5 py-1.5 rounded-full border border-border-subtle">
        <ShieldCheck className="w-3.5 h-3.5 text-status-success shrink-0" />
        <span>Local AI Inference • Zero Cloud Telemetry • Human Approval for High-Risk Actions</span>
      </div>
    </div>
  );
};

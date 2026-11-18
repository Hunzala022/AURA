import React, { useState } from 'react';
import { clsx } from 'clsx';
import { SpecialistRole, TaskStep } from '@/types/task';
import { Badge } from '@/components/primitives/Badge/Badge';
import {
  FolderOpen,
  Globe,
  BookOpen,
  MessageSquare,
  ShieldAlert,
  Terminal,
  Activity,
  CheckCircle2,
  Lock,
  Copy,
  Check,
  Sparkles,
} from 'lucide-react';

export interface ExecutionLocusProps {
  activeRole: SpecialistRole;
  activeStep?: TaskStep;
  targetResource?: string;
  isNetworkPermitted?: boolean;
  className?: string;
}

export const ExecutionLocus: React.FC<ExecutionLocusProps> = ({
  activeRole,
  activeStep,
  targetResource = 'Local NTFS Filesystem (Sandboxed)',
  isNetworkPermitted = false,
  className,
}) => {
  const [copied, setCopied] = useState(false);

  const roleMetadata: Record<
    SpecialistRole,
    { label: string; icon: React.ReactNode; colorClass: string; borderClass: string; glowClass: string }
  > = {
    core: {
      label: 'A.U.R.A.',
      icon: <Sparkles className="w-3.5 h-3.5 text-[#3E9B9E]" />,
      colorClass: 'text-[#3E9B9E]',
      borderClass: 'border-[#3E9B9E]/40',
      glowClass: 'shadow-[0_0_16px_rgba(62,155,158,0.2)]',
    },
    file_os: {
      label: 'File & OS Specialist',
      icon: <FolderOpen className="w-3.5 h-3.5 text-agent-file" />,
      colorClass: 'text-agent-file',
      borderClass: 'border-agent-file/40',
      glowClass: 'shadow-[0_0_16px_rgba(6,182,212,0.2)]',
    },
    browser: {
      label: 'Browser Specialist',
      icon: <Globe className="w-3.5 h-3.5 text-agent-browser" />,
      colorClass: 'text-agent-browser',
      borderClass: 'border-agent-browser/40',
      glowClass: 'shadow-[0_0_16px_rgba(59,130,246,0.2)]',
    },
    research: {
      label: 'Research Specialist',
      icon: <BookOpen className="w-3.5 h-3.5 text-agent-research" />,
      colorClass: 'text-agent-research',
      borderClass: 'border-agent-research/40',
      glowClass: 'shadow-[0_0_16px_rgba(139,92,246,0.2)]',
    },
    communication: {
      label: 'Communication Specialist',
      icon: <MessageSquare className="w-3.5 h-3.5 text-agent-comm" />,
      colorClass: 'text-agent-comm',
      borderClass: 'border-agent-comm/40',
      glowClass: 'shadow-[0_0_16px_rgba(236,72,153,0.2)]',
    },
    supervisor: {
      label: 'Security Supervisor',
      icon: <ShieldAlert className="w-3.5 h-3.5 text-agent-supervisor" />,
      colorClass: 'text-agent-supervisor',
      borderClass: 'border-agent-supervisor/40',
      glowClass: 'shadow-[0_0_16px_rgba(234,179,8,0.2)]',
    },
  };

  const role = roleMetadata[activeRole] || roleMetadata.core;

  const handleCopyPath = () => {
    if (targetResource) {
      navigator.clipboard?.writeText(targetResource);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    }
  };

  return (
    <div
      role="region"
      aria-label="Active Execution Locus"
      className={clsx(
        'w-full p-3.5 rounded-xl border bg-surface-sunken/90 backdrop-blur-xs flex flex-col gap-2.5 transition-all shadow-inner',
        role.borderClass,
        role.glowClass,
        className
      )}
    >
      {/* Header Banner */}
      <div className="flex items-center justify-between border-b border-border-subtle pb-2">
        <div className="flex items-center gap-2">
          <span className="p-1.5 rounded-lg bg-surface-raised border border-border-subtle shrink-0">
            {role.icon}
          </span>
          <div className="flex flex-col">
            <span className="text-[10px] font-mono text-text-muted uppercase tracking-wider">
              WHAT A.U.R.A. IS TOUCHING RIGHT NOW
            </span>
            <span className="text-xs font-bold text-text-primary">
              {role.label}
            </span>
          </div>
        </div>

        <div className="flex items-center gap-1.5">
          <Badge variant={isNetworkPermitted ? 'warning' : 'success'} size="sm">
            {isNetworkPermitted ? 'NETWORK TOOL' : 'LOCAL HOST ONLY'}
          </Badge>
        </div>
      </div>

      {/* Target Resource Coordinates with Interactive Copy */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 text-xs bg-surface-base/80 p-2.5 rounded-lg border border-border-subtle font-mono">
        <div className="flex items-center gap-2 truncate">
          <Terminal className="w-3.5 h-3.5 text-text-muted shrink-0" />
          <span className="text-text-muted">Target:</span>
          <span className="text-text-primary font-semibold truncate" title={targetResource}>
            {targetResource}
          </span>
          <button
            type="button"
            onClick={handleCopyPath}
            className="p-1 rounded hover:bg-surface-sunken text-text-muted hover:text-text-primary cursor-pointer transition-colors shrink-0"
            title="Copy target path to clipboard"
            aria-label="Copy path"
          >
            {copied ? (
              <Check className="w-3 h-3 text-status-success" />
            ) : (
              <Copy className="w-3 h-3" />
            )}
          </button>
        </div>

        <div className="flex items-center gap-2 shrink-0">
          <Lock className="w-3 h-3 text-status-success" />
          <span className="text-[10px] text-text-muted">Python Sandbox: Enforced</span>
        </div>
      </div>

      {/* Active In-flight Tool Details with Step Verification Indicator */}
      {activeStep && (
        <div className="flex items-center justify-between text-xs text-text-secondary pt-0.5 px-1">
          <div className="flex items-center gap-2">
            {activeStep.status === 'running' ? (
              <Activity className="w-3.5 h-3.5 text-accent-primary animate-spin shrink-0" />
            ) : (
              <CheckCircle2 className="w-3.5 h-3.5 text-status-success shrink-0" />
            )}
            <span className="text-text-primary font-medium">
              Step {activeStep.stepNumber}: {activeStep.description}
            </span>
          </div>

          <span className="text-[11px] font-mono text-text-muted bg-surface-raised px-2 py-0.5 rounded border border-border-subtle shrink-0">
            Tool: {activeStep.toolName}
          </span>
        </div>
      )}
    </div>
  );
};

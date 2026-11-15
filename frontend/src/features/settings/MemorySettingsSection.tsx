import React from 'react';
import { Card } from '@/components/primitives/Card/Card';
import { Button } from '@/components/primitives/Button/Button';
import { Badge } from '@/components/primitives/Badge/Badge';
import { MemorySettings } from '@/types/settings';
import { useUiStore } from '@/store/uiStore';
import { Brain, Database, ShieldCheck, ExternalLink, Calendar } from 'lucide-react';

interface MemorySettingsSectionProps {
  memory: MemorySettings | undefined;
  onUpdate: (partial: Partial<MemorySettings>) => void;
}

export const MemorySettingsSection: React.FC<MemorySettingsSectionProps> = ({
  memory,
  onUpdate,
}) => {
  const { setCurrentRoute } = useUiStore();

  if (!memory) return null;

  return (
    <Card variant="raised" className="flex flex-col gap-5 p-5">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <div className="flex items-center gap-2">
            <Brain className="w-5 h-5 text-accent-primary" />
            <h2 className="text-base font-bold text-text-primary">
              Memory & Knowledge Storage Policies
            </h2>
          </div>
          <p className="text-xs text-text-muted mt-0.5">
            Encrypted local database configuration, automatic pruning, and context retention boundaries
          </p>
        </div>

        <Button
          variant="secondary"
          size="sm"
          onClick={() => setCurrentRoute('memory')}
          className="text-xs"
        >
          <ExternalLink className="w-3.5 h-3.5 mr-1.5" />
          <span>Open Memory Manager</span>
        </Button>
      </div>

      <div className="space-y-4 text-xs">
        {/* Enable Memory Storage */}
        <div className="p-3.5 rounded-xl bg-surface-sunken border border-border-subtle flex items-center justify-between">
          <div className="flex items-start gap-3">
            <Database className="w-4 h-4 text-accent-primary mt-0.5 shrink-0" />
            <div>
              <p className="font-semibold text-text-primary">Retain Knowledge Across Conversations</p>
              <p className="text-text-muted mt-0.5">
                Save verified user preferences, workspace paths, and domain facts to local encrypted SQLite storage.
              </p>
            </div>
          </div>
          <label className="relative inline-flex items-center cursor-pointer">
            <input
              type="checkbox"
              checked={memory.memoryEnabled}
              onChange={(e) => onUpdate({ memoryEnabled: e.target.checked })}
              className="sr-only peer"
            />
            <div className="w-9 h-5 bg-surface-raised peer-focus:outline-none rounded-full peer peer-checked:after:translate-x-full peer-checked:after:border-white after:content-[''] after:absolute after:top-[2px] after:left-[2px] after:bg-white after:border-border-subtle after:border after:rounded-full after:h-4 after:w-4 after:transition-all peer-checked:bg-accent-primary border border-border-subtle" />
          </label>
        </div>

        {/* Learn User Preferences Automatically */}
        <div className="p-3.5 rounded-xl bg-surface-sunken border border-border-subtle flex items-center justify-between">
          <div className="flex items-start gap-3">
            <Brain className="w-4 h-4 text-agent-comm mt-0.5 shrink-0" />
            <div>
              <p className="font-semibold text-text-primary">Learn Workflow Preferences Automatically</p>
              <p className="text-text-muted mt-0.5">
                Automatically extract preferred working directories, tone, and language patterns from verified interactions.
              </p>
            </div>
          </div>
          <label className="relative inline-flex items-center cursor-pointer">
            <input
              type="checkbox"
              checked={memory.learnUserPreferences}
              onChange={(e) => onUpdate({ learnUserPreferences: e.target.checked })}
              className="sr-only peer"
            />
            <div className="w-9 h-5 bg-surface-raised peer-focus:outline-none rounded-full peer peer-checked:after:translate-x-full peer-checked:after:border-white after:content-[''] after:absolute after:top-[2px] after:left-[2px] after:bg-white after:border-border-subtle after:border after:rounded-full after:h-4 after:w-4 after:transition-all peer-checked:bg-accent-primary border border-border-subtle" />
          </label>
        </div>

        {/* Auto-Pruning Window */}
        <div className="p-3.5 rounded-xl bg-surface-sunken border border-border-subtle space-y-2">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2">
              <Calendar className="w-4 h-4 text-text-muted" />
              <span className="font-semibold text-text-primary">
                Auto-Prune Inactive Context Records
              </span>
            </div>
            <span className="font-mono text-xs font-bold text-accent-primary">
              {memory.autoPruneDays > 0 ? `${memory.autoPruneDays} Days` : 'Disabled (Keep Forever)'}
            </span>
          </div>
          <p className="text-[11px] text-text-muted">
            Automatically purge low-confidence context memories that have not been referenced in active tasks.
          </p>
          <div className="flex items-center gap-2 pt-1 font-mono text-xs">
            {[30, 60, 90, 180, 0].map((days) => (
              <Button
                key={days}
                size="sm"
                variant={memory.autoPruneDays === days ? 'primary' : 'secondary'}
                onClick={() => onUpdate({ autoPruneDays: days })}
              >
                {days === 0 ? 'Never' : `${days}d`}
              </Button>
            ))}
          </div>
        </div>

        {/* Local Storage Path & Encryption Indicator */}
        <div className="p-3.5 rounded-xl bg-surface-raised border border-border-subtle space-y-2">
          <div className="flex items-center justify-between">
            <span className="font-semibold text-text-primary">Encrypted Database Location</span>
            <Badge variant="success" size="sm">AES-256 ENCRYPTED</Badge>
          </div>
          <p className="font-mono text-[11px] text-text-secondary bg-surface-sunken p-2 rounded border border-border-subtle truncate">
            C:\Users\SBT\AppData\Local\AURA\storage\memory_vault.db
          </p>
          <div className="flex items-center gap-2 text-text-muted text-[11px]">
            <ShieldCheck className="w-3.5 h-3.5 text-status-success" />
            <span>Encrypted with local machine hardware-bound key (Windows DPAPI).</span>
          </div>
        </div>
      </div>
    </Card>
  );
};

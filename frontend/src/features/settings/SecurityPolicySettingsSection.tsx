import React, { useState } from 'react';
import { clsx } from 'clsx';
import { Card } from '@/components/primitives/Card/Card';
import { Button } from '@/components/primitives/Button/Button';
import { Badge } from '@/components/primitives/Badge/Badge';
import { PrivacySecuritySettings, PermissionSettings } from '@/types/settings';
import {
  ShieldCheck,
  Lock,
  FolderLock,
  Plus,
  Trash2,
  Globe,
  MessageSquare,
} from 'lucide-react';

interface SecurityPolicySettingsSectionProps {
  privacy: PrivacySecuritySettings | undefined;
  permissions: PermissionSettings | undefined;
  onUpdatePrivacy: (partial: Partial<PrivacySecuritySettings>) => void;
  onUpdatePermissions: (partial: Partial<PermissionSettings>) => void;
}

export const SecurityPolicySettingsSection: React.FC<SecurityPolicySettingsSectionProps> = ({
  privacy,
  permissions,
  onUpdatePrivacy,
  onUpdatePermissions,
}) => {
  const [newFolderInput, setNewFolderInput] = useState('');

  if (!privacy || !permissions) return null;

  const handleAddFolder = () => {
    if (!newFolderInput.trim()) return;
    const current = permissions.allowedFolders || [];
    if (!current.includes(newFolderInput.trim())) {
      onUpdatePermissions({
        allowedFolders: [...current, newFolderInput.trim()],
      });
    }
    setNewFolderInput('');
  };

  const handleRemoveFolder = (folder: string) => {
    const current = permissions.allowedFolders || [];
    onUpdatePermissions({
      allowedFolders: current.filter((f) => f !== folder),
    });
  };

  return (
    <Card variant="raised" className="flex flex-col gap-5 p-5">
      <div>
        <h2 className="text-base font-bold text-text-primary">
          Security, Risk Policies & Execution Boundaries
        </h2>
        <p className="text-xs text-text-muted mt-0.5">
          Deterministic authority gates, disk access boundaries, and non-negotiable risk safeguards
        </p>
      </div>

      <div className="space-y-5 text-xs">
        {/* Core Non-Negotiable Gate: High-Risk Human Review */}
        <div className="p-4 rounded-xl bg-status-warning/10 border border-status-warning/30 space-y-2">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2">
              <ShieldCheck className="w-5 h-5 text-status-warning" />
              <span className="font-bold text-text-primary text-xs">
                Mandatory Human Authorization for High-Risk Actions
              </span>
            </div>
            <Badge variant="warning" size="sm">NON-NEGOTIABLE POLICY</Badge>
          </div>
          <p className="text-text-secondary text-[11px] leading-relaxed">
            A.U.R.A.'s deterministic security architecture requires explicit user review for all destructive file operations, system configuration mutations, or external communications. The local LLM proposes actions, but execution authority rests solely with the deterministic Python control plane.
          </p>
          <div className="flex items-center gap-2 pt-1 font-mono text-[10px] text-text-muted">
            <Lock className="w-3 h-3 text-status-warning" />
            <span>Cannot be disabled by user or AI prompt injection.</span>
          </div>
        </div>

        {/* Prevent Remote Telemetry */}
        <div className="p-3.5 rounded-xl bg-surface-sunken border border-border-subtle flex items-center justify-between">
          <div className="flex items-start gap-3">
            <Lock className="w-4 h-4 text-status-success mt-0.5 shrink-0" />
            <div>
              <p className="font-semibold text-text-primary">Zero Remote Cloud Telemetry</p>
              <p className="text-text-muted mt-0.5">
                A.U.R.A. contains no analytics tracking, no crash reporting beacons, and no external data collectors.
              </p>
            </div>
          </div>
          <Badge variant="success" size="sm">PERMANENTLY ENFORCED</Badge>
        </div>

        {/* Block Protected System Folders */}
        <div className="p-3.5 rounded-xl bg-surface-sunken border border-border-subtle flex items-center justify-between">
          <div className="flex items-start gap-3">
            <FolderLock className="w-4 h-4 text-status-danger mt-0.5 shrink-0" />
            <div>
              <p className="font-semibold text-text-primary">Protect Critical Windows System Folders</p>
              <p className="text-text-muted mt-0.5">
                Strictly prohibits tool writes or deletions targeting <code className="text-[10px]">C:\Windows</code>, <code className="text-[10px]">Program Files</code>, or System Registries.
              </p>
            </div>
          </div>
          <Badge variant="blocked" size="sm">HARDWARE SANDBOXED</Badge>
        </div>

        {/* Allowed Workspace Folders */}
        <div className="space-y-3 pt-3 border-t border-border-subtle">
          <div className="flex items-center justify-between">
            <div>
              <p className="font-semibold text-text-primary text-xs">Authorized Local Workspaces</p>
              <p className="text-text-muted text-[11px] mt-0.5">
                Only directories listed below may be read or modified by A.U.R.A.'s File & OS specialist.
              </p>
            </div>
            <span className="font-mono text-[11px] text-text-muted">
              {permissions.allowedFolders?.length || 0} Path(s)
            </span>
          </div>

          <div className="space-y-1.5 font-mono text-[11px]">
            {permissions.allowedFolders?.map((folder) => (
              <div
                key={folder}
                className="p-2.5 rounded-lg bg-surface-sunken border border-border-subtle flex items-center justify-between group"
              >
                <span className="text-text-primary truncate">{folder}</span>
                <button
                  type="button"
                  onClick={() => handleRemoveFolder(folder)}
                  className="p-1 rounded text-text-muted hover:text-status-danger hover:bg-surface-raised cursor-pointer transition-colors"
                  title="Revoke Folder Permission"
                >
                  <Trash2 className="w-3.5 h-3.5" />
                </button>
              </div>
            ))}
          </div>

          <div className="flex items-center gap-2 pt-1">
            <input
              type="text"
              placeholder="e.g. D:\Projects or C:\Users\User\Code"
              value={newFolderInput}
              onChange={(e) => setNewFolderInput(e.target.value)}
              onKeyDown={(e) => e.key === 'Enter' && handleAddFolder()}
              className="flex-1 px-3 py-1.5 font-mono text-xs rounded-lg bg-surface-sunken border border-border-subtle text-text-primary focus:outline-none focus:border-accent-primary"
            />
            <Button
              size="sm"
              variant="secondary"
              onClick={handleAddFolder}
              disabled={!newFolderInput.trim()}
            >
              <Plus className="w-3.5 h-3.5 mr-1" />
              <span>Authorize Folder</span>
            </Button>
          </div>
        </div>

        {/* Browser & Communication Tool Permissions */}
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 pt-3 border-t border-border-subtle">
          {/* Browser tool toggle */}
          <div className="p-3.5 rounded-xl bg-surface-sunken border border-border-subtle flex flex-col justify-between gap-2">
            <div className="flex items-start gap-2.5">
              <Globe className="w-4 h-4 text-agent-browser shrink-0 mt-0.5" />
              <div>
                <p className="font-semibold text-text-primary">Browser Web Interaction</p>
                <p className="text-text-muted text-[11px] mt-0.5">
                  Allow headless chromium to click buttons and submit forms on external sites.
                </p>
              </div>
            </div>
            <div className="flex items-center justify-between pt-2 border-t border-border-subtle">
              <span className="text-[10px] font-mono text-text-muted">
                {permissions.browserAllowInteractions ? 'ENABLED (WITH APPROVAL)' : 'DISABLED'}
              </span>
              <label className="relative inline-flex items-center cursor-pointer">
                <input
                  type="checkbox"
                  checked={permissions.browserAllowInteractions}
                  onChange={(e) => onUpdatePermissions({ browserAllowInteractions: e.target.checked })}
                  className="sr-only peer"
                />
                <div className="w-9 h-5 bg-surface-raised peer-focus:outline-none rounded-full peer peer-checked:after:translate-x-full peer-checked:after:border-white after:content-[''] after:absolute after:top-[2px] after:left-[2px] after:bg-white after:border-border-subtle after:border after:rounded-full after:h-4 after:w-4 after:transition-all peer-checked:bg-accent-primary border border-border-subtle" />
              </label>
            </div>
          </div>

          {/* Communication draft-only toggle */}
          <div className="p-3.5 rounded-xl bg-surface-sunken border border-border-subtle flex flex-col justify-between gap-2">
            <div className="flex items-start gap-2.5">
              <MessageSquare className="w-4 h-4 text-agent-comm shrink-0 mt-0.5" />
              <div>
                <p className="font-semibold text-text-primary">Communication Draft-Only Mode</p>
                <p className="text-text-muted text-[11px] mt-0.5">
                  Prepare messages and alerts as reviewable drafts without automatic dispatch.
                </p>
              </div>
            </div>
            <div className="flex items-center justify-between pt-2 border-t border-border-subtle">
              <span className="text-[10px] font-mono text-text-muted">
                {permissions.communicationDraftOnly ? 'DRAFTS ONLY' : 'DIRECT SEND (WITH APPROVAL)'}
              </span>
              <label className="relative inline-flex items-center cursor-pointer">
                <input
                  type="checkbox"
                  checked={permissions.communicationDraftOnly}
                  onChange={(e) => onUpdatePermissions({ communicationDraftOnly: e.target.checked })}
                  className="sr-only peer"
                />
                <div className="w-9 h-5 bg-surface-raised peer-focus:outline-none rounded-full peer peer-checked:after:translate-x-full peer-checked:after:border-white after:content-[''] after:absolute after:top-[2px] after:left-[2px] after:bg-white after:border-border-subtle after:border after:rounded-full after:h-4 after:w-4 after:transition-all peer-checked:bg-accent-primary border border-border-subtle" />
              </label>
            </div>
          </div>
        </div>

        {/* Inactivity Auto-Lock */}
        <div className="pt-3 border-t border-border-subtle flex items-center justify-between">
          <div>
            <p className="font-semibold text-text-primary">Inactivity Security Lock</p>
            <p className="text-text-muted text-[11px] mt-0.5">
              Require identity re-verification after period of workstation inactivity.
            </p>
          </div>
          <div className="inline-flex p-1 rounded-lg bg-[#0B0D11] border border-white/[0.06] gap-1 font-mono text-xs">
            {[5, 15, 30, 60].map((mins) => {
              const isSelected = privacy.autoLockMinutes === mins;
              return (
                <button
                  key={mins}
                  type="button"
                  onClick={() => onUpdatePrivacy({ autoLockMinutes: mins })}
                  className={clsx(
                    'px-2.5 py-1 rounded-md text-xs font-medium transition-all cursor-pointer',
                    isSelected
                      ? 'bg-[#1C212B] text-slate-100 shadow-sm border border-white/[0.08]'
                      : 'text-slate-400 hover:text-slate-200 hover:bg-white/[0.02]'
                  )}
                >
                  {mins}m
                </button>
              );
            })}
          </div>
        </div>
      </div>
    </Card>
  );
};

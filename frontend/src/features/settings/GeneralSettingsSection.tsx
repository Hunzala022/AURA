import React from 'react';
import { Card } from '@/components/primitives/Card/Card';
import { GeneralSettings } from '@/types/settings';
import { Folder, Bell, Power, AlertTriangle, Monitor } from 'lucide-react';

interface GeneralSettingsSectionProps {
  settings: GeneralSettings | undefined;
  onUpdate: (partial: Partial<GeneralSettings>) => void;
}

export const GeneralSettingsSection: React.FC<GeneralSettingsSectionProps> = ({
  settings,
  onUpdate,
}) => {
  if (!settings) return null;

  return (
    <Card variant="raised" className="flex flex-col gap-5 p-5">
      <div>
        <h2 className="text-base font-bold text-text-primary">General Application Preferences</h2>
        <p className="text-xs text-text-muted mt-0.5">
          Startup behaviors, desktop notifications, and default workspace folder bindings
        </p>
      </div>

      <div className="space-y-4 text-xs">
        {/* Launch on Windows Startup */}
        <div className="p-3.5 rounded-xl bg-surface-sunken border border-border-subtle flex items-center justify-between">
          <div className="flex items-start gap-3">
            <Power className="w-4 h-4 text-accent-primary mt-0.5 shrink-0" />
            <div>
              <p className="font-semibold text-text-primary">Launch on Windows Startup</p>
              <p className="text-text-muted mt-0.5">
                Automatically start A.U.R.A. in the background when logging into Windows.
              </p>
            </div>
          </div>
          <label className="relative inline-flex items-center cursor-pointer">
            <input
              type="checkbox"
              checked={settings.launchAtStartup}
              onChange={(e) => onUpdate({ launchAtStartup: e.target.checked })}
              className="sr-only peer"
            />
            <div className="w-9 h-5 bg-surface-raised peer-focus:outline-none rounded-full peer peer-checked:after:translate-x-full peer-checked:after:border-white after:content-[''] after:absolute after:top-[2px] after:left-[2px] after:bg-white after:border-border-subtle after:border after:rounded-full after:h-4 after:w-4 after:transition-all peer-checked:bg-accent-primary border border-border-subtle" />
          </label>
        </div>

        {/* Start Minimized to Tray */}
        <div className="p-3.5 rounded-xl bg-surface-sunken border border-border-subtle flex items-center justify-between">
          <div className="flex items-start gap-3">
            <Monitor className="w-4 h-4 text-accent-primary mt-0.5 shrink-0" />
            <div>
              <p className="font-semibold text-text-primary">Start Minimized to System Tray</p>
              <p className="text-text-muted mt-0.5">
                Launch directly into the Windows taskbar notification area without showing the main window.
              </p>
            </div>
          </div>
          <label className="relative inline-flex items-center cursor-pointer">
            <input
              type="checkbox"
              checked={settings.startMinimized}
              onChange={(e) => onUpdate({ startMinimized: e.target.checked })}
              className="sr-only peer"
            />
            <div className="w-9 h-5 bg-surface-raised peer-focus:outline-none rounded-full peer peer-checked:after:translate-x-full peer-checked:after:border-white after:content-[''] after:absolute after:top-[2px] after:left-[2px] after:bg-white after:border-border-subtle after:border after:rounded-full after:h-4 after:w-4 after:transition-all peer-checked:bg-accent-primary border border-border-subtle" />
          </label>
        </div>

        {/* Desktop Notifications */}
        <div className="p-3.5 rounded-xl bg-surface-sunken border border-border-subtle flex items-center justify-between">
          <div className="flex items-start gap-3">
            <Bell className="w-4 h-4 text-status-info mt-0.5 shrink-0" />
            <div>
              <p className="font-semibold text-text-primary">Desktop System Notifications</p>
              <p className="text-text-muted mt-0.5">
                Deliver native Windows toasts when long-running tasks complete or high-risk approvals are requested.
              </p>
            </div>
          </div>
          <label className="relative inline-flex items-center cursor-pointer">
            <input
              type="checkbox"
              checked={settings.desktopNotifications}
              onChange={(e) => onUpdate({ desktopNotifications: e.target.checked })}
              className="sr-only peer"
            />
            <div className="w-9 h-5 bg-surface-raised peer-focus:outline-none rounded-full peer peer-checked:after:translate-x-full peer-checked:after:border-white after:content-[''] after:absolute after:top-[2px] after:left-[2px] after:bg-white after:border-border-subtle after:border after:rounded-full after:h-4 after:w-4 after:transition-all peer-checked:bg-accent-primary border border-border-subtle" />
          </label>
        </div>

        {/* Warn Before Closing Active Task */}
        <div className="p-3.5 rounded-xl bg-surface-sunken border border-border-subtle flex items-center justify-between">
          <div className="flex items-start gap-3">
            <AlertTriangle className="w-4 h-4 text-status-warning mt-0.5 shrink-0" />
            <div>
              <p className="font-semibold text-text-primary">Warn Before Closing While Tasks Are In-Flight</p>
              <p className="text-text-muted mt-0.5">
                Display safety confirmation if closing the desktop window while atomic tool steps are running.
              </p>
            </div>
          </div>
          <label className="relative inline-flex items-center cursor-pointer">
            <input
              type="checkbox"
              checked={settings.warnBeforeClosingActiveTask}
              onChange={(e) => onUpdate({ warnBeforeClosingActiveTask: e.target.checked })}
              className="sr-only peer"
            />
            <div className="w-9 h-5 bg-surface-raised peer-focus:outline-none rounded-full peer peer-checked:after:translate-x-full peer-checked:after:border-white after:content-[''] after:absolute after:top-[2px] after:left-[2px] after:bg-white after:border-border-subtle after:border after:rounded-full after:h-4 after:w-4 after:transition-all peer-checked:bg-accent-primary border border-border-subtle" />
          </label>
        </div>

        {/* Default Workspace Folder */}
        <div className="p-3.5 rounded-xl bg-surface-sunken border border-border-subtle space-y-2">
          <div className="flex items-center gap-2">
            <Folder className="w-4 h-4 text-accent-primary" />
            <label htmlFor="default-workspace-path" className="font-semibold text-text-primary">
              Default Project Working Directory
            </label>
          </div>
          <p className="text-text-muted text-[11px]">
            Primary directory where A.U.R.A. scopes local file operations and project context.
          </p>
          <div className="flex items-center gap-2">
            <input
              id="default-workspace-path"
              type="text"
              value={settings.defaultWorkspaceFolder}
              onChange={(e) => onUpdate({ defaultWorkspaceFolder: e.target.value })}
              className="flex-1 px-3 py-1.5 font-mono text-xs rounded-lg bg-surface-raised border border-border-subtle text-text-primary focus:outline-none focus:border-accent-primary"
            />
          </div>
        </div>
      </div>
    </Card>
  );
};

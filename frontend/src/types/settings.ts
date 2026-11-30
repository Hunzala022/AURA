/**
 * A.U.R.A. Settings & Configuration Model
 * User-facing preferences cleanly decoupled from internal Python config
 */

import { LanguageMode, VoicePersona } from './voice';

export type ExperienceMode = 'aura_command' | 'aura_companion' | 'aura_focus';
export type ThemeMode = 'dark' | 'light' | 'system';
export type UiDensity = 'comfortable' | 'compact';

export interface GeneralSettings {
  launchAtStartup: boolean;
  startMinimized: boolean;
  desktopNotifications: boolean;
  warnBeforeClosingActiveTask: boolean;
  defaultWorkspaceFolder: string;
}

export interface VoiceLanguageSettings {
  languageMode: LanguageMode;
  persona: VoicePersona;
  speechOutputEnabled: boolean;
  inputDeviceId: string;
  outputDeviceId: string;
  pushToTalkKey: string;
  speechRate: 'natural' | 'faster' | 'slower';
  wakeWordEnabled?: boolean;
  aecEnabled?: boolean;
  bargeInEnabled?: boolean;
  proactiveCompanionEnabled?: boolean;
  proactiveScreenContextConsent?: boolean;
}

export interface PrivacySecuritySettings {
  localAiProcessingConfirmed: boolean;
  encryptedMemoryEnabled: boolean;
  autoLockMinutes: number;
  preventAllTelemetry: boolean; // Always true
  requireApprovalForHighRisk: boolean; // Non-negotiable true
}

export interface PermissionSettings {
  allowedFolders: string[];
  blockProtectedSystemFolders: boolean; // Always true
  browserAllowPageRead: boolean;
  browserAllowInteractions: boolean;
  communicationDraftOnly: boolean;
  systemAllowAppLaunch: boolean;
}

export interface MemorySettings {
  memoryEnabled: boolean;
  learnUserPreferences: boolean;
  autoPruneDays: number;
}

export interface AppearanceSettings {
  theme: ThemeMode;
  density: UiDensity;
  reducedMotion: 'auto' | 'reduce' | 'no-preference';
  experienceMode: ExperienceMode;
  fontSizeScale: number; // 1.0 = 100%
}

export interface AdvancedSettings {
  developerDiagnosticsVisible: boolean;
  mockScenarioToolbarVisible: boolean;
  logLevel: 'INFO' | 'DEBUG' | 'WARN' | 'ERROR';
}

export interface SpecialistAgentSettings {
  supervisorEnabled: boolean;
  fileOsEnabled: boolean;
  browserEnabled: boolean;
  researchEnabled: boolean;
  communicationEnabled: boolean;
}

export interface NetworkSandboxingSettings {
  airgapEnforced: boolean;
  outboundWhitelistedToolsOnly: boolean;
  proxyMode: 'direct' | 'system';
  ollamaHost: string;
}

export interface AuraSettings {
  general: GeneralSettings;
  voice: VoiceLanguageSettings;
  privacy: PrivacySecuritySettings;
  permissions: PermissionSettings;
  specialists?: SpecialistAgentSettings;
  memory: MemorySettings;
  network?: NetworkSandboxingSettings;
  appearance: AppearanceSettings;
  advanced: AdvancedSettings;
}

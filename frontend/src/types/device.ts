/**
 * A.U.R.A. Device & Hardware Domain Model
 * Software-first architecture with optional hardware companion integration
 */

export type CompanionConnectionStatus =
  | 'NOT_CONNECTED'
  | 'CONNECTING'
  | 'CONNECTED'
  | 'DISCONNECTED'
  | 'ERROR';

export interface CompanionHardwareFeatures {
  fingerprintSensor: 'READY' | 'AUTHORIZING' | 'UNAVAILABLE';
  deskMicrophone: 'READY' | 'MUTED' | 'UNAVAILABLE';
  statusDisplay: 'READY' | 'STANDBY' | 'UNAVAILABLE';
  batteryPercent?: number;
  firmwareVersion?: string;
}

export interface DeviceInfo {
  id: string;
  name: string;
  type: 'host_pc' | 'microphone' | 'speaker' | 'companion';
  isConnected: boolean;
  statusText: string;
  details?: Record<string, string>;
}

export interface DevicesState {
  hostPc: DeviceInfo;
  microphone: DeviceInfo;
  audioOutput: DeviceInfo;
  companionStatus: CompanionConnectionStatus;
  companionDetails?: CompanionHardwareFeatures;
  isSoftwareOnlyMode: boolean; // Always true if companion is NOT_CONNECTED
}

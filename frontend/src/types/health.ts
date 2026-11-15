/**
 * A.U.R.A. System Health & Performance Model
 * Progressive disclosure from simple status to deep hardware metrics
 */

export type ServiceReadiness = 'READY' | 'BUSY' | 'DEGRADED' | 'OFFLINE';

export interface SubsystemHealth {
  aiCore: ServiceReadiness;
  voice: ServiceReadiness;
  memory: ServiceReadiness;
  browser: ServiceReadiness;
  security: ServiceReadiness;
  companion: 'NOT_CONNECTED' | 'READY' | 'DEGRADED';
}

export interface ResourceUtilization {
  cpuUsagePercent: number;
  ramUsedGb: number;
  ramTotalGb: number;
  gpuUsagePercent: number;
  vramUsedGb: number;
  vramTotalGb: number;
}

export interface AdvancedDiagnostics {
  modelName: string;
  quantization: string;
  backendRuntime: string;
  tokensPerSecond: number;
  timeToFirstTokenMs: number;
  speechToTextLatencyMs: number;
  textToSpeechLatencyMs: number;
  contextTokensUsed: number;
  contextTokensMax: number;
  uptimeSeconds: number;
}

export interface SystemHealth {
  overallStatus: 'HEALTHY' | 'BUSY' | 'ATTENTION_REQUIRED' | 'DEGRADED';
  subsystems: SubsystemHealth;
  resources: ResourceUtilization;
  diagnostics: AdvancedDiagnostics;
  lastChecked: string;
}

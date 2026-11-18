/**
 * A.U.R.A. Voice & Audio Domain Model
 * Strict disambiguation of microphone privacy and conversational language
 */

export type SpeechLifecycleState =
  | 'MIC_OFF'
  | 'MIC_READY'
  | 'LISTENING'
  | 'TRANSCRIBING'
  | 'PROCESSING'
  | 'SPEAKING'
  | 'IDLE';

export type LanguageMode = 'auto' | 'en' | 'roman_urdu';

export type VoicePersona = 'female' | 'male';

export interface AudioDevice {
  id: string;
  name: string;
  isDefault: boolean;
  type: 'input' | 'output';
}

export interface VoiceState {
  lifecycleState: SpeechLifecycleState;
  isMuted: boolean;
  activeLanguage: LanguageMode;
  detectedLanguage?: 'en' | 'roman_urdu';
  persona: VoicePersona;
  speechOutputEnabled: boolean;
  inputDevice: AudioDevice;
  outputDevice: AudioDevice;
  volume: number; // 0 to 100
  pushToTalkKey?: string;
  currentTranscriptSnippet?: string;
}

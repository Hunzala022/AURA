import React from 'react';
import { Card } from '@/components/primitives/Card/Card';
import { Badge } from '@/components/primitives/Badge/Badge';
import { DeviceInfo } from '@/types/device';
import { VoiceState } from '@/types/voice';
import { Mic, Speaker, Volume2, Shield } from 'lucide-react';

interface AudioPeripheralsCardProps {
  microphone: DeviceInfo | undefined;
  audioOutput: DeviceInfo | undefined;
  voiceState: VoiceState | undefined;
}

export const AudioPeripheralsCard: React.FC<AudioPeripheralsCardProps> = ({
  microphone,
  audioOutput,
  voiceState,
}) => {
  return (
    <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
      {/* Microphone Input Card */}
      <Card variant="raised" className="p-4 border-border-subtle flex flex-col gap-3">
        <div className="flex items-center justify-between">
          <div className="p-2.5 rounded-lg bg-surface-sunken text-status-info border border-border-subtle">
            <Mic className="w-5 h-5" />
          </div>
          <Badge variant="success" size="sm">INPUT READY</Badge>
        </div>

        <div>
          <h2 className="text-sm font-bold text-text-primary">
            {microphone?.name || 'Integrated Studio Microphone'}
          </h2>
          <p className="text-xs text-text-muted mt-0.5">
            Local voice transcription audio stream
          </p>
        </div>

        <div className="pt-2 border-t border-border-subtle space-y-2 text-xs">
          <div className="flex items-center justify-between">
            <span className="text-text-muted">Privacy State</span>
            <span className="font-mono text-text-primary">
              {voiceState?.isMuted ? 'Muted (Master Off)' : 'Active / Ready'}
            </span>
          </div>

          <div className="flex items-center justify-between">
            <span className="text-text-muted">Sample Format</span>
            <span className="font-mono text-text-primary">48 kHz • 24-bit PCM</span>
          </div>

          <div className="flex items-center justify-between">
            <span className="text-text-muted flex items-center gap-1.5">
              <Shield className="w-3.5 h-3.5 text-status-success" />
              <span>Speech-to-Text Pipeline</span>
            </span>
            <span className="font-mono text-status-success font-medium">Local Whisper.cpp</span>
          </div>

          <div className="flex items-center justify-between">
            <span className="text-text-muted">Push-to-Talk Shortcut</span>
            <span className="font-mono text-xs bg-surface-sunken px-2 py-0.5 rounded border border-border-subtle text-text-primary">
              {voiceState?.pushToTalkKey || 'Space'}
            </span>
          </div>
        </div>
      </Card>

      {/* Audio Output / Speaker Card */}
      <Card variant="raised" className="p-4 border-border-subtle flex flex-col gap-3">
        <div className="flex items-center justify-between">
          <div className="p-2.5 rounded-lg bg-surface-sunken text-agent-comm border border-border-subtle">
            <Speaker className="w-5 h-5" />
          </div>
          <Badge variant="success" size="sm">OUTPUT READY</Badge>
        </div>

        <div>
          <h2 className="text-sm font-bold text-text-primary">
            {audioOutput?.name || 'HD Audio Speakers'}
          </h2>
          <p className="text-xs text-text-muted mt-0.5">
            Voice synthesis & verbal feedback playback
          </p>
        </div>

        <div className="pt-2 border-t border-border-subtle space-y-2 text-xs">
          <div className="flex items-center justify-between">
            <span className="text-text-muted">Speech Persona</span>
            <span className="font-mono text-text-primary capitalize">
              {voiceState?.persona || 'Female'} Persona
            </span>
          </div>

          <div className="flex items-center justify-between">
            <span className="text-text-muted">Synthesis Engine</span>
            <span className="font-mono text-text-primary">Kokoro Neural TTS + Piper/SAPI fallback</span>
          </div>

          <div className="flex items-center justify-between">
            <span className="text-text-muted flex items-center gap-1.5">
              <Volume2 className="w-3.5 h-3.5 text-accent-primary" />
              <span>TTS Synthesis Latency</span>
            </span>
            <span className="font-mono text-status-info font-medium">~180-220 ms</span>
          </div>

          <div className="flex items-center justify-between">
            <span className="text-text-muted">Verbal Feedback</span>
            <span className="font-mono text-text-primary">
              {voiceState?.speechOutputEnabled ? 'Enabled' : 'Disabled'}
            </span>
          </div>
        </div>
      </Card>
    </div>
  );
};

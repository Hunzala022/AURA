import React, { useEffect, useRef } from 'react';
import { clsx } from 'clsx';
import { SpecialistRole } from '@/types/task';
import { useReducedMotion } from '@/design-system/useReducedMotion';
import {
  FolderOpen,
  Globe,
  BookOpen,
  MessageSquare,
  Shield,
  Lock,
  Sparkles,
} from 'lucide-react';

export type UnifiedPresenceState =
  | 'IDLE'
  | 'LISTENING'
  | 'TRANSCRIBING'
  | 'PLANNING'
  | 'EXECUTING'
  | 'WAITING_FOR_APPROVAL'
  | 'VERIFYING'
  | 'SPEAKING'
  | 'COMPLETED'
  | 'FAILED'
  | 'PAUSED';

export interface AuraLivingPresenceProps {
  state?: UnifiedPresenceState;
  activeSpecialist?: SpecialistRole | null;
  amplitude?: number; // 0.0 to 1.0 (microphone / speech amplitude)
  waveBars?: number[]; // [0.0 to 1.0] 5-band frequency equalizer values
  className?: string;
  onClick?: () => void;
  interactive?: boolean;
}

export const AuraLivingPresence: React.FC<AuraLivingPresenceProps> = ({
  state = 'IDLE',
  activeSpecialist = null,
  amplitude = 0.5,
  waveBars,
  className,
  onClick,
}) => {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const containerRef = useRef<HTMLDivElement | null>(null);
  const prefersReducedMotion = useReducedMotion();
  const amplitudeRef = useRef(amplitude);

  useEffect(() => {
    amplitudeRef.current = amplitude;
  }, [amplitude]);

  // Specialist metadata
  const specialistConfig: Record<
    SpecialistRole,
    { label: string; roleName: string; icon: React.ReactNode; color: string }
  > = {
    core: {
      label: 'A.U.R.A.',
      roleName: 'Core Neural Orchestrator',
      icon: <Sparkles className="w-3.5 h-3.5" />,
      color: '#3E9B9E',
    },
    file_os: {
      label: 'File & OS Specialist',
      roleName: 'Local Filesystem & Process Controller',
      icon: <FolderOpen className="w-3.5 h-3.5" />,
      color: '#45A6B3', // Mineral Cyan
    },
    browser: {
      label: 'Browser Specialist',
      roleName: 'Deterministic Web Navigator',
      icon: <Globe className="w-3.5 h-3.5" />,
      color: '#5B8AC4', // Slate Sapphire
    },
    research: {
      label: 'Research Specialist',
      roleName: 'Local Neural Synthesis',
      icon: <BookOpen className="w-3.5 h-3.5" />,
      color: '#8A7DB8', // Wisteria Plum
    },
    communication: {
      label: 'Communication Specialist',
      roleName: 'External Dispatch & Messaging',
      icon: <MessageSquare className="w-3.5 h-3.5" />,
      color: '#B66D8E', // Dusty Rose
    },
    supervisor: {
      label: 'Supervisor Specialist',
      roleName: 'Safety Policy & Verification Auditor',
      icon: <Shield className="w-3.5 h-3.5" />,
      color: '#C9944A', // Muted Topaz
    },
  };

  // State presentation copy (Section 8 Truthful Wording)
  const stateMeta: Record<
    UnifiedPresenceState,
    { title: string; subtitle: string; color: string; badge: string }
  > = {
    IDLE: {
      title: 'A.U.R.A. Ready',
      subtitle: 'Local intelligence standby. Ready when you are.',
      color: '#3E9B9E',
      badge: 'STANDBY',
    },
    LISTENING: {
      title: 'Listening...',
      subtitle: 'Receiving voice audio locally on this workstation.',
      color: '#54A8B0',
      badge: 'LISTENING',
    },
    TRANSCRIBING: {
      title: 'Structuring Speech',
      subtitle: 'Converting audio patterns into structured instruction.',
      color: '#54A8B0',
      badge: 'TRANSCRIBING',
    },
    PLANNING: {
      title: 'Synthesizing Plan',
      subtitle: 'Determining execution path and required specialist roles.',
      color: '#8A7DB8',
      badge: 'PLANNING',
    },
    EXECUTING: {
      title: 'Executing Action',
      subtitle: activeSpecialist
        ? `${specialistConfig[activeSpecialist].label} active on workstation.`
        : 'Action in flight on workstation.',
      color: '#45A6B3',
      badge: 'EXECUTING',
    },
    WAITING_FOR_APPROVAL: {
      title: 'Authorization Required',
      subtitle: 'Destructive action interrupted. Waiting for your decision.',
      color: '#D98938',
      badge: 'SAFETY GATE',
    },
    VERIFYING: {
      title: 'Verifying Result',
      subtitle: 'Checking the result of the completed action.',
      color: '#43A077',
      badge: 'VERIFYING',
    },
    SPEAKING: {
      title: 'Responding',
      subtitle: 'Synthesizing spoken audio output locally.',
      color: '#3E9B9E',
      badge: 'SPEAKING',
    },
    COMPLETED: {
      title: 'Action Verified',
      subtitle: 'All required steps completed and the result was verified.',
      color: '#43A077',
      badge: 'VERIFIED',
    },
    FAILED: {
      title: 'Execution Interrupted',
      subtitle: 'The result could not be verified. No further steps were executed.',
      color: '#C04D4A',
      badge: 'INTERRUPTED',
    },
    PAUSED: {
      title: 'Task Paused',
      subtitle: 'Task suspended by user. Resumable at any time.',
      color: '#D98938',
      badge: 'PAUSED',
    },
  };

  const currentMeta = stateMeta[state] || stateMeta.IDLE;

  // Canvas animation loop
  useEffect(() => {
    let animId: number;
    let t = 0;
    let smoothAmp = amplitudeRef.current ?? 0.5;

    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    // Handle high DPI
    const dpr = window.devicePixelRatio || 1;
    const width = 480;
    const height = 240;
    canvas.width = width * dpr;
    canvas.height = height * dpr;
    ctx.scale(dpr, dpr);

    const render = () => {
      if (!prefersReducedMotion) {
        t += 0.018;
      } else {
        t = 1.0; // Static iconic snapshot for reduced motion
      }

      // Smooth amplitude tracking
      const targetAmp = amplitudeRef.current ?? 0.5;
      smoothAmp += (targetAmp - smoothAmp) * 0.14;
      const currentAmp = prefersReducedMotion ? 0.5 : smoothAmp;

      ctx.clearRect(0, 0, width, height);

      const hasRightLocus = state === 'EXECUTING' || state === 'WAITING_FOR_APPROVAL' || state === 'VERIFYING';
      const centerX = hasRightLocus ? width * 0.42 : width * 0.50;
      const centerY = height * 0.5;

      // Iconic Base Radii (Refined proportions, 20% cleaner geometry)
      const baseRadiusX = 80;
      const baseRadiusY = 52;

      // Brand Color System (RGB values for canvas alpha blending)
      let mainColor = '62, 155, 158'; // Nordic Mineral Cyan #3E9B9E
      let glowColor = '62, 155, 158';

      if (state === 'LISTENING' || state === 'TRANSCRIBING') {
        mainColor = '84, 168, 176'; // Mineral Teal #54A8B0
        glowColor = '84, 168, 176';
      } else if (state === 'PLANNING') {
        mainColor = '138, 125, 184'; // Muted Wisteria Plum #8A7DB8
        glowColor = '138, 125, 184';
      } else if (state === 'WAITING_FOR_APPROVAL' || state === 'PAUSED') {
        mainColor = '217, 137, 56'; // Rich Honey Ochre #D98938
        glowColor = '217, 137, 56';
      } else if (state === 'COMPLETED' || state === 'VERIFYING') {
        mainColor = '67, 160, 119'; // Eucalyptus Jade #43A077
        glowColor = '67, 160, 119';
      } else if (state === 'FAILED') {
        mainColor = '192, 77, 74'; // Terracotta Oxide #C04D4A
        glowColor = '192, 77, 74';
      } else if (state === 'EXECUTING') {
        mainColor = '69, 166, 179'; // Mineral Cyan #45A6B3
        glowColor = '69, 166, 179';
      }

      // 1. Subtle atmospheric core presence with dynamic vocal luminescence
      const glowAlpha = (state === 'LISTENING' || state === 'SPEAKING')
        ? 0.06 + currentAmp * 0.08
        : 0.07;
      const glowScale = (state === 'LISTENING' || state === 'SPEAKING')
        ? 1.15 + currentAmp * 0.28
        : 1.15;

      const radialGlow = ctx.createRadialGradient(
        centerX,
        centerY,
        4,
        centerX,
        centerY,
        baseRadiusX * glowScale
      );
      radialGlow.addColorStop(0, `rgba(${glowColor}, ${glowAlpha})`);
      radialGlow.addColorStop(1, `rgba(${glowColor}, 0)`);
      ctx.fillStyle = radialGlow;
      ctx.fillRect(0, 0, width, height);

      // 2. INTERNAL HARMONIC STRANDS (4 clean structural passes)
      const numInternalPasses = 4;
      const internalAmpMod = (state === 'LISTENING' || state === 'SPEAKING')
        ? currentAmp * 6
        : 0;

      for (let i = 0; i < numInternalPasses; i++) {
        const iProg = (i / numInternalPasses) * Math.PI;
        const iWave = Math.sin(t * 0.8 + i * 0.6) * (4 + internalAmpMod);
        ctx.beginPath();
        const steps = 24;
        for (let st = 0; st <= steps; st++) {
          const ratio = (st / steps) * 2 - 1; // -1 to 1 across core
          const ix = centerX + ratio * (baseRadiusX * 0.65);
          const iy = centerY + Math.sin(ratio * Math.PI + t * 0.6 + iProg) * (baseRadiusY * 0.35 + iWave);
          if (st === 0) ctx.moveTo(ix, iy);
          else ctx.lineTo(ix, iy);
        }
        ctx.strokeStyle = `rgba(${mainColor}, ${0.055 + (state === 'LISTENING' || state === 'SPEAKING' ? currentAmp * 0.04 : 0)})`;
        ctx.lineWidth = 0.75 + (state === 'LISTENING' || state === 'SPEAKING' ? currentAmp * 0.35 : 0);
        ctx.stroke();
      }

      // Single harmonic inner anchor loop
      ctx.beginPath();
      for (let p = 0; p <= 24; p++) {
        const theta = (p / 24) * Math.PI * 2;
        const hrX = baseRadiusX * 0.42 + Math.sin(theta * 2 + t * 0.7) * 3;
        const hrY = baseRadiusY * 0.42 + Math.cos(theta * 2 - t * 0.5) * 2;
        const hx = centerX + Math.cos(theta) * hrX;
        const hy = centerY + Math.sin(theta) * hrY;
        if (p === 0) ctx.moveTo(hx, hy);
        else ctx.lineTo(hx, hy);
      }
      ctx.closePath();
      ctx.strokeStyle = `rgba(${mainColor}, 0.06)`;
      ctx.lineWidth = 0.75;
      ctx.stroke();

      // 3. ICONIC PRIMARY FILAMENT FIELD (14 clean strands - 3D volume depth)
      const numStrands = 14;

      for (let s = 0; s < numStrands; s++) {
        const isBackStrand = s < numStrands / 2;
        const strandOffset = (s / numStrands) * Math.PI * 2;
        const breath = Math.sin(t * 0.9 + s * 0.35) * 5;
        const deform = Math.cos(t * 0.7 + s * 0.4) * 6;

        ctx.beginPath();
        const numPoints = 32;

        for (let p = 0; p <= numPoints; p++) {
          const theta = (p / numPoints) * Math.PI * 2;

          let rX = baseRadiusX + breath;
          let rY = baseRadiusY + breath * 0.65;

          // Asymmetric filament curvature (subtle tension)
          const noise =
            Math.sin(theta * 3 + t * 0.8 + strandOffset) * 9 +
            Math.cos(theta * 2 - t * 0.5) * 6;

          // LISTENING: Inward acoustic intake + multi-frequency live wave ripples
          if (state === 'LISTENING') {
            const intake = 0.83 - currentAmp * 0.07; // Dynamic intake gathering
            rX *= intake;
            rY *= intake;
            // Multi-frequency harmonic resonance
            const harmonic1 = Math.sin(theta * 3 + t * 2.8) * (currentAmp * 14);
            const harmonic2 = Math.cos(theta * 5 - t * 4.2 + strandOffset) * (currentAmp * 8);
            const harmonic3 = Math.sin(theta * 7 + t * 1.6) * (currentAmp * 5);
            const ampPulse = harmonic1 + harmonic2 + harmonic3;
            rX += ampPulse;
            rY += ampPulse * 0.8;
          }

          // TRANSCRIBING: Organizing into ordered parallel horizontal waves
          if (state === 'TRANSCRIBING') {
            const waveY = Math.sin(theta * 4 + t * 2.2 + s * 0.4) * (6 + currentAmp * 4);
            rY = baseRadiusY * (0.4 + 0.6 * Math.abs(Math.sin(theta))) + waveY;
            rX *= 0.95;
          }

          // WAITING_FOR_APPROVAL: Restrained, held in place
          if (state === 'WAITING_FOR_APPROVAL') {
            rX *= 0.85;
            rY *= 0.85;
          }

          // SPEAKING: Outward vocal wave projection
          if (state === 'SPEAKING') {
            const waveSpeed = 4.0;
            const wave = Math.sin(t * waveSpeed - (s / numStrands) * 5.5) * (10 + currentAmp * 18);
            const lateralHarmonic = Math.cos(theta * 4 + t * 2.6 + strandOffset) * (currentAmp * 9);
            rX += wave + lateralHarmonic;
            rY += (wave * 0.8) + lateralHarmonic * 0.6;
          }

          // FAILED: Asymmetric loss of coherence on right pole with smooth cubic Bézier fraying
          if (state === 'FAILED') {
            const isRightPole = Math.cos(theta) > 0.3;
            if (isRightPole) {
              const poleFactor = (Math.cos(theta) - 0.3) / 0.7; // 0 to 1
              const smoothEase = poleFactor * poleFactor * (3 - 2 * poleFactor); // cubic Hermite ease
              const strandDrift = Math.sin(theta * 2 + s * 0.8 + t * 0.4) * (8 + s * 0.5) * smoothEase;
              rX += strandDrift;
              rY += strandDrift * 0.35;
            }
          }

          const x = centerX + Math.cos(theta) * (rX + noise) + deform;
          const y = centerY + Math.sin(theta) * (rY + noise * 0.7);

          if (p === 0) {
            ctx.moveTo(x, y);
          } else {
            ctx.lineTo(x, y);
          }
        }

        ctx.closePath();
        // Front / Back depth differentiation with live voice luminance elevation
        const ampAlphaBoost = (state === 'LISTENING' || state === 'SPEAKING')
          ? currentAmp * 0.16
          : 0;
        const ampWidthBoost = (state === 'LISTENING' || state === 'SPEAKING')
          ? currentAmp * 0.5
          : 0;

        if (isBackStrand) {
          ctx.strokeStyle = `rgba(${mainColor}, ${0.10 + (s % 3) * 0.04 + ampAlphaBoost * 0.5})`;
          ctx.lineWidth = 0.75 + ampWidthBoost * 0.4;
        } else {
          ctx.strokeStyle = `rgba(${mainColor}, ${0.28 + (s % 3) * 0.10 + ampAlphaBoost})`;
          ctx.lineWidth = 1.35 + ampWidthBoost;
        }
        ctx.stroke();
      }

      // 4. PLANNING: Architectural constellation with curved geodesic arcs
      if (state === 'PLANNING') {
        const nodes = [
          { x: centerX - 36, y: centerY - 14 },
          { x: centerX, y: centerY - 26 },
          { x: centerX + 36, y: centerY - 10 },
          { x: centerX + 22, y: centerY + 22 },
          { x: centerX - 24, y: centerY + 18 },
        ];

        // Soft geodesic arcs connecting constellation
        ctx.beginPath();
        for (let i = 0; i < nodes.length; i++) {
          const next = nodes[(i + 1) % nodes.length];
          const midX = (nodes[i].x + next.x) / 2;
          const midY = (nodes[i].y + next.y) / 2 + (prefersReducedMotion ? 0 : Math.sin(t * 1.5 + i) * 6);
          ctx.moveTo(nodes[i].x, nodes[i].y);
          ctx.quadraticCurveTo(midX, midY, next.x, next.y);
        }
        // Cross-core synthesis arc
        ctx.moveTo(nodes[0].x, nodes[0].y);
        ctx.quadraticCurveTo(centerX, centerY - 6, nodes[2].x, nodes[2].y);
        ctx.moveTo(nodes[4].x, nodes[4].y);
        ctx.quadraticCurveTo(centerX, centerY + 8, nodes[3].x, nodes[3].y);
        ctx.strokeStyle = 'rgba(138, 125, 184, 0.35)';
        ctx.lineWidth = 1.0;
        ctx.stroke();

        // Luminous nodes with soft plum glow
        nodes.forEach((n, idx) => {
          const nodePulse = prefersReducedMotion ? 0 : Math.sin(t * 2 + idx * 1.2) * 0.8;
          ctx.beginPath();
          ctx.arc(n.x, n.y, 4 + nodePulse, 0, Math.PI * 2);
          ctx.fillStyle = 'rgba(138, 125, 184, 0.25)';
          ctx.fill();

          ctx.beginPath();
          ctx.arc(n.x, n.y, 2 + nodePulse * 0.5, 0, Math.PI * 2);
          ctx.fillStyle = '#EDEDF2';
          ctx.fill();
        });
      }

      // 5. EXECUTING: Unmistakable horizontal trajectory vector to specialist locus
      if (state === 'EXECUTING') {
        const startX = centerX + baseRadiusX - 8;
        const startY = centerY;
        const endX = width - 85;
        const endY = centerY;

        // Trajectory line
        ctx.beginPath();
        ctx.moveTo(startX, startY);
        ctx.lineTo(endX, endY);
        ctx.strokeStyle = 'rgba(69, 166, 179, 0.65)';
        ctx.lineWidth = 1.5;
        ctx.stroke();

        // High-speed travel pulse
        if (!prefersReducedMotion) {
          const pulsePos = (t * 1.8) % 1;
          const pX = startX + (endX - startX) * pulsePos;
          ctx.beginPath();
          ctx.arc(pX, endY, 2.5, 0, Math.PI * 2);
          ctx.fillStyle = '#EDEDF2';
          ctx.fill();
        }
      }

      // 6. WAITING_FOR_APPROVAL: Halted trajectory + Honey-Ochre Barrier Plane
      if (state === 'WAITING_FOR_APPROVAL') {
        const gateX = centerX + baseRadiusX + 16;

        // Stopped vector
        ctx.beginPath();
        ctx.moveTo(centerX + 20, centerY);
        ctx.lineTo(gateX, centerY);
        ctx.strokeStyle = 'rgba(217, 137, 56, 0.4)';
        ctx.lineWidth = 1.5;
        ctx.stroke();

        // Clean Vertical / Curved Amber Barrier Plane
        ctx.beginPath();
        ctx.moveTo(gateX, centerY - 40);
        ctx.quadraticCurveTo(gateX + 10, centerY, gateX, centerY + 40);
        ctx.strokeStyle = '#D98938';
        ctx.lineWidth = 2.5;
        ctx.stroke();

        // Barrier node
        ctx.beginPath();
        ctx.arc(gateX + 5, centerY, 3, 0, Math.PI * 2);
        ctx.fillStyle = '#D98938';
        ctx.fill();
      }

      // 7. VERIFYING: Smooth return trajectory arc
      if (state === 'VERIFYING') {
        const startX = width - 85;
        const endX = centerX;
        const arcY = centerY - 38;

        ctx.beginPath();
        ctx.moveTo(startX, centerY);
        ctx.quadraticCurveTo(width * 0.62, arcY, endX, centerY);
        ctx.strokeStyle = 'rgba(67, 160, 119, 0.75)';
        ctx.lineWidth = 1.75;
        ctx.stroke();

        if (!prefersReducedMotion) {
          const returnPos = ((t * 1.5) % 1);
          const p = returnPos;
          const curX = (1 - p) * (1 - p) * startX + 2 * (1 - p) * p * (width * 0.62) + p * p * endX;
          const curY = (1 - p) * (1 - p) * centerY + 2 * (1 - p) * p * arcY + p * p * centerY;

          ctx.beginPath();
          ctx.arc(curX, curY, 3, 0, Math.PI * 2);
          ctx.fillStyle = '#EDEDF2';
          ctx.fill();
        }
      }

      // 8. COMPLETED: Coherent soft eucalyptus closure
      if (state === 'COMPLETED') {
        const pulse = prefersReducedMotion ? 0.7 : (Math.sin(t * 2.5) + 1) * 0.5;
        const grad = ctx.createRadialGradient(
          centerX,
          centerY,
          8,
          centerX,
          centerY,
          baseRadiusX + 16
        );
        grad.addColorStop(0, `rgba(237, 237, 242, ${0.25 * pulse})`);
        grad.addColorStop(0.5, `rgba(67, 160, 119, ${0.12 * pulse})`);
        grad.addColorStop(1, 'rgba(0, 0, 0, 0)');

        ctx.beginPath();
        ctx.arc(centerX, centerY, baseRadiusX + 16, 0, Math.PI * 2);
        ctx.fillStyle = grad;
        ctx.fill();
      }

      // 9. FAILED: Restrained broken trace across core with discontinuity gap
      if (state === 'FAILED') {
        ctx.strokeStyle = 'rgba(192, 77, 74, 0.42)';
        ctx.lineWidth = 1.2;
        // Segment 1: centerX - 22 to centerX - 4
        ctx.beginPath();
        ctx.moveTo(centerX - 22, centerY - 4);
        ctx.quadraticCurveTo(centerX - 13, centerY - 1, centerX - 4, centerY + 2);
        ctx.stroke();

        // Discontinuity gap: centerX - 4 to centerX + 6 (10px unrendered gap)

        // Segment 2: centerX + 6 to centerX + 26
        ctx.beginPath();
        ctx.moveTo(centerX + 6, centerY - 3);
        ctx.quadraticCurveTo(centerX + 16, centerY - 1, centerX + 26, centerY + 4);
        ctx.stroke();
      }

      if (!prefersReducedMotion) {
        animId = requestAnimationFrame(render);
      }
    };

    render();

    return () => {
      if (animId) cancelAnimationFrame(animId);
    };
  }, [state, activeSpecialist, prefersReducedMotion]);

  const activeSpecData = activeSpecialist ? specialistConfig[activeSpecialist] : null;

  return (
    <div
      ref={containerRef}
      onClick={onClick}
      data-testid="living-presence"
      data-state={state}
      className={clsx(
        'relative flex flex-col items-center justify-center p-4 select-none transition-all',
        className
      )}
      role="region"
      aria-label={`A.U.R.A. Living Presence: ${currentMeta.title}`}
    >
      {/* Visual Canvas Container */}
      <div className="relative w-full max-w-[500px] h-[220px] flex items-center justify-center">
        {/* Canvas is ALWAYS the hero visualization, including in reduced motion (static snapshot) */}
        <canvas
          ref={canvasRef}
          className="w-full h-full block cursor-pointer"
          style={{ width: '480px', height: '220px' }}
        />

        {/* Contextual Specialist Locus: Organically attached locus capsule */}
        {(state === 'EXECUTING' || state === 'VERIFYING') && (
          <div
            className="absolute right-3 top-1/2 -translate-y-1/2 flex items-center gap-2 px-2.5 py-1 rounded-full bg-[#11141A]/95 border border-white/[0.08] shadow-md backdrop-blur-md animate-fade-in z-20"
            style={{
              borderColor: state === 'VERIFYING' ? '#43A07750' : (activeSpecData ? `${activeSpecData.color}40` : '#45A6B340'),
            }}
          >
            <div
              className="w-5 h-5 rounded-full flex items-center justify-center shrink-0"
              style={{
                backgroundColor: state === 'VERIFYING' ? '#43A07720' : (activeSpecData ? `${activeSpecData.color}15` : '#45A6B315'),
                color: state === 'VERIFYING' ? '#43A077' : (activeSpecData?.color ?? '#45A6B3'),
              }}
            >
              {state === 'VERIFYING' ? <Shield className="w-3.5 h-3.5" /> : (activeSpecData?.icon ?? <FolderOpen className="w-3.5 h-3.5" />)}
            </div>
            <span className="text-[11px] font-medium text-slate-200 pr-1 tracking-tight">
              {state === 'VERIFYING' ? 'Integrity Verification' : (activeSpecData?.label ?? 'File & OS Specialist')}
            </span>
          </div>
        )}

        {/* Honey-Ochre Gate Indicator when WAITING_FOR_APPROVAL */}
        {state === 'WAITING_FOR_APPROVAL' && (
          <div className="absolute right-4 top-1/2 -translate-y-1/2 flex items-center gap-1.5 px-3 py-1 rounded-full bg-[#171B23]/95 border border-[#D98938]/30 shadow-md text-[#D98938] text-[11px] font-medium animate-fade-in z-20">
            <Lock className="w-3 h-3 text-[#D98938]" />
            <span>Authorization Gate</span>
          </div>
        )}

        {/* Live Audio Reactive Spectrum Capsule */}
        {(state === 'LISTENING' || state === 'SPEAKING') && (
          <div className="absolute bottom-1.5 flex items-center gap-2 px-3 py-1 rounded-full bg-[#0E1117]/95 border border-white/[0.08] shadow-lg backdrop-blur-md animate-fade-in z-20">
            <span
              className={clsx(
                "w-1.5 h-1.5 rounded-full animate-pulse",
                state === 'LISTENING' ? "bg-[#54A8B0]" : "bg-[#43A077]"
              )}
            />
            {/* Equalizer Waveform Bars */}
            <div className="flex items-center gap-0.5 h-3 px-0.5" aria-hidden="true">
              {(waveBars && waveBars.length === 5 ? waveBars : [0.35, 0.65, 0.9, 0.6, 0.4]).map((barHeight, idx) => (
                <span
                  key={idx}
                  className={clsx(
                    "w-0.5 rounded-full transition-all duration-75",
                    state === 'LISTENING' ? "bg-[#54A8B0]" : "bg-[#43A077]"
                  )}
                  style={{
                    height: `${Math.max(3, Math.round(barHeight * 12))}px`,
                    opacity: 0.5 + barHeight * 0.5,
                  }}
                />
              ))}
            </div>
            <span
              className={clsx(
                "text-[10px] font-mono tracking-wider uppercase",
                state === 'LISTENING' ? "text-[#54A8B0]" : "text-[#43A077]"
              )}
            >
              {state === 'LISTENING' ? 'Live Mic Ingest' : 'Voice Synthesis'}
            </span>
          </div>
        )}
      </div>

      {/* Human-Centered State Presentation: Editorial Typography, Zero Shouting */}
      <div className="text-center space-y-1 mt-1">
        <h3
          data-testid="presence-title"
          className="text-sm font-semibold tracking-tight text-text-primary"
        >
          {currentMeta.title}
        </h3>
        <p className="text-xs text-text-muted max-w-sm mx-auto leading-relaxed">
          {currentMeta.subtitle}
        </p>
      </div>

      {/* Screen Reader Accessibility Announcement */}
      <div className="sr-only" aria-live="polite">
        {currentMeta.title}: {currentMeta.subtitle}
      </div>
    </div>
  );
};

/**
 * A.U.R.A. Design System TypeScript Accessors
 * Typed references to design tokens and variant mappings
 */

export const TOKENS = {
  colors: {
    surface: {
      base: 'var(--aura-surface-base)',
      sunken: 'var(--aura-surface-sunken)',
      subtle: 'var(--aura-surface-subtle)',
      raised: 'var(--aura-surface-raised)',
      overlay: 'var(--aura-surface-overlay)',
      highlight: 'var(--aura-surface-highlight)',
    },
    border: {
      subtle: 'var(--aura-border-subtle)',
      medium: 'var(--aura-border-medium)',
      strong: 'var(--aura-border-strong)',
      focus: 'var(--aura-border-focus)',
    },
    text: {
      primary: 'var(--aura-text-primary)',
      secondary: 'var(--aura-text-secondary)',
      muted: 'var(--aura-text-muted)',
      disabled: 'var(--aura-text-disabled)',
      inverse: 'var(--aura-text-inverse)',
    },
    accent: {
      primary: 'var(--aura-accent-primary)',
      hover: 'var(--aura-accent-hover)',
      active: 'var(--aura-accent-active)',
      subtle: 'var(--aura-accent-subtle)',
      glow: 'var(--aura-accent-glow)',
    },
    status: {
      info: 'var(--aura-status-info)',
      infoBg: 'var(--aura-status-info-bg)',
      infoBorder: 'var(--aura-status-info-border)',
      success: 'var(--aura-status-success)',
      successBg: 'var(--aura-status-success-bg)',
      successBorder: 'var(--aura-status-success-border)',
      warning: 'var(--aura-status-warning)',
      warningBg: 'var(--aura-status-warning-bg)',
      warningBorder: 'var(--aura-status-warning-border)',
      danger: 'var(--aura-status-danger)',
      dangerBg: 'var(--aura-status-danger-bg)',
      dangerBorder: 'var(--aura-status-danger-border)',
      blocked: 'var(--aura-status-blocked)',
      blockedBg: 'var(--aura-status-blocked-bg)',
      blockedBorder: 'var(--aura-status-blocked-border)',
    },
    agents: {
      file_os: 'var(--aura-agent-file)',
      browser: 'var(--aura-agent-browser)',
      research: 'var(--aura-agent-research)',
      communication: 'var(--aura-agent-comm)',
      supervisor: 'var(--aura-agent-supervisor)',
      core: 'var(--aura-accent-primary)',
    },
    boundary: {
      local: 'var(--aura-boundary-local)',
      network: 'var(--aura-boundary-network)',
    },
    voice: {
      MIC_OFF: 'var(--aura-voice-off)',
      MIC_READY: 'var(--aura-voice-ready)',
      LISTENING: 'var(--aura-voice-listening)',
      TRANSCRIBING: 'var(--aura-voice-transcribing)',
      PROCESSING: 'var(--aura-voice-processing)',
      SPEAKING: 'var(--aura-voice-speaking)',
    },
  },
  motion: {
    duration: {
      fast: 'var(--aura-motion-duration-fast)',
      base: 'var(--aura-motion-duration-base)',
      slow: 'var(--aura-motion-duration-slow)',
    },
    ease: {
      default: 'var(--aura-motion-ease-default)',
      inOut: 'var(--aura-motion-ease-in-out)',
    },
  },
  radius: {
    xs: 'var(--aura-radius-xs)',
    sm: 'var(--aura-radius-sm)',
    md: 'var(--aura-radius-md)',
    lg: 'var(--aura-radius-lg)',
    xl: 'var(--aura-radius-xl)',
    full: 'var(--aura-radius-full)',
  },
} as const;

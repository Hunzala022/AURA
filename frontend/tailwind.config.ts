import type { Config } from 'tailwindcss';

const config: Config = {
  content: ['./index.html', './src/**/*.{js,ts,jsx,tsx}'],
  darkMode: ['class', '[data-theme="dark"]'],
  theme: {
    extend: {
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
        brand: {
          primary: 'var(--brand-primary)',
          hover: 'var(--brand-primary-hover)',
          active: 'var(--brand-primary-active)',
          soft: 'var(--brand-primary-soft)',
          glow: 'var(--brand-primary-glow)',
        },
        state: {
          listening: 'var(--state-listening)',
          planning: 'var(--state-planning)',
          executing: 'var(--state-executing)',
          approval: 'var(--state-approval)',
          verified: 'var(--state-verified)',
          failed: 'var(--state-failed)',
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
          'info-bg': 'var(--aura-status-info-bg)',
          'info-border': 'var(--aura-status-info-border)',
          success: 'var(--aura-status-success)',
          'success-bg': 'var(--aura-status-success-bg)',
          'success-border': 'var(--aura-status-success-border)',
          warning: 'var(--aura-status-warning)',
          'warning-bg': 'var(--aura-status-warning-bg)',
          'warning-border': 'var(--aura-status-warning-border)',
          danger: 'var(--aura-status-danger)',
          'danger-bg': 'var(--aura-status-danger-bg)',
          'danger-border': 'var(--aura-status-danger-border)',
          blocked: 'var(--aura-status-blocked)',
          'blocked-bg': 'var(--aura-status-blocked-bg)',
          'blocked-border': 'var(--aura-status-blocked-border)',
        },
        agent: {
          file: 'var(--aura-agent-file)',
          browser: 'var(--aura-agent-browser)',
          research: 'var(--aura-agent-research)',
          comm: 'var(--aura-agent-comm)',
          supervisor: 'var(--aura-agent-supervisor)',
        },
        boundary: {
          local: 'var(--aura-boundary-local)',
          network: 'var(--aura-boundary-network)',
        },
        voice: {
          off: 'var(--aura-voice-off)',
          ready: 'var(--aura-voice-ready)',
          listening: 'var(--aura-voice-listening)',
          transcribing: 'var(--aura-voice-transcribing)',
          processing: 'var(--aura-voice-processing)',
          speaking: 'var(--aura-voice-speaking)',
        },
      },
      borderRadius: {
        xs: 'var(--aura-radius-xs)',
        sm: 'var(--aura-radius-sm)',
        md: 'var(--aura-radius-md)',
        lg: 'var(--aura-radius-lg)',
        xl: 'var(--aura-radius-xl)',
        full: 'var(--aura-radius-full)',
      },
      fontFamily: {
        sans: ['var(--aura-font-family-sans)'],
        mono: ['var(--aura-font-family-mono)'],
      },
      transitionDuration: {
        fast: 'var(--aura-motion-duration-fast)',
        base: 'var(--aura-motion-duration-base)',
        slow: 'var(--aura-motion-duration-slow)',
      },
      boxShadow: {
        xs: 'var(--aura-shadow-xs)',
        sm: 'var(--aura-shadow-sm)',
        md: 'var(--aura-shadow-md)',
        lg: 'var(--aura-shadow-lg)',
        glow: 'var(--aura-shadow-glow)',
      },
    },
  },
  plugins: [],
};

export default config;

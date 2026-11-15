import React, { useState, useEffect, useRef, useMemo } from 'react';
import { clsx } from 'clsx';
import { useUiStore } from '@/store/uiStore';
import { useSettingsStore } from '@/store/settingsStore';
import { useBackend } from '@/adapters/backendContext';
import {
  Search,
  LayoutDashboard,
  MessageSquare,
  ListTodo,
  Brain,
  History,
  HardDrive,
  Settings,
  AlertTriangle,
  Mic,
  Sun,
  Moon,
  Layers,
  Sparkles,
  ArrowRight,
} from 'lucide-react';

interface PaletteAction {
  id: string;
  category: 'Navigation' | 'Actions' | 'Preferences';
  title: string;
  subtitle?: string;
  icon: React.ReactNode;
  shortcut?: string;
  perform: () => void | Promise<void>;
}

export const CommandPalette: React.FC = () => {
  const { isCommandPaletteOpen, setCommandPaletteOpen, setCurrentRoute, setOnboardingOpen } = useUiStore();
  const { theme, setTheme, density, setDensity } = useSettingsStore();
  const backend = useBackend();

  const [query, setQuery] = useState('');
  const [selectedIndex, setSelectedIndex] = useState(0);
  const inputRef = useRef<HTMLInputElement>(null);
  const listRef = useRef<HTMLDivElement>(null);

  // Available command catalog
  const allActions: PaletteAction[] = useMemo(
    () => [
      // Navigation
      {
        id: 'nav-home',
        category: 'Navigation',
        title: 'Home / Command Center',
        subtitle: 'Living Core status and active tasks',
        icon: <LayoutDashboard className="w-4 h-4 text-accent-primary" />,
        shortcut: 'G H',
        perform: () => setCurrentRoute('home'),
      },
      {
        id: 'nav-chat',
        category: 'Navigation',
        title: 'Interactive Chat',
        subtitle: 'Conversational command and task execution',
        icon: <MessageSquare className="w-4 h-4 text-agent-browser" />,
        shortcut: 'G C',
        perform: () => setCurrentRoute('chat'),
      },
      {
        id: 'nav-tasks',
        category: 'Navigation',
        title: 'Tasks & Approvals',
        subtitle: 'Manage active jobs and review high-risk gates',
        icon: <ListTodo className="w-4 h-4 text-status-warning" />,
        shortcut: 'G T',
        perform: () => setCurrentRoute('tasks'),
      },
      {
        id: 'nav-memory',
        category: 'Navigation',
        title: 'Memory & Stored Knowledge',
        subtitle: 'Inspect what A.U.R.A. remembers about you',
        icon: <Brain className="w-4 h-4 text-agent-research" />,
        shortcut: 'G M',
        perform: () => setCurrentRoute('memory'),
      },
      {
        id: 'nav-activity',
        category: 'Navigation',
        title: 'Activity & Audit Log',
        subtitle: 'Immutable execution history and verification records',
        icon: <History className="w-4 h-4 text-agent-file" />,
        shortcut: 'G A',
        perform: () => setCurrentRoute('activity'),
      },
      {
        id: 'nav-devices',
        category: 'Navigation',
        title: 'Devices & Peripherals',
        subtitle: 'Host PC and companion hardware status',
        icon: <HardDrive className="w-4 h-4 text-text-secondary" />,
        shortcut: 'G D',
        perform: () => setCurrentRoute('devices'),
      },
      {
        id: 'nav-settings',
        category: 'Navigation',
        title: 'System Settings',
        subtitle: 'Voice, privacy, permissions, and appearance',
        icon: <Settings className="w-4 h-4 text-text-secondary" />,
        shortcut: 'G S',
        perform: () => setCurrentRoute('settings'),
      },

      // Actions
      {
        id: 'action-approval',
        category: 'Actions',
        title: 'Review High-Risk Approvals',
        subtitle: 'Jump straight to pending high-risk approval decisions',
        icon: <AlertTriangle className="w-4 h-4 text-status-warning" />,
        perform: () => {
          setCurrentRoute('tasks');
        },
      },
      {
        id: 'action-mute-toggle',
        category: 'Actions',
        title: 'Toggle Microphone Privacy',
        subtitle: 'Quickly mute or arm audio capture',
        icon: <Mic className="w-4 h-4 text-status-info" />,
        shortcut: 'Space',
        perform: async () => {
          const current = await backend.get_voice_state();
          const nextState = current.lifecycleState === 'MIC_OFF' ? 'MIC_READY' : 'MIC_OFF';
          await backend.set_voice_state({
            lifecycleState: nextState,
            isMuted: nextState === 'MIC_OFF',
          });
        },
      },
      {
        id: 'action-new-task',
        category: 'Actions',
        title: 'Submit Instruction...',
        subtitle: 'Jump to composer to issue a new command',
        icon: <Sparkles className="w-4 h-4 text-accent-primary" />,
        perform: () => setCurrentRoute('chat'),
      },
      {
        id: 'action-onboarding-tour',
        category: 'Actions',
        title: 'Take A.U.R.A. Interactive Onboarding Tour',
        subtitle: 'Review local AI boundaries, bilingual voice, and deterministic security model',
        icon: <Sparkles className="w-4 h-4 text-accent-primary" />,
        perform: () => setOnboardingOpen(true),
      },

      // Preferences
      {
        id: 'pref-theme',
        category: 'Preferences',
        title: theme === 'dark' ? 'Switch to Light Theme' : 'Switch to Dark Theme',
        subtitle: 'Toggle global surface contrast',
        icon: theme === 'dark' ? <Sun className="w-4 h-4 text-status-warning" /> : <Moon className="w-4 h-4 text-accent-primary" />,
        perform: () => setTheme(theme === 'dark' ? 'light' : 'dark'),
      },
      {
        id: 'pref-density',
        category: 'Preferences',
        title: density === 'comfortable' ? 'Switch to Compact Density' : 'Switch to Comfortable Density',
        subtitle: 'Adjust desktop padding and row heights',
        icon: <Layers className="w-4 h-4 text-text-secondary" />,
        perform: () => setDensity(density === 'comfortable' ? 'compact' : 'comfortable'),
      },
    ],
    [theme, setTheme, density, setDensity, setCurrentRoute, backend, setOnboardingOpen]
  );

  // Filter actions based on query
  const filteredActions = useMemo(() => {
    if (!query.trim()) return allActions;
    const term = query.toLowerCase();
    return allActions.filter(
      (a) =>
        a.title.toLowerCase().includes(term) ||
        (a.subtitle && a.subtitle.toLowerCase().includes(term)) ||
        a.category.toLowerCase().includes(term)
    );
  }, [allActions, query]);

  // Reset index when query changes
  useEffect(() => {
    setSelectedIndex(0);
  }, [query]);

  // Focus input on open
  useEffect(() => {
    if (isCommandPaletteOpen) {
      setQuery('');
      setSelectedIndex(0);
      setTimeout(() => inputRef.current?.focus(), 50);
    }
  }, [isCommandPaletteOpen]);

  // Handle keyboard events
  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === 'Escape') {
      e.preventDefault();
      setCommandPaletteOpen(false);
    } else if (e.key === 'ArrowDown') {
      e.preventDefault();
      setSelectedIndex((prev) => (prev + 1) % Math.max(1, filteredActions.length));
    } else if (e.key === 'ArrowUp') {
      e.preventDefault();
      setSelectedIndex((prev) => (prev - 1 + filteredActions.length) % Math.max(1, filteredActions.length));
    } else if (e.key === 'Enter') {
      e.preventDefault();
      const action = filteredActions[selectedIndex];
      if (action) {
        action.perform();
        setCommandPaletteOpen(false);
      }
    }
  };

  if (!isCommandPaletteOpen) return null;

  return (
    <div
      className="fixed inset-0 z-50 flex items-start justify-center pt-20 p-4 bg-black/75 backdrop-blur-sm animate-fade-in"
      role="presentation"
      onClick={() => setCommandPaletteOpen(false)}
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-label="Command Palette"
        onClick={(e) => e.stopPropagation()}
        className="w-full max-w-xl bg-surface-raised border border-border-medium rounded-xl shadow-2xl overflow-hidden flex flex-col focus:outline-none animate-scale-in"
      >
        {/* Search Input Box */}
        <div className="flex items-center gap-3 px-4 py-3.5 border-b border-border-subtle bg-surface-subtle/50">
          <Search className="w-5 h-5 text-text-muted" aria-hidden="true" />
          <input
            ref={inputRef}
            type="text"
            role="combobox"
            aria-autocomplete="list"
            aria-expanded="true"
            aria-controls="command-palette-results"
            placeholder="Type a command or search..."
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            onKeyDown={handleKeyDown}
            className="w-full bg-transparent border-none outline-none text-sm text-text-primary placeholder:text-text-muted"
          />
          <kbd className="hidden sm:inline font-mono text-[10px] text-text-muted bg-surface-sunken px-2 py-0.5 rounded border border-border-subtle">
            ESC
          </kbd>
        </div>

        {/* Results List */}
        <div
          ref={listRef}
          id="command-palette-results"
          role="listbox"
          className="max-h-80 overflow-y-auto p-2 space-y-1"
        >
          {filteredActions.length === 0 ? (
            <div className="py-8 text-center text-xs text-text-muted">
              No matching commands or destinations found for "{query}".
            </div>
          ) : (
            filteredActions.map((action, idx) => {
              const isSelected = idx === selectedIndex;
              return (
                <div
                  key={action.id}
                  role="option"
                  aria-selected={isSelected}
                  onClick={() => {
                    action.perform();
                    setCommandPaletteOpen(false);
                  }}
                  onMouseEnter={() => setSelectedIndex(idx)}
                  className={clsx(
                    'flex items-center justify-between p-2.5 rounded-lg text-xs cursor-pointer transition-colors select-none',
                    isSelected
                      ? 'bg-accent-primary text-white font-medium'
                      : 'text-text-secondary hover:bg-surface-sunken hover:text-text-primary'
                  )}
                >
                  <div className="flex items-center gap-3">
                    <span className={isSelected ? 'text-white' : ''}>{action.icon}</span>
                    <div className="flex flex-col">
                      <span className={isSelected ? 'text-white' : 'text-text-primary'}>
                        {action.title}
                      </span>
                      {action.subtitle && (
                        <span className={clsx('text-[11px]', isSelected ? 'text-white/80' : 'text-text-muted')}>
                          {action.subtitle}
                        </span>
                      )}
                    </div>
                  </div>

                  <div className="flex items-center gap-2">
                    {action.shortcut && (
                      <kbd
                        className={clsx(
                          'font-mono text-[10px] px-1.5 py-0.5 rounded',
                          isSelected
                            ? 'bg-white/20 text-white'
                            : 'bg-surface-sunken text-text-muted border border-border-subtle'
                        )}
                      >
                        {action.shortcut}
                      </kbd>
                    )}
                    {isSelected && <ArrowRight className="w-3.5 h-3.5 text-white" />}
                  </div>
                </div>
              );
            })
          )}
        </div>

        {/* Footer info */}
        <div className="px-4 py-2 border-t border-border-subtle bg-surface-subtle/30 flex items-center justify-between text-[11px] text-text-muted">
          <span>Navigate with <kbd>↑</kbd> <kbd>↓</kbd> • Select with <kbd>↵</kbd></span>
          <span>A.U.R.A. Rapid Actions</span>
        </div>
      </div>
    </div>
  );
};

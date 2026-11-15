import React, { useRef } from 'react';
import { clsx } from 'clsx';
import { useUiStore, PrimaryRoute } from '@/store/uiStore';
import { useBackend } from '@/adapters/backendContext';
import { useQuery } from '@tanstack/react-query';
import {
  LayoutDashboard,
  MessageSquare,
  ListTodo,
  Brain,
  History,
  HardDrive,
  Settings,
  ChevronLeft,
  ChevronRight,
  Shield,
} from 'lucide-react';

interface NavItem {
  id: PrimaryRoute;
  label: string;
  icon: React.ReactNode;
}

export const Sidebar: React.FC = () => {
  const { currentRoute, setCurrentRoute, isSidebarCollapsed, toggleSidebar } = useUiStore();
  const backend = useBackend();
  const navRef = useRef<HTMLElement>(null);

  const approvalsQuery = useQuery({
    queryKey: ['sidebar-approvals'],
    queryFn: () => backend.pending_approvals(),
    refetchInterval: 3000,
  });

  const pendingApprovalsCount = approvalsQuery.data?.length ?? 0;

  const navItems: NavItem[] = [
    { id: 'home', label: 'Home', icon: <LayoutDashboard className="w-4 h-4 shrink-0" /> },
    { id: 'chat', label: 'Chat', icon: <MessageSquare className="w-4 h-4 shrink-0" /> },
    { id: 'tasks', label: 'Tasks', icon: <ListTodo className="w-4 h-4 shrink-0" /> },
    { id: 'memory', label: 'Memory', icon: <Brain className="w-4 h-4 shrink-0" /> },
    { id: 'activity', label: 'Activity', icon: <History className="w-4 h-4 shrink-0" /> },
    { id: 'devices', label: 'Devices', icon: <HardDrive className="w-4 h-4 shrink-0" /> },
    { id: 'settings', label: 'Settings', icon: <Settings className="w-4 h-4 shrink-0" /> },
  ];

  // Keyboard navigation across navigation items
  const handleKeyDown = (e: React.KeyboardEvent, index: number) => {
    let nextIndex = index;
    if (e.key === 'ArrowDown') {
      nextIndex = (index + 1) % navItems.length;
    } else if (e.key === 'ArrowUp') {
      nextIndex = (index - 1 + navItems.length) % navItems.length;
    } else if (e.key === 'Home') {
      nextIndex = 0;
    } else if (e.key === 'End') {
      nextIndex = navItems.length - 1;
    } else {
      return;
    }

    e.preventDefault();
    setCurrentRoute(navItems[nextIndex].id);
    const buttons = navRef.current?.querySelectorAll<HTMLButtonElement>('button[data-nav-item]');
    buttons?.[nextIndex]?.focus();
  };

  return (
    <aside
      className={clsx(
        'h-screen bg-surface-subtle border-r border-border-subtle flex flex-col justify-between transition-all duration-200 select-none z-40',
        isSidebarCollapsed ? 'w-16' : 'w-56'
      )}
      aria-label="Desktop Primary Navigation"
    >
      {/* Brand Header */}
      <div>
        <div className="h-14 flex items-center px-4 border-b border-border-subtle gap-2.5">
          <div className="w-7 h-7 rounded-lg bg-white/[0.04] border border-white/[0.08] flex items-center justify-center shrink-0 text-[#3E9B9E]">
            <Shield className="w-3.5 h-3.5" />
          </div>
          {!isSidebarCollapsed && (
            <div className="flex flex-col">
              <span className="font-semibold text-sm tracking-wide text-slate-100 font-sans">
                A.U.R.A.
              </span>
              <span className="text-[10px] text-slate-500 font-sans tracking-tight">
                Local intelligence
              </span>
            </div>
          )}
        </div>

        {/* Navigation Items */}
        <nav ref={navRef} className="p-2 space-y-0.5" aria-label="Main Navigation">
          {navItems.map((item, idx) => {
            const isActive = currentRoute === item.id;
            return (
              <button
                key={item.id}
                data-nav-item
                tabIndex={isActive ? 0 : -1}
                onClick={() => setCurrentRoute(item.id)}
                onKeyDown={(e) => handleKeyDown(e, idx)}
                title={isSidebarCollapsed ? item.label : undefined}
                className={clsx(
                  'w-full flex items-center gap-2.5 px-2.5 py-1.5 rounded-lg text-xs transition-colors cursor-pointer text-left',
                  'focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-[#3E9B9E]',
                  isActive
                    ? 'bg-white/[0.06] text-slate-100 font-medium'
                    : 'text-slate-400 hover:text-slate-200 hover:bg-white/[0.025]'
                )}
              >
                <span className={isActive ? 'text-[#3E9B9E]' : 'text-slate-400'}>
                  {item.icon}
                </span>
                {!isSidebarCollapsed && (
                  <span className="flex-1 truncate">{item.label}</span>
                )}

                {/* Attention Badges */}
                {item.id === 'tasks' && pendingApprovalsCount > 0 && (
                  <span
                    className={clsx(
                      'rounded-full bg-status-warning text-surface-base font-bold text-[10px] flex items-center justify-center animate-pulse',
                      isSidebarCollapsed ? 'w-2 h-2 ml-auto' : 'px-1.5 py-0.2'
                    )}
                    title={`${pendingApprovalsCount} High-risk approvals pending`}
                  >
                    {!isSidebarCollapsed && pendingApprovalsCount}
                  </span>
                )}
              </button>
            );
          })}
        </nav>
      </div>

      {/* Footer / Collapse Toggle */}
      <div className="p-2 border-t border-border-subtle">
        <button
          onClick={toggleSidebar}
          aria-label={isSidebarCollapsed ? 'Expand sidebar' : 'Collapse sidebar'}
          className="w-full flex items-center justify-center gap-2 p-2 rounded-lg text-text-muted hover:text-text-primary hover:bg-surface-raised transition-colors text-xs cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent-primary"
        >
          {isSidebarCollapsed ? (
            <ChevronRight className="w-4 h-4" />
          ) : (
            <>
              <ChevronLeft className="w-4 h-4" />
              <span>Collapse Sidebar</span>
            </>
          )}
        </button>
      </div>
    </aside>
  );
};

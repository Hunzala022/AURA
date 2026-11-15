import { create } from 'zustand';

export type PrimaryRoute =
  | 'home'
  | 'chat'
  | 'tasks'
  | 'memory'
  | 'activity'
  | 'devices'
  | 'settings'
  | 'experiments';

export interface ToastMessage {
  id: string;
  type: 'info' | 'success' | 'attention' | 'warning' | 'critical';
  title: string;
  message: string;
  timestamp: string;
  actionLabel?: string;
  onAction?: () => void;
}

interface UiState {
  currentRoute: PrimaryRoute;
  setCurrentRoute: (route: PrimaryRoute) => void;

  isSidebarCollapsed: boolean;
  toggleSidebar: () => void;
  setSidebarCollapsed: (collapsed: boolean) => void;

  isCommandPaletteOpen: boolean;
  setCommandPaletteOpen: (open: boolean) => void;

  toasts: ToastMessage[];
  addToast: (toast: Omit<ToastMessage, 'id' | 'timestamp'>) => void;
  removeToast: (id: string) => void;

  activeApprovalModalId: string | null;
  setActiveApprovalModalId: (id: string | null) => void;

  isOnboardingOpen: boolean;
  setOnboardingOpen: (open: boolean) => void;
}

export const useUiStore = create<UiState>((set) => ({
  currentRoute: 'home',
  setCurrentRoute: (route) => set({ currentRoute: route }),

  isSidebarCollapsed: false,
  toggleSidebar: () => set((s) => ({ isSidebarCollapsed: !s.isSidebarCollapsed })),
  setSidebarCollapsed: (collapsed) => set({ isSidebarCollapsed: collapsed }),

  isCommandPaletteOpen: false,
  setCommandPaletteOpen: (open) => set({ isCommandPaletteOpen: open }),

  toasts: [],
  addToast: (toast) =>
    set((s) => ({
      toasts: [
        ...s.toasts,
        {
          ...toast,
          id: `toast-${Date.now()}-${Math.random().toString(36).substring(2, 6)}`,
          timestamp: new Date().toISOString(),
        },
      ],
    })),
  removeToast: (id) =>
    set((s) => ({
      toasts: s.toasts.filter((t) => t.id !== id),
    })),

  activeApprovalModalId: null,
  setActiveApprovalModalId: (id) => set({ activeApprovalModalId: id }),

  isOnboardingOpen: false,
  setOnboardingOpen: (open) => set({ isOnboardingOpen: open }),
}));

if (typeof window !== 'undefined') {
  (window as any).__aura_uiStore__ = useUiStore;
}


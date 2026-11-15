import { create } from 'zustand';
import { AttentionItem, AttentionPriority } from '@/types/attention';

interface AttentionState {
  items: AttentionItem[];
  isAttentionDrawerOpen: boolean;
  setAttentionDrawerOpen: (open: boolean) => void;
  toggleAttentionDrawer: () => void;

  addAttentionItem: (item: Omit<AttentionItem, 'id' | 'timestamp'>) => string;
  removeAttentionItem: (id: string) => void;
  clearItemsByType: (type: AttentionItem['type']) => void;
  clearAll: () => void;

  getHighestPriority: () => AttentionPriority | null;
  getCriticalCount: () => number;
}

export const useAttentionStore = create<AttentionState>((set, get) => ({
  items: [],
  isAttentionDrawerOpen: false,
  setAttentionDrawerOpen: (open) => set({ isAttentionDrawerOpen: open }),
  toggleAttentionDrawer: () => set((s) => ({ isAttentionDrawerOpen: !s.isAttentionDrawerOpen })),

  addAttentionItem: (item) => {
    // Avoid duplicate attention items of the same type and target
    const existing = get().items.find(
      (i) => i.type === item.type && i.message === item.message
    );
    if (existing) {
      return existing.id;
    }

    const id = `attn-${Date.now()}-${Math.random().toString(36).substring(2, 6)}`;
    const newItem: AttentionItem = {
      ...item,
      id,
      timestamp: new Date().toISOString(),
    };

    set((s) => ({
      // Keep items sorted by priority: critical -> warning -> privacy -> info
      items: [newItem, ...s.items].sort((a, b) => {
        const priorityOrder: Record<AttentionPriority, number> = {
          critical: 4,
          warning: 3,
          privacy: 2,
          info: 1,
        };
        return priorityOrder[b.priority] - priorityOrder[a.priority];
      }),
    }));

    return id;
  },

  removeAttentionItem: (id) =>
    set((s) => ({
      items: s.items.filter((i) => i.id !== id),
    })),

  clearItemsByType: (type) =>
    set((s) => ({
      items: s.items.filter((i) => i.type !== type),
    })),

  clearAll: () => set({ items: [] }),

  getHighestPriority: () => {
    const items = get().items;
    if (items.length === 0) return null;
    return items[0].priority;
  },

  getCriticalCount: () => {
    return get().items.filter((i) => i.priority === 'critical').length;
  },
}));

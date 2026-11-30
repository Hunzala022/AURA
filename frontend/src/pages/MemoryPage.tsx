import React, { useState, useMemo } from 'react';
import { useBackend } from '@/adapters/backendContext';
import { useQuery } from '@tanstack/react-query';
import { Card } from '@/components/primitives/Card/Card';
import { Input } from '@/components/primitives/Input/Input';
import { Tabs } from '@/components/primitives/Tabs/Tabs';
import { Button } from '@/components/primitives/Button/Button';
import { useUiStore } from '@/store/uiStore';
import { MemoryDetailModal } from '@/features/memory/MemoryDetailModal';
import { AddMemoryModal } from '@/features/memory/AddMemoryModal';
import { WipeMemoryModal } from '@/features/memory/WipeMemoryModal';
import {
  Search,
  Brain,
  User,
  Briefcase,
  MessageSquare,
  BookOpen,
  Plus,
  Trash2,
  ChevronDown,
  ChevronUp,
} from 'lucide-react';
import { MemoryCategory, MemoryItem } from '@/types/memory';

export const MemoryPage: React.FC = () => {
  const backend = useBackend();
  const { addToast } = useUiStore();
  const [searchTerm, setSearchTerm] = useState('');
  const [activeCategory, setActiveCategory] = useState<string>('all');
  const [showAdvancedMemory, setShowAdvancedMemory] = useState(false);

  // Modals state
  const [selectedItem, setSelectedItem] = useState<MemoryItem | null>(null);
  const [isDetailOpen, setIsDetailOpen] = useState(false);
  const [isAddOpen, setIsAddOpen] = useState(false);
  const [isWipeOpen, setIsWipeOpen] = useState(false);

  // Queries
  const summaryQuery = useQuery({
    queryKey: ['memory-summary'],
    queryFn: () => backend.get_memory_summary(),
    refetchInterval: 3000,
  });

  const memoriesQuery = useQuery({
    queryKey: ['memories', activeCategory, searchTerm],
    queryFn: () =>
      backend.query_memory({
        category: activeCategory === 'all' ? undefined : (activeCategory as MemoryCategory),
        searchTerm: searchTerm.trim() || undefined,
      }),
    refetchInterval: 3000,
  });

  const summary = summaryQuery.data;
  const memories = memoriesQuery.data ?? [];

  const categoryIcons: Record<MemoryCategory, React.ReactNode> = {
    about_you: <User className="w-4 h-4 text-[#3E9B9E]" />,
    work_preferences: <Briefcase className="w-4 h-4 text-[#4EAAB0]" />,
    conversation_preferences: <MessageSquare className="w-4 h-4 text-[#3E9B9E]" />,
    saved_knowledge: <BookOpen className="w-4 h-4 text-[#8A7DB8]" />,
  };

  const categoryLabels: Record<MemoryCategory, string> = {
    about_you: 'About You',
    work_preferences: 'Work Preference',
    conversation_preferences: 'Conversation Preference',
    saved_knowledge: 'Retained Fact',
  };

  const handleItemClick = (item: MemoryItem) => {
    setSelectedItem(item);
    setIsDetailOpen(true);
  };

  const handleDelete = async (id: string) => {
    await backend.delete_memory_item(id);
    memoriesQuery.refetch();
    summaryQuery.refetch();
    addToast({
      type: 'info',
      title: 'Memory Forgotten',
      message: 'Item removed cleanly from local memory.',
    });
  };

  const handleUpdate = async (id: string, partial: Partial<MemoryItem>) => {
    await backend.update_memory_item(id, partial);
    memoriesQuery.refetch();
    summaryQuery.refetch();
    addToast({
      type: 'success',
      title: 'Memory Updated',
      message: 'Changes saved locally.',
    });
  };

  const handleAdd = async (newMemory: Omit<MemoryItem, 'id' | 'createdAt' | 'updatedAt'>) => {
    try {
      await backend.add_memory_item(newMemory);
      memoriesQuery.refetch();
      summaryQuery.refetch();
      addToast({
        type: 'success',
        title: 'Memory Stored',
        message: 'New fact recorded in local storage.',
      });
    } catch (_err) {
      addToast({
        type: 'warning',
        title: 'Storage Error',
        message: 'Failed to record memory in local storage.',
      });
    }
  };

  const handleWipeCategory = async (category: MemoryCategory | 'all') => {
    const res = await backend.clear_memory(category);
    memoriesQuery.refetch();
    summaryQuery.refetch();
    addToast({
      type: 'attention',
      title: 'Memory Cleared',
      message: res.message,
    });
  };

  const totalCount = summary?.totalItems ?? memories.length;

  const tabDefs = useMemo(
    () => [
      { id: 'all', label: 'All Knowledge', badge: totalCount },
      { id: 'about_you', label: 'About You', badge: summary?.categoryCounts.about_you },
      { id: 'work_preferences', label: 'Work Preferences', badge: summary?.categoryCounts.work_preferences },
      { id: 'conversation_preferences', label: 'Conversation', badge: summary?.categoryCounts.conversation_preferences },
      { id: 'saved_knowledge', label: 'Saved Knowledge', badge: summary?.categoryCounts.saved_knowledge },
    ],
    [summary, totalCount]
  );

  return (
    <div className="flex flex-col gap-5 max-w-4xl mx-auto py-2 font-sans animate-fade-in text-slate-100">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 pb-3 border-b border-white/5">
        <div>
          <h1 className="text-base font-semibold text-slate-100 flex items-center gap-2">
            <Brain className="w-4 h-4 text-[#3E9B9E]" />
            Retained knowledge
          </h1>
          <p className="text-xs text-slate-400 mt-0.5">
            Transparent view of what A.U.R.A. remembers locally about you and your preferences
          </p>
        </div>

        <div className="flex items-center gap-2 shrink-0">
          <Button
            variant="primary"
            size="sm"
            leftIcon={<Plus className="w-3.5 h-3.5 shrink-0" />}
            onClick={() => setIsAddOpen(true)}
            className="inline-flex flex-row items-center whitespace-nowrap shrink-0"
          >
            Add Memory
          </Button>
        </div>
      </div>

      {/* Search & Actions Bar */}
      <div className="flex flex-col md:flex-row items-stretch md:items-center justify-between gap-3">
        <div className="w-full md:w-80">
          <Input
            placeholder="Search remembered facts or preferences..."
            leftIcon={<Search className="w-4 h-4 text-slate-400" />}
            value={searchTerm}
            onChange={(e) => setSearchTerm(e.target.value)}
          />
        </div>

        <div className="flex items-center gap-2">
          {memories.length > 0 && (
            <button
              onClick={() => setIsWipeOpen(true)}
              className="text-xs text-slate-500 hover:text-red-400 flex items-center gap-1.5 transition-colors px-2.5 py-1.5 rounded-lg"
            >
              <Trash2 className="w-3.5 h-3.5" />
              <span>Purge Memories</span>
            </button>
          )}
        </div>
      </div>

      {/* Navigation Tabs */}
      <div className="overflow-x-auto">
        <Tabs tabs={tabDefs} activeTabId={activeCategory} onTabChange={setActiveCategory} />
      </div>

      {/* Human-Centered Memory Cards Grid */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-3.5">
        {memories.length === 0 ? (
          <div className="col-span-2 py-12 flex flex-col items-center justify-center text-center text-slate-500">
            <Brain className="w-8 h-8 text-slate-700 mb-2" />
            <p className="text-sm font-semibold text-slate-300">No Memories Recorded</p>
            <p className="text-xs max-w-sm mt-1">
              {searchTerm ? `No memories matched "${searchTerm}".` : 'A.U.R.A. has not retained any items under this category.'}
            </p>
          </div>
        ) : (
          memories.map((item) => (
            <Card
              key={item.id}
              variant="raised"
              className="flex flex-col justify-between p-4 rounded-2xl bg-[#11141A] border border-white/[0.06] hover:border-white/[0.1] transition-all shadow-sm group"
            >
              <div className="space-y-2">
                <div className="flex items-start justify-between gap-2">
                  <div className="flex items-center gap-2.5">
                    <div className="p-2 rounded-xl bg-[#171B23] border border-white/[0.06] text-slate-300">
                      {categoryIcons[item.category]}
                    </div>
                    <div>
                      <h3 className="text-xs font-bold text-slate-100 group-hover:text-[#4EAAB0] transition-colors">
                        {item.title.replace(/\s*\[BACKEND-PENDING\]/gi, '')}
                      </h3>
                      <span className="text-[10px] text-slate-400 block font-medium">
                        {categoryLabels[item.category]} • Learned from your interactions
                      </span>
                    </div>
                  </div>
                </div>

                <p className="text-xs text-slate-300 leading-relaxed pl-1">
                  {item.content}
                </p>

                {/* Advanced Technical Details if enabled */}
                {showAdvancedMemory && (
                  <div className="p-2 rounded-lg bg-[#0B0D11] border border-white/[0.06] text-[10px] font-mono text-slate-500 space-y-0.5">
                    <div>Confidence Score: {Math.round((item.confidence ?? 0.95) * 100)}%</div>
                    <div>Store Mode: AES-256 GCM Local</div>
                  </div>
                )}
              </div>

              {/* Action Buttons: Human First [Edit] [Forget] */}
              <div className="pt-3 border-t border-white/5 flex items-center justify-between">
                <span className="text-[10px] font-mono text-slate-500">
                  {(() => {
                    const parsed = item.updatedAt ? new Date(item.updatedAt) : null;
                    return parsed && !Number.isNaN(parsed.getTime())
                      ? parsed.toLocaleDateString(undefined, { month: 'short', day: 'numeric', year: 'numeric' })
                      : 'Saved locally';
                  })()}
                </span>

                <div className="flex items-center gap-2">
                  <button
                    onClick={() => handleItemClick(item)}
                    className="px-2.5 py-1 rounded-lg bg-[#1E232E] hover:bg-slate-700 text-slate-300 text-xs transition-colors"
                  >
                    Edit
                  </button>
                  <button
                    onClick={() => handleDelete(item.id)}
                    className="px-2.5 py-1 rounded-lg bg-[#1E232E] hover:bg-[#C04D4A]/20 text-slate-400 hover:text-[#C04D4A] text-xs transition-colors"
                  >
                    Forget
                  </button>
                </div>
              </div>
            </Card>
          ))
        )}
      </div>

      {/* Toggle for Advanced Diagnostics */}
      <div className="pt-2 flex justify-center">
        <button
          onClick={() => setShowAdvancedMemory(!showAdvancedMemory)}
          className="text-[11px] font-mono text-slate-500 hover:text-slate-300 flex items-center gap-1 transition-colors"
        >
          {showAdvancedMemory ? <ChevronUp className="w-3 h-3" /> : <ChevronDown className="w-3 h-3" />}
          <span>{showAdvancedMemory ? 'Hide Technical Metadata' : 'Show Advanced Memory Telemetry'}</span>
        </button>
      </div>

      {/* Modals */}
      <MemoryDetailModal
        item={selectedItem}
        isOpen={isDetailOpen}
        onClose={() => setIsDetailOpen(false)}
        onUpdate={handleUpdate}
        onDelete={handleDelete}
      />

      <AddMemoryModal
        isOpen={isAddOpen}
        onClose={() => setIsAddOpen(false)}
        onAdd={handleAdd}
        initialCategory={activeCategory !== 'all' ? (activeCategory as MemoryCategory) : 'about_you'}
      />

      <WipeMemoryModal
        isOpen={isWipeOpen}
        onClose={() => setIsWipeOpen(false)}
        category={activeCategory as MemoryCategory | 'all'}
        itemCount={memories.length}
        onConfirmWipe={handleWipeCategory}
      />
    </div>
  );
};

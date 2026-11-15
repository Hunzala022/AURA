import React, { useState } from 'react';
import { Dialog } from '@/components/primitives/Dialog/Dialog';
import { Button } from '@/components/primitives/Button/Button';
import { MemoryCategory, MemoryItem } from '@/types/memory';
import { Plus, User, Briefcase, MessageSquare, BookOpen } from 'lucide-react';

interface AddMemoryModalProps {
  isOpen: boolean;
  onClose: () => void;
  onAdd: (item: Omit<MemoryItem, 'id' | 'createdAt' | 'updatedAt'>) => Promise<void>;
  initialCategory?: MemoryCategory;
}

export const AddMemoryModal: React.FC<AddMemoryModalProps> = ({
  isOpen,
  onClose,
  onAdd,
  initialCategory = 'about_you',
}) => {
  const [category, setCategory] = useState<MemoryCategory>(initialCategory);
  const [title, setTitle] = useState('');
  const [content, setContent] = useState('');
  const [isSubmitting, setIsSubmitting] = useState(false);

  React.useEffect(() => {
    if (isOpen) {
      setCategory(initialCategory);
      setTitle('');
      setContent('');
    }
  }, [isOpen, initialCategory]);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!title.trim() || !content.trim()) return;

    setIsSubmitting(true);
    try {
      await onAdd({
        category,
        title: title.trim(),
        content: content.trim(),
        isEditable: true,
        confidence: 1.0,
        retentionType: 'deterministic_fact',
      });
      onClose();
    } finally {
      setIsSubmitting(false);
    }
  };

  const categories: { id: MemoryCategory; label: string; icon: React.ReactNode }[] = [
    { id: 'about_you', label: 'About You', icon: <User className="w-3.5 h-3.5" /> },
    { id: 'work_preferences', label: 'Work Preferences', icon: <Briefcase className="w-3.5 h-3.5" /> },
    { id: 'conversation_preferences', label: 'Conversation', icon: <MessageSquare className="w-3.5 h-3.5" /> },
    { id: 'saved_knowledge', label: 'Saved Knowledge', icon: <BookOpen className="w-3.5 h-3.5" /> },
  ];

  return (
    <Dialog
      isOpen={isOpen}
      onClose={onClose}
      title="Remember Something New"
      description="Add explicit knowledge or preferences to A.U.R.A.'s encrypted local memory store"
      footer={
        <div className="flex items-center justify-end gap-2 w-full">
          <Button variant="ghost" size="sm" onClick={onClose} disabled={isSubmitting}>
            Cancel
          </Button>
          <Button
            variant="primary"
            size="sm"
            onClick={handleSubmit}
            disabled={isSubmitting || !title.trim() || !content.trim()}
          >
            <Plus className="w-3.5 h-3.5 mr-1.5" />
            <span>{isSubmitting ? 'Saving to Local Store...' : 'Remember Fact'}</span>
          </Button>
        </div>
      }
    >
      <form onSubmit={handleSubmit} className="space-y-4 py-1 text-xs">
        {/* Category Selector */}
        <div>
          <label className="block text-[11px] font-semibold text-text-secondary uppercase mb-1.5">
            Category
          </label>
          <div className="grid grid-cols-2 gap-2">
            {categories.map((cat) => (
              <button
                key={cat.id}
                type="button"
                onClick={() => setCategory(cat.id)}
                className={`p-2.5 rounded-lg border text-left flex items-center gap-2 cursor-pointer transition-colors ${
                  category === cat.id
                    ? 'bg-accent-primary/10 border-accent-primary text-text-primary font-semibold'
                    : 'bg-surface-sunken border-border-subtle text-text-muted hover:border-border-medium'
                }`}
              >
                {cat.icon}
                <span className="text-xs">{cat.label}</span>
              </button>
            ))}
          </div>
        </div>

        {/* Title Input */}
        <div>
          <label htmlFor="new-mem-title" className="block text-[11px] font-semibold text-text-secondary uppercase mb-1">
            Fact / Topic Title
          </label>
          <input
            id="new-mem-title"
            type="text"
            required
            placeholder="e.g. Primary Project Directory, Working Hours..."
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            className="w-full px-3 py-2 text-xs rounded-lg bg-surface-sunken border border-border-subtle text-text-primary focus:outline-none focus:border-accent-primary"
          />
        </div>

        {/* Content Textarea */}
        <div>
          <label htmlFor="new-mem-content" className="block text-[11px] font-semibold text-text-secondary uppercase mb-1">
            Detail / Remembered Information
          </label>
          <textarea
            id="new-mem-content"
            required
            rows={4}
            placeholder="Describe the fact, path, rule, or preference for A.U.R.A. to remember..."
            value={content}
            onChange={(e) => setContent(e.target.value)}
            className="w-full px-3 py-2 text-xs rounded-lg bg-surface-sunken border border-border-subtle text-text-primary focus:outline-none focus:border-accent-primary resize-none leading-relaxed"
          />
        </div>

        <p className="text-[11px] text-text-muted">
          All memories are stored locally in encrypted SQLite tables. They are never transmitted off this machine.
        </p>
      </form>
    </Dialog>
  );
};

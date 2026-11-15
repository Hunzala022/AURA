import React, { useState } from 'react';
import { Dialog } from '@/components/primitives/Dialog/Dialog';
import { Button } from '@/components/primitives/Button/Button';
import { MemoryItem, MemoryCategory } from '@/types/memory';
import {
  Calendar,
  Clock,
  ShieldCheck,
  Edit3,
  Trash2,
  Check,
  User,
  Briefcase,
  MessageSquare,
  BookOpen,
  Brain,
} from 'lucide-react';

interface MemoryDetailModalProps {
  item: MemoryItem | null;
  isOpen: boolean;
  onClose: () => void;
  onUpdate: (id: string, partial: Partial<MemoryItem>) => Promise<void>;
  onDelete: (id: string) => Promise<void>;
}

export const MemoryDetailModal: React.FC<MemoryDetailModalProps> = ({
  item,
  isOpen,
  onClose,
  onUpdate,
  onDelete,
}) => {
  const [isEditing, setIsEditing] = useState(false);
  const [editedTitle, setEditedTitle] = useState('');
  const [editedContent, setEditedContent] = useState('');
  const [isSaving, setIsSaving] = useState(false);
  const [isDeleting, setIsDeleting] = useState(false);
  const [confirmDelete, setConfirmDelete] = useState(false);

  // Sync edit fields when item changes
  React.useEffect(() => {
    if (item) {
      setEditedTitle(item.title);
      setEditedContent(item.content);
      setIsEditing(false);
      setConfirmDelete(false);
    }
  }, [item]);

  if (!item) return null;

  const categoryIcons: Record<MemoryCategory, React.ReactNode> = {
    about_you: <User className="w-4 h-4 text-accent-primary" />,
    work_preferences: <Briefcase className="w-4 h-4 text-agent-file" />,
    conversation_preferences: <MessageSquare className="w-4 h-4 text-agent-comm" />,
    saved_knowledge: <BookOpen className="w-4 h-4 text-agent-research" />,
  };

  const categoryLabels: Record<MemoryCategory, string> = {
    about_you: 'About You',
    work_preferences: 'Work Preferences',
    conversation_preferences: 'Conversation Preferences',
    saved_knowledge: 'Saved Knowledge',
  };

  const handleSave = async () => {
    if (!editedTitle.trim() || !editedContent.trim()) return;
    setIsSaving(true);
    try {
      await onUpdate(item.id, {
        title: editedTitle.trim(),
        content: editedContent.trim(),
      });
      setIsEditing(false);
    } finally {
      setIsSaving(false);
    }
  };

  const handleDelete = async () => {
    setIsDeleting(true);
    try {
      await onDelete(item.id);
      onClose();
    } finally {
      setIsDeleting(false);
    }
  };

  const isPendingRecall = item.retentionType === 'semantic_recall';

  return (
    <Dialog
      isOpen={isOpen}
      onClose={onClose}
      title={isEditing ? 'Edit Memory Record' : item.title}
      description={
        isEditing
          ? 'Modify verified local facts stored in encrypted storage'
          : `Retained in category: ${categoryLabels[item.category]}`
      }
      footer={
        <div className="flex items-center justify-between w-full">
          <div>
            {confirmDelete ? (
              <div className="flex items-center gap-2">
                <span className="text-xs text-status-danger font-medium">Permanently delete?</span>
                <Button
                  variant="destructive"
                  size="sm"
                  onClick={handleDelete}
                  disabled={isDeleting}
                >
                  {isDeleting ? 'Deleting...' : 'Yes, Delete'}
                </Button>
                <Button
                  variant="ghost"
                  size="sm"
                  onClick={() => setConfirmDelete(false)}
                >
                  Cancel
                </Button>
              </div>
            ) : (
              <Button
                variant="ghost"
                size="sm"
                onClick={() => setConfirmDelete(true)}
                className="text-status-danger hover:bg-status-danger/10"
              >
                <Trash2 className="w-3.5 h-3.5 mr-1.5" />
                <span>Delete Record</span>
              </Button>
            )}
          </div>

          <div className="flex items-center gap-2">
            {isEditing ? (
              <>
                <Button
                  variant="ghost"
                  size="sm"
                  onClick={() => {
                    setEditedTitle(item.title);
                    setEditedContent(item.content);
                    setIsEditing(false);
                  }}
                  disabled={isSaving}
                >
                  Cancel
                </Button>
                <Button
                  variant="primary"
                  size="sm"
                  onClick={handleSave}
                  disabled={isSaving || !editedTitle.trim() || !editedContent.trim()}
                >
                  <Check className="w-3.5 h-3.5 mr-1.5" />
                  <span>{isSaving ? 'Saving...' : 'Save Changes'}</span>
                </Button>
              </>
            ) : (
              <>
                {item.isEditable && (
                  <Button
                    variant="secondary"
                    size="sm"
                    onClick={() => setIsEditing(true)}
                  >
                    <Edit3 className="w-3.5 h-3.5 mr-1.5" />
                    <span>Edit Fact</span>
                  </Button>
                )}
                <Button variant="ghost" size="sm" onClick={onClose}>
                  Close
                </Button>
              </>
            )}
          </div>
        </div>
      }
    >
      <div className="space-y-4 py-1 text-xs">
        {/* Retention Semantics Banner */}
        <div className="p-3 rounded-lg bg-surface-sunken border border-border-subtle flex items-start gap-2.5">
          {isPendingRecall ? (
            <Brain className="w-4 h-4 text-[#8A7DB8] shrink-0 mt-0.5" />
          ) : (
            <ShieldCheck className="w-4 h-4 text-status-success shrink-0 mt-0.5" />
          )}
          <div className="flex flex-col gap-0.5">
            <div className="flex items-center gap-2">
              <span className="font-semibold text-text-primary">
                {isPendingRecall ? 'Associative Semantic Memory' : 'Deterministic Key-Value Fact'}
              </span>
              <span className="text-[10px] font-sans px-2 py-0.5 rounded-full bg-white/[0.04] border border-white/[0.06] text-slate-300">
                {isPendingRecall ? 'Vector embedding' : 'Local encrypted'}
              </span>
            </div>
            <p className="text-text-muted text-[11px] leading-relaxed">
              {isPendingRecall
                ? 'High-dimensional vector embeddings for long-term associative recall across workspace sessions.'
                : 'Exact verified assertion stored in encrypted local storage. Injected deterministically into execution context.'}
            </p>
          </div>
        </div>

        {/* Edit Form or Read View */}
        {isEditing ? (
          <div className="space-y-3">
            <div>
              <label htmlFor="edit-title" className="block text-[11px] font-semibold text-text-secondary uppercase mb-1">
                Title / Key
              </label>
              <input
                id="edit-title"
                type="text"
                value={editedTitle}
                onChange={(e) => setEditedTitle(e.target.value)}
                className="w-full px-3 py-2 text-xs rounded-lg bg-surface-sunken border border-border-subtle text-text-primary focus:outline-none focus:border-accent-primary"
              />
            </div>
            <div>
              <label htmlFor="edit-content" className="block text-[11px] font-semibold text-text-secondary uppercase mb-1">
                Content / Remembered Value
              </label>
              <textarea
                id="edit-content"
                rows={4}
                value={editedContent}
                onChange={(e) => setEditedContent(e.target.value)}
                className="w-full px-3 py-2 text-xs rounded-lg bg-surface-sunken border border-border-subtle text-text-primary focus:outline-none focus:border-accent-primary resize-none leading-relaxed"
              />
            </div>
          </div>
        ) : (
          <div className="p-3.5 rounded-lg bg-surface-raised border border-border-subtle space-y-2">
            <div className="flex items-center gap-2">
              {categoryIcons[item.category]}
              <span className="font-semibold text-sm text-text-primary">{item.title}</span>
            </div>
            <p className="text-text-secondary leading-relaxed whitespace-pre-wrap text-xs">
              {item.content}
            </p>
          </div>
        )}

        {/* Metadata Details Grid */}
        <div className="grid grid-cols-2 gap-2.5 font-mono text-[11px]">
          <div className="p-2.5 rounded bg-surface-sunken border border-border-subtle flex flex-col gap-1">
            <span className="text-[10px] text-text-muted uppercase flex items-center gap-1.5">
              <Calendar className="w-3 h-3 text-text-muted" />
              <span>Learned Date</span>
            </span>
            <span className="text-text-primary">
              {new Date(item.createdAt).toLocaleDateString([], {
                year: 'numeric',
                month: 'short',
                day: 'numeric',
              })}
            </span>
          </div>

          <div className="p-2.5 rounded bg-surface-sunken border border-border-subtle flex flex-col gap-1">
            <span className="text-[10px] text-text-muted uppercase flex items-center gap-1.5">
              <Clock className="w-3 h-3 text-text-muted" />
              <span>Last Synchronized</span>
            </span>
            <span className="text-text-primary">
              {new Date(item.updatedAt).toLocaleTimeString([], {
                hour: '2-digit',
                minute: '2-digit',
                second: '2-digit',
              })}
            </span>
          </div>

          <div className="p-2.5 rounded bg-surface-sunken border border-border-subtle flex flex-col gap-1">
            <span className="text-[10px] text-text-muted uppercase">Confidence Level</span>
            <div className="flex items-center gap-2">
              <div className="flex-1 h-1.5 bg-surface-raised rounded-full overflow-hidden">
                <div
                  className="h-full bg-accent-primary rounded-full"
                  style={{ width: `${Math.round((item.confidence ?? 0.95) * 100)}%` }}
                />
              </div>
              <span className="text-text-primary font-bold text-[10px]">
                {Math.round((item.confidence ?? 0.95) * 100)}%
              </span>
            </div>
          </div>

          <div className="p-2.5 rounded bg-surface-sunken border border-border-subtle flex flex-col gap-1">
            <span className="text-[10px] text-text-muted uppercase">Record Origin</span>
            <span className="text-text-primary truncate">
              {item.sourceTaskId ? `Task #${item.sourceTaskId}` : 'Direct User Preference'}
            </span>
          </div>
        </div>
      </div>
    </Dialog>
  );
};

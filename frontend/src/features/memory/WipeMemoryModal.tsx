import React, { useState } from 'react';
import { Dialog } from '@/components/primitives/Dialog/Dialog';
import { Button } from '@/components/primitives/Button/Button';
import { MemoryCategory } from '@/types/memory';
import { AlertTriangle, Trash2 } from 'lucide-react';

interface WipeMemoryModalProps {
  isOpen: boolean;
  onClose: () => void;
  category: MemoryCategory | 'all';
  itemCount: number;
  onConfirmWipe: (category: MemoryCategory | 'all') => Promise<void>;
}

export const WipeMemoryModal: React.FC<WipeMemoryModalProps> = ({
  isOpen,
  onClose,
  category,
  itemCount,
  onConfirmWipe,
}) => {
  const [confirmText, setConfirmText] = useState('');
  const [isWiping, setIsWiping] = useState(false);

  React.useEffect(() => {
    if (isOpen) {
      setConfirmText('');
      setIsWiping(false);
    }
  }, [isOpen]);

  const categoryLabels: Record<MemoryCategory | 'all', string> = {
    all: 'All Retained Knowledge',
    about_you: 'About You',
    work_preferences: 'Work Preferences',
    conversation_preferences: 'Conversation Preferences',
    saved_knowledge: 'Saved Knowledge',
  };

  const handleWipe = async () => {
    if (confirmText.toUpperCase() !== 'FORGET') return;
    setIsWiping(true);
    try {
      await onConfirmWipe(category);
      onClose();
    } finally {
      setIsWiping(false);
    }
  };

  return (
    <Dialog
      isOpen={isOpen}
      onClose={onClose}
      isDestructive
      title={`Erase ${categoryLabels[category]}`}
      description="This action permanently purges memories from local encrypted storage and cannot be undone."
      footer={
        <div className="flex items-center justify-between w-full">
          <Button variant="ghost" size="sm" onClick={onClose} disabled={isWiping}>
            Cancel
          </Button>
          <Button
            variant="destructive"
            size="sm"
            onClick={handleWipe}
            disabled={isWiping || confirmText.toUpperCase() !== 'FORGET'}
          >
            <Trash2 className="w-3.5 h-3.5 mr-1.5" />
            <span>{isWiping ? 'Erasing...' : 'Permanently Erase'}</span>
          </Button>
        </div>
      }
    >
      <div className="space-y-4 py-1 text-xs">
        <div className="p-3 rounded-lg bg-status-danger/10 border border-status-danger/30 flex items-start gap-2.5 text-status-danger">
          <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5" />
          <div className="flex flex-col gap-0.5">
            <span className="font-semibold text-xs">Destructive Memory Purge</span>
            <p className="text-[11px] leading-relaxed opacity-90">
              You are about to delete <strong className="underline">{itemCount} memory {itemCount === 1 ? 'record' : 'records'}</strong> in category <strong className="capitalize">{categoryLabels[category]}</strong>. A.U.R.A. will no longer consider these facts during planning or execution.
            </p>
          </div>
        </div>

        <div>
          <label htmlFor="confirm-forget-input" className="block text-[11px] font-semibold text-text-secondary uppercase mb-1.5">
            Type <span className="font-mono text-status-danger font-bold">FORGET</span> to confirm:
          </label>
          <input
            id="confirm-forget-input"
            type="text"
            placeholder="FORGET"
            value={confirmText}
            onChange={(e) => setConfirmText(e.target.value)}
            className="w-full px-3 py-2 text-xs font-mono uppercase tracking-wider rounded-lg bg-surface-sunken border border-border-subtle text-text-primary focus:outline-none focus:border-status-danger"
          />
        </div>
      </div>
    </Dialog>
  );
};

import React, { useState } from 'react';
import { Dialog } from '@/components/primitives/Dialog/Dialog';
import { Button } from '@/components/primitives/Button/Button';
import { Input } from '@/components/primitives/Input/Input';
import { Paperclip, FileText, Image } from 'lucide-react';

export interface AttachmentModalProps {
  isOpen: boolean;
  onClose: () => void;
  onAttachPath: (path: string) => void;
}

export const AttachmentModal: React.FC<AttachmentModalProps> = ({
  isOpen,
  onClose,
  onAttachPath,
}) => {
  const [customPath, setCustomPath] = useState('');
  const [error, setError] = useState('');

  const samplePaths = [
    { label: 'Q3 Financial Review (PDF)', path: 'C:\\Users\\User\\Downloads\\Q3_Financial_Review.pdf', type: 'doc' },
    { label: 'Database Backup (ZIP)', path: 'C:\\Users\\User\\Downloads\\old_database_backup_2025.zip', type: 'archive' },
    { label: 'System Screenshot (PNG)', path: 'C:\\Users\\User\\Pictures\\desktop_error.png', type: 'image' },
  ];

  const handleSelectSample = (path: string) => {
    onAttachPath(path);
    onClose();
  };

  const handleAttachCustom = () => {
    const trimmed = customPath.trim();
    if (!trimmed) {
      setError('Please provide a valid local file path.');
      return;
    }
    if (!/^[a-zA-Z]:\\/.test(trimmed)) {
      setError('Please enter an absolute Windows filesystem path (e.g., C:\\Users\\...)');
      return;
    }
    setError('');
    onAttachPath(trimmed);
    setCustomPath('');
    onClose();
  };

  return (
    <Dialog
      isOpen={isOpen}
      onClose={onClose}
      title="Attach Local File or Screenshot"
      description="Reference host documents, images, or archives for A.U.R.A. to inspect."
      footer={
        <>
          <Button variant="ghost" onClick={onClose}>
            Cancel
          </Button>
          <Button variant="primary" onClick={handleAttachCustom}>
            Attach Local Path
          </Button>
        </>
      }
    >
      <div className="flex flex-col gap-4 text-xs">
        {/* Local File Sandbox Banner */}
        <div className="p-3 rounded-lg bg-surface-sunken border border-border-subtle flex flex-col gap-1.5">
          <div className="flex items-center gap-2">
            <span className="text-[10px] font-mono text-slate-400 bg-white/[0.04] px-2 py-0.5 rounded border border-white/[0.06]">Local File Reference</span>
            <span className="font-semibold text-text-primary text-xs">Workstation Path Integration</span>
          </div>
          <p className="text-text-secondary leading-relaxed text-[11px]">
            Direct Windows file dialogs connect to the local Python control plane. File attachment passes canonical local file paths directly into the execution context.
          </p>
        </div>

        {/* Quick Sample Attachments */}
        <div className="flex flex-col gap-2">
          <span className="text-[11px] font-semibold text-text-secondary uppercase tracking-wider">
            Quick Local Test Documents
          </span>
          <div className="space-y-1.5">
            {samplePaths.map((item) => (
              <div
                key={item.path}
                onClick={() => handleSelectSample(item.path)}
                className="p-2.5 rounded-lg border border-border-subtle bg-surface-sunken/60 hover:bg-surface-raised hover:border-border-medium cursor-pointer transition-colors flex items-center justify-between"
              >
                <div className="flex items-center gap-2.5 truncate">
                  {item.type === 'image' ? (
                    <Image className="w-4 h-4 text-agent-comm shrink-0" />
                  ) : (
                    <FileText className="w-4 h-4 text-agent-file shrink-0" />
                  )}
                  <div className="flex flex-col truncate">
                    <span className="text-xs font-medium text-text-primary">{item.label}</span>
                    <span className="text-[10px] font-mono text-text-muted truncate">{item.path}</span>
                  </div>
                </div>

                <Button size="sm" variant="ghost">Select</Button>
              </div>
            ))}
          </div>
        </div>

        {/* Custom Path Input */}
        <div className="flex flex-col gap-1.5 pt-2 border-t border-border-subtle">
          <label className="text-[11px] font-semibold text-text-secondary uppercase tracking-wider">
            Or Enter Host File Path
          </label>
          <Input
            placeholder="C:\Users\Username\Documents\data.xlsx"
            value={customPath}
            onChange={(e) => {
              setCustomPath(e.target.value);
              setError('');
            }}
            error={error}
            leftIcon={<Paperclip className="w-3.5 h-3.5" />}
          />
        </div>
      </div>
    </Dialog>
  );
};

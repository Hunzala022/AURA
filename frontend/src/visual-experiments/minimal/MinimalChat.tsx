import React, { useState } from 'react';
import {
  CheckCircle2,
  Send,
  Paperclip,
  Mic,
  AlertTriangle,
  ChevronDown,
  ChevronUp,
} from 'lucide-react';

export const MinimalChat: React.FC = () => {
  const [showTech, setShowTech] = useState(false);
  const [decision, setDecision] = useState<'pending' | 'approved' | 'denied'>('pending');

  return (
    <div className="flex flex-col h-[calc(100vh-10rem)] max-w-2xl mx-auto px-4 py-4 space-y-6 text-zinc-100 font-sans">
      {/* Header */}
      <div className="flex items-center justify-between pb-3 border-b border-zinc-800 text-xs text-zinc-400">
        <div>
          <span className="font-semibold text-zinc-200">Conversation</span>
          <span className="text-zinc-600 mx-2">•</span>
          <span>Downloads Organization & Cleanup</span>
        </div>
        <span className="font-mono text-[11px] text-zinc-400">DIRECTION C: MINIMAL</span>
      </div>

      {/* Editorial Dialogue Stream */}
      <div className="flex-1 overflow-y-auto space-y-6 pr-2">
        {/* User Line */}
        <div className="space-y-1">
          <div className="flex items-center gap-2 text-xs text-zinc-400">
            <span className="font-semibold text-zinc-200">You</span>
            <span>10:41 AM</span>
          </div>
          <p className="text-sm text-zinc-200 leading-relaxed pl-3 border-l-2 border-zinc-700">
            Downloads folder check kro, unorganized files categorize krdo aur purani database backup archive delete krdo.
          </p>
        </div>

        {/* A.U.R.A. Line */}
        <div className="space-y-4">
          <div className="flex items-center gap-2 text-xs text-zinc-400">
            <span className="font-semibold text-zinc-100">A.U.R.A.</span>
            <span>10:41 AM</span>
            <span className="text-[10px] font-mono text-zinc-400 bg-zinc-900 px-1.5 py-0.5 rounded">
              File & OS Specialist
            </span>
          </div>

          <div className="pl-3 border-l-2 border-zinc-600 space-y-3">
            <p className="text-sm text-zinc-300 leading-relaxed">
              Downloads directory inspect krli hai. 12 files ko quarterly folders me organize kiya ja raha hai.
            </p>

            {/* Typographic Execution Ledger Stream */}
            <div className="py-2 space-y-2 font-mono text-xs text-zinc-400">
              <div className="flex items-center gap-2">
                <span className="text-emerald-400">✓</span>
                <span className="text-zinc-500">10:41</span>
                <span className="text-zinc-300">Scanned NTFS directory structure</span>
              </div>
              <div className="flex items-center gap-2">
                <span className="text-emerald-400">✓</span>
                <span className="text-zinc-500">10:42</span>
                <span className="text-zinc-300">Created quarterly target directory: 2026/Q1</span>
              </div>
              <div className="flex items-center gap-2">
                <span className="text-cyan-400 animate-spin">●</span>
                <span className="text-zinc-500">10:42</span>
                <span className="text-zinc-200 font-semibold">Moving 12 documents to target destinations</span>
              </div>
            </div>

            {/* Decisive High-Risk Human Approval Statement */}
            {decision === 'pending' ? (
              <div className="p-4 rounded-xl bg-zinc-900 border border-amber-500/40 space-y-3">
                <div className="flex items-center gap-2 text-xs font-semibold text-amber-400">
                  <AlertTriangle className="w-4 h-4" />
                  <span>Approval required: Delete backup archive</span>
                </div>

                <div className="space-y-1 text-xs text-zinc-300 leading-relaxed">
                  <p>
                    A.U.R.A. will delete <code className="font-mono text-amber-200">old_database_backup_2025.zip</code> (2.44 GB).
                  </p>
                  <p className="text-zinc-400 text-[11px]">
                    This action will permanently erase the file from your local disk. It cannot be recovered from the Recycle Bin.
                  </p>
                </div>

                {/* Progressive Technical Details */}
                <div>
                  <button
                    onClick={() => setShowTech(!showTech)}
                    className="text-[11px] text-zinc-400 hover:text-zinc-200 flex items-center gap-1 font-mono transition-colors"
                  >
                    {showTech ? <ChevronUp className="w-3 h-3" /> : <ChevronDown className="w-3 h-3" />}
                    {showTech ? 'Hide technical details' : 'Show technical details'}
                  </button>

                  {showTech && (
                    <div className="mt-2 p-2.5 rounded bg-zinc-950 border border-zinc-800 text-[11px] font-mono text-zinc-400 space-y-0.5">
                      <div>Target Path: C:\Users\User\Downloads\old_database_backup_2025.zip</div>
                      <div>Risk Rule: POLICY_DELETE_HIGH_TIER</div>
                      <div>Sandbox: Deterministic Local Python Subprocess</div>
                    </div>
                  )}
                </div>

                {/* Decisive Action Buttons */}
                <div className="flex items-center gap-3 pt-1">
                  <button
                    onClick={() => setDecision('approved')}
                    className="px-4 py-2 rounded-lg bg-zinc-100 hover:bg-white text-zinc-950 text-xs font-semibold tracking-tight transition-colors"
                  >
                    Authorize Deletion
                  </button>
                  <button
                    onClick={() => setDecision('denied')}
                    className="px-4 py-2 rounded-lg bg-zinc-800 hover:bg-zinc-700 text-zinc-300 text-xs transition-colors"
                  >
                    Cancel
                  </button>
                </div>
              </div>
            ) : decision === 'approved' ? (
              <div className="p-3 rounded-lg bg-emerald-500/10 border border-emerald-500/30 text-xs text-emerald-400 flex items-center gap-2">
                <CheckCircle2 className="w-4 h-4" />
                <span>Deletion authorized. File permanently removed from disk.</span>
              </div>
            ) : (
              <div className="p-3 rounded-lg bg-zinc-900 text-xs text-zinc-400">
                Action cancelled. Archive file preserved on disk.
              </div>
            )}
          </div>
        </div>
      </div>

      {/* Multimodal Prompt Bar */}
      <div className="pt-2 border-t border-zinc-900">
        <div className="flex items-center bg-zinc-900 border border-zinc-800 rounded-xl p-1.5 shadow-sm">
          <button className="p-2 text-zinc-400 hover:text-zinc-200 transition-colors">
            <Paperclip className="w-4 h-4" />
          </button>
          <input
            type="text"
            placeholder="Reply or instruct in Roman Urdu or English..."
            className="flex-1 bg-transparent px-2.5 py-1 text-sm text-zinc-100 placeholder-zinc-500 focus:outline-none"
          />
          <button className="p-2 text-zinc-400 hover:text-zinc-200 transition-colors mr-1">
            <Mic className="w-4 h-4" />
          </button>
          <button className="p-2 bg-zinc-100 hover:bg-white text-zinc-950 rounded-lg transition-colors">
            <Send className="w-4 h-4" />
          </button>
        </div>
      </div>
    </div>
  );
};

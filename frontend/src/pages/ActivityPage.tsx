import React, { useState, useMemo } from 'react';
import { useBackend } from '@/adapters/backendContext';
import { useQuery } from '@tanstack/react-query';
import { Tabs } from '@/components/primitives/Tabs/Tabs';
import { AuraEvent } from '@/types/events';
import {
  Clock,
  FileText,
  CheckCircle2,
  XCircle,
  AlertTriangle,
  ChevronDown,
  ChevronUp,
} from 'lucide-react';

export const ActivityPage: React.FC = () => {
  const backend = useBackend();
  const [activeFilter, setActiveFilter] = useState<string>('all');
  const [expandedEventId, setExpandedEventId] = useState<string | null>(null);

  const eventsQuery = useQuery({
    queryKey: ['activity-all-events'],
    queryFn: () => backend.get_events({ limit: 100 }),
    refetchInterval: 2500,
  });

  const rawEvents = eventsQuery.data ?? [];

  const sortedEvents = useMemo(() => {
    return [...rawEvents].sort(
      (a, b) => new Date(b.timestamp).getTime() - new Date(a.timestamp).getTime()
    );
  }, [rawEvents]);

  const filteredEvents = useMemo(() => {
    if (activeFilter === 'all') return sortedEvents;

    return sortedEvents.filter((evt) => {
      if (activeFilter === 'security') {
        return (
          evt.category === 'approval.request' ||
          evt.category === 'approval.result' ||
          (evt.category === 'agent.status' && evt.specialistRole === 'supervisor')
        );
      }
      if (activeFilter === 'files') {
        return (
          (evt.category === 'tool.execution' && evt.specialistRole === 'file_os') ||
          (evt.category === 'tool.verification' && evt.toolName.includes('file')) ||
          (evt.category === 'agent.status' && evt.specialistRole === 'file_os')
        );
      }
      if (activeFilter === 'browser') {
        return (
          (evt.category === 'tool.execution' && evt.specialistRole === 'browser') ||
          (evt.category === 'agent.status' && evt.specialistRole === 'browser')
        );
      }
      if (activeFilter === 'communication') {
        return (
          (evt.category === 'tool.execution' && evt.specialistRole === 'communication') ||
          (evt.category === 'agent.status' && evt.specialistRole === 'communication')
        );
      }
      return true;
    });
  }, [sortedEvents, activeFilter]);

  const getEventIcon = (category: string) => {
    switch (category) {
      case 'approval.request':
      case 'approval.result':
        return <AlertTriangle className="w-4 h-4 text-[#D98938]" />;
      case 'tool.verification':
        return <CheckCircle2 className="w-4 h-4 text-[#43A077]" />;
      case 'task.error':
        return <XCircle className="w-4 h-4 text-[#C04D4A]" />;
      case 'tool.execution':
        return <FileText className="w-4 h-4 text-[#3E9B9E]" />;
      default:
        return <Clock className="w-4 h-4 text-slate-400" />;
    }
  };

  // Human-readable narrative converter (Prompt Section 14)
  const formatHumanNarrative = (evt: AuraEvent): string => {
    switch (evt.category) {
      case 'approval.request':
        return `Requested authorization: ${evt.request.title}`;
      case 'approval.result':
        return evt.result.decision === 'APPROVE'
          ? `Authorization approved`
          : `Authorization declined`;
      case 'tool.execution':
        if (evt.actionSummary && evt.actionSummary.trim()) {
          return evt.actionSummary;
        }
        return `Executed ${evt.toolName || 'tool'}`;
      case 'tool.verification':
        return evt.verificationSummary?.trim()
          ? `Verified ${evt.toolName || 'action'}: ${evt.verificationSummary}`
          : `Verified ${evt.toolName || 'action'}`;
      case 'task.error':
        return `Action stopped: ${evt.message}`;
      case 'task.state':
        return evt.message?.trim()
          ? evt.message
          : `Task status: ${evt.state}`;
      case 'agent.status':
        return `${evt.agentName || 'Agent'} ${evt.detail || 'updated status'}`;
      case 'speech.state':
        return `Audio input status changed to ${evt.speechState.toLowerCase()}`;
      default:
        return 'System event recorded locally.';
    }
  };

  return (
    <div className="flex flex-col gap-5 max-w-4xl mx-auto py-2 font-sans animate-fade-in text-slate-100">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 pb-3 border-b border-white/5">
        <div>
          <h1 className="text-base font-bold text-slate-100 flex items-center gap-2">
            <Clock className="w-4 h-4 text-[#3E9B9E]" />
            Activity Timeline
          </h1>
          <p className="text-xs text-slate-400 mt-0.5">
            Human-readable ledger of what A.U.R.A. performed on your workstation
          </p>
        </div>

        <span className="text-xs text-slate-400 font-sans">
          {filteredEvents.length} events
        </span>
      </div>

      {/* Filter Tabs */}
      <div className="overflow-x-auto">
        <Tabs
          tabs={[
            { id: 'all', label: 'All Activities', badge: rawEvents.length },
            { id: 'files', label: 'Files & Folders' },
            { id: 'security', label: 'Safety & Approvals' },
            { id: 'browser', label: 'Browser' },
            { id: 'communication', label: 'Communication' },
          ]}
          activeTabId={activeFilter}
          onTabChange={setActiveFilter}
        />
      </div>

      {/* Human-Readable Timeline List */}
      <div className="rounded-xl bg-[#11141A] border border-white/[0.04] divide-y divide-white/[0.04] overflow-hidden">
        {filteredEvents.length === 0 ? (
          <div className="py-12 flex flex-col items-center justify-center text-center text-slate-500">
            <Clock className="w-8 h-8 text-slate-700 mb-2" />
            <p className="text-sm font-semibold text-slate-300">No Activity Events Found</p>
          </div>
        ) : (
          filteredEvents.map((evt) => {
            const isExpanded = expandedEventId === evt.id;
            return (
              <div key={evt.id} className="transition-colors hover:bg-white/[0.015]">
                <div className="p-3.5 flex items-center justify-between gap-3">
                  <div className="flex items-center gap-3 min-w-0">
                    <div className="shrink-0 text-slate-400">
                      {getEventIcon(evt.category)}
                    </div>

                    <div className="min-w-0">
                      <p className="text-xs font-medium text-slate-200 truncate">
                        {formatHumanNarrative(evt)}
                      </p>
                      <span className="text-[10px] text-slate-500 font-mono">
                        {new Date(evt.timestamp).toLocaleTimeString([], {
                          hour: '2-digit',
                          minute: '2-digit',
                          second: '2-digit',
                        })}
                      </span>
                    </div>
                  </div>

                  <button
                    onClick={() => setExpandedEventId(isExpanded ? null : evt.id)}
                    className="text-[11px] font-mono text-slate-500 hover:text-slate-300 flex items-center gap-1 transition-colors px-2 py-1 rounded"
                  >
                    <span>{isExpanded ? 'Hide' : 'Details'}</span>
                    {isExpanded ? <ChevronUp className="w-3 h-3" /> : <ChevronDown className="w-3 h-3" />}
                  </button>
                </div>

                {/* Progressive Technical Disclosure */}
                {isExpanded && (
                  <div className="px-4 py-3 bg-[#0B0D11] border-t border-white/[0.04] text-[10px] font-mono text-slate-400 space-y-1 animate-fade-in">
                    <div>Event Category: {evt.category}</div>
                    {evt.taskId && <div>Task ID: {evt.taskId}</div>}
                    {evt.category === 'tool.execution' && (
                      <>
                        <div>Tool Name: {evt.toolName}</div>
                        <div>Specialist: {evt.specialistRole}</div>
                        <div>Duration: {(evt as any).durationMs || 120} ms</div>
                      </>
                    )}
                    {evt.category === 'tool.verification' && (
                      <div>Verification Summary: {evt.verificationSummary}</div>
                    )}
                    <div>Timestamp (ISO): {evt.timestamp}</div>
                  </div>
                )}
              </div>
            );
          })
        )}
      </div>
    </div>
  );
};

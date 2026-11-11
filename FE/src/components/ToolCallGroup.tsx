import React, { useState, useEffect, useRef } from 'react';
import { ChevronDown, ChevronRight, Loader2, Check } from 'lucide-react';
import { ToolCallBadge } from './ToolCallBadge';
import { ToolCallState, ArtifactItem } from '../types';

interface ToolCallGroupProps {
  toolCalls: Record<number, ToolCallState>;
  isStreaming: boolean;
  onOpenArtifact?: (artifact: ArtifactItem) => void;
  apiBase?: string;
  threadId?: string;
}

export const ToolCallGroup: React.FC<ToolCallGroupProps> = ({
  toolCalls,
  isStreaming,
  onOpenArtifact,
  apiBase,
  threadId,
}) => {
  const [isExpanded, setIsExpanded] = useState(false);
  const prevStreamingRef = useRef(isStreaming);
  const collapseTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  const entries = Object.values(toolCalls).filter(Boolean);
  const total = entries.length;
  const completedCount = entries.filter((tc) => tc.status === 'completed').length;
  const hasActive = entries.some((tc) => tc.status === 'executing' || tc.status === 'calling');
  const allCompleted = total > 0 && completedCount === total;

  useEffect(() => {
    if (isStreaming && hasActive) {
      setIsExpanded(true);
      if (collapseTimerRef.current) {
        clearTimeout(collapseTimerRef.current);
        collapseTimerRef.current = null;
      }
    }
  }, [isStreaming, hasActive]);

  useEffect(() => {
    if (allCompleted && prevStreamingRef.current && !hasActive) {
      collapseTimerRef.current = setTimeout(() => {
        setIsExpanded(false);
        collapseTimerRef.current = null;
      }, 900);
    }
    prevStreamingRef.current = isStreaming;

    return () => {
      if (collapseTimerRef.current) {
        clearTimeout(collapseTimerRef.current);
      }
    };
  }, [allCompleted, isStreaming, hasActive]);

  if (total === 0) return null;

  const getSummary = () => {
    if (total === 1) {
      const tc = entries[0];
      const name = tc.name || 'tool';
      return tc.status === 'completed'
        ? `Used ${name}`
        : `Using ${name}…`;
    }
    if (allCompleted) {
      return `Used ${total} tools`;
    }
    return `Using tools (${completedCount}/${total})…`;
  };

  return (
    <div className="my-1 font-sans">
      <button
        type="button"
        onClick={() => setIsExpanded(!isExpanded)}
        className="inline-flex items-center gap-1.5 py-1 text-xs font-medium text-[#5b5950] hover:text-[#141413] transition-colors focus:outline-none cursor-pointer"
      >
        {hasActive ? (
          <Loader2 className="w-3.5 h-3.5 text-[#c96442] animate-spin shrink-0" />
        ) : (
          <Check className="w-3.5 h-3.5 text-[#8a8780] shrink-0" />
        )}
        <span>{getSummary()}</span>
        {isExpanded ? (
          <ChevronDown className="w-3.5 h-3.5 text-[#8a8780]" />
        ) : (
          <ChevronRight className="w-3.5 h-3.5 text-[#8a8780]" />
        )}
      </button>

      {isExpanded && (
        <div className="mt-1 pl-3.5 border-l-2 border-[#DCD4C2] space-y-1.5">
          {entries.map((tc, idx) => (
            <ToolCallBadge
              key={tc.id || idx}
              toolCall={tc}
              onOpenArtifact={onOpenArtifact}
              apiBase={apiBase}
              threadId={threadId}
            />
          ))}
        </div>
      )}
    </div>
  );
};

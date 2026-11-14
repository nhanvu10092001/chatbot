/**
 * @license
 * SPDX-License-Identifier: Apache-2.0
 */

import React, { useState, useEffect, useRef, useMemo } from 'react';
import {
  Brain,
  ChevronDown,
  ChevronRight,
  Copy,
  Check,
  Loader2,
} from 'lucide-react';
import MarkdownRenderer from '../MarkdownRenderer';
import { ToolCallBadge } from '../ToolCallBadge';
import { AgentStep, ThinkingStep, ToolCallStep, ToolCallState, ArtifactItem } from '../../types';

interface AgentProcessPanelProps {
  steps?: AgentStep[];
  legacyThinking?: string;
  legacyToolCalls?: Record<number, ToolCallState>;
  isStreaming?: boolean;
  hasContent?: boolean;
  onOpenArtifact?: (artifact: ArtifactItem) => void;
  apiBase?: string;
  threadId?: string;
}

export const AgentProcessPanel: React.FC<AgentProcessPanelProps> = ({
  steps,
  legacyThinking,
  legacyToolCalls,
  isStreaming = false,
  hasContent = false,
  onOpenArtifact,
  apiBase,
  threadId,
}) => {
  // Normalize steps to support backward compatibility with legacy thinking & toolCalls
  const normalizedSteps: AgentStep[] = useMemo(() => {
    if (steps && steps.length > 0) {
      return steps;
    }
    const fallback: AgentStep[] = [];
    if (legacyToolCalls && typeof legacyToolCalls === 'object') {
      const keys = Object.keys(legacyToolCalls)
        .map(Number)
        .sort((a, b) => a - b);
      for (const k of keys) {
        const tc = legacyToolCalls[k];
        if (tc) {
          fallback.push({
            id: `legacy-tool-${k}`,
            type: 'tool_call',
            toolIndex: k,
            toolCall: tc,
            status: tc.status || 'completed',
          });
        }
      }
    }
    if (legacyThinking && legacyThinking.trim().length > 0) {
      fallback.push({
        id: 'legacy-thinking',
        type: 'thinking',
        content: legacyThinking,
        status: 'completed',
      });
    }
    return fallback;
  }, [steps, legacyThinking, legacyToolCalls]);

  const totalSteps = normalizedSteps.length;
  const toolSteps = useMemo(
    () =>
      normalizedSteps.filter(
        (s): s is ToolCallStep => s.type === 'tool_call'
      ),
    [normalizedSteps]
  );
  const thinkingSteps = useMemo(
    () =>
      normalizedSteps.filter(
        (s): s is ThinkingStep => s.type === 'thinking'
      ),
    [normalizedSteps]
  );

  const toolCount = toolSteps.length;
  const hasThinking = thinkingSteps.length > 0;
  const hasActiveTool = toolSteps.some(
    (t) => t.status === 'executing' || t.status === 'calling'
  );

  // Active processing state: still streaming and main prose has not arrived yet
  const isActivelyProcessing = isStreaming && !hasContent;

  const [isExpanded, setIsExpanded] = useState<boolean>(isActivelyProcessing);
  const userManuallyToggledRef = useRef<boolean>(false);
  const [copiedStepIdx, setCopiedStepIdx] = useState<number | null>(null);
  const activeThinkingScrollRef = useRef<HTMLDivElement>(null);

  // Live timer tracking
  const startTimeRef = useRef<number>(Date.now());
  const [elapsed, setElapsed] = useState<number>(0);
  const finalDurationRef = useRef<number | null>(null);

  useEffect(() => {
    if (isActivelyProcessing) {
      const interval = setInterval(() => {
        setElapsed(
          Math.max(0.1, Number(((Date.now() - startTimeRef.current) / 1000).toFixed(1)))
        );
      }, 100);
      return () => clearInterval(interval);
    } else {
      if (finalDurationRef.current === null && elapsed > 0) {
        finalDurationRef.current = elapsed;
      }
    }
  }, [isActivelyProcessing, elapsed]);

  // Smart Auto-expand / Auto-collapse transitions (matching tools behavior)
  useEffect(() => {
    if (userManuallyToggledRef.current) return;

    if (isActivelyProcessing) {
      setIsExpanded(true);
    } else if (hasContent) {
      // Auto-collapse when answer prose starts arriving
      setIsExpanded(false);
    }
  }, [isActivelyProcessing, hasContent]);

  // Auto-scroll thinking step container to bottom as tokens stream
  const activeThinkingContent = thinkingSteps[thinkingSteps.length - 1]?.content;
  useEffect(() => {
    if (isExpanded && isActivelyProcessing && activeThinkingScrollRef.current) {
      activeThinkingScrollRef.current.scrollTop =
        activeThinkingScrollRef.current.scrollHeight;
    }
  }, [activeThinkingContent, isExpanded, isActivelyProcessing]);

  if (totalSteps === 0) return null;

  // Compute header summary label
  const getHeaderSummary = () => {
    const duration = finalDurationRef.current ?? (elapsed > 0 ? elapsed : null);
    const durationStr = duration !== null ? `${duration}s` : '';

    if (isActivelyProcessing) {
      const lastStep = normalizedSteps[normalizedSteps.length - 1];
      if (lastStep?.type === 'tool_call') {
        const name = lastStep.toolCall?.name || 'tool';
        return `Using ${name}… ${durationStr ? `(${durationStr})` : ''}`;
      }
      return `Thinking… ${durationStr ? `(${durationStr})` : ''}`;
    }

    if (hasThinking && toolCount > 0) {
      const toolText = `${toolCount} ${toolCount === 1 ? 'tool' : 'tools'}`;
      if (durationStr) {
        return `Thought for ${durationStr} · Used ${toolText}`;
      }
      return `Thought and used ${toolText}`;
    }

    if (hasThinking) {
      return durationStr ? `Thought for ${durationStr}` : 'Thought';
    }

    if (toolCount > 0) {
      const toolText = `${toolCount} ${toolCount === 1 ? 'tool' : 'tools'}`;
      return `Used ${toolText}`;
    }

    return 'Processed reasoning and actions';
  };

  const handleCopyThinking = async (content: string, idx: number, e?: React.MouseEvent) => {
    if (e) e.stopPropagation();
    try {
      await navigator.clipboard.writeText(content);
      setCopiedStepIdx(idx);
      setTimeout(() => setCopiedStepIdx(null), 2000);
    } catch {
      // ignore
    }
  };

  const multipleThinkingPhases = thinkingSteps.length > 1;
  let thinkingPhaseCounter = 0;

  return (
    <div className="my-1.5 font-sans">
      {/* Header toggle button - clean, unboxed, matching ToolCallGroup */}
      <button
        type="button"
        onClick={() => {
          userManuallyToggledRef.current = true;
          setIsExpanded(!isExpanded);
        }}
        className="inline-flex items-center gap-1.5 py-1 text-xs font-medium text-[#5b5950] dark:text-[#a8a59e] hover:text-[#141413] dark:hover:text-[#f0eee6] transition-colors focus:outline-none cursor-pointer"
        aria-expanded={isExpanded}
      >
        {isActivelyProcessing || hasActiveTool ? (
          <Loader2 className="w-3.5 h-3.5 text-[#c96442] animate-spin shrink-0" />
        ) : hasThinking ? (
          <Brain className="w-3.5 h-3.5 text-[#8a8780] shrink-0" />
        ) : (
          <Check className="w-3.5 h-3.5 text-[#8a8780] shrink-0" />
        )}

        <span>{getHeaderSummary()}</span>

        {isExpanded ? (
          <ChevronDown className="w-3.5 h-3.5 text-[#8a8780] shrink-0" />
        ) : (
          <ChevronRight className="w-3.5 h-3.5 text-[#8a8780] shrink-0" />
        )}
      </button>

      {/* Indented content area with left border line (thụt dòng vào giống tools, không đóng viền đen) */}
      {isExpanded && (
        <div className="mt-1.5 pl-3.5 border-l-2 border-[#DCD4C2] dark:border-[#383632] space-y-2.5">
          {normalizedSteps.map((step, idx) => {
            if (step.type === 'thinking') {
              thinkingPhaseCounter += 1;
              const phaseNum = thinkingPhaseCounter;
              const isStepStreaming =
                isActivelyProcessing &&
                step.status === 'streaming' &&
                idx === normalizedSteps.length - 1;

              return (
                <div key={step.id || `thinking-${idx}`} className="space-y-1 py-0.5">
                  <div className="flex items-center justify-between text-[11px] font-medium text-[#8a8780] dark:text-[#9e9b94]">
                    <div className="flex items-center gap-1.5">
                      <Brain className="w-3 h-3 text-[#c96442]" />
                      <span>
                        {multipleThinkingPhases
                          ? `Thinking (Phase ${phaseNum})`
                          : 'Thinking'}
                      </span>
                      {isStepStreaming && (
                        <span className="inline-flex items-center gap-1 text-[10px] text-[#c96442]">
                          <span className="size-1.5 rounded-full bg-[#c96442] animate-ping" />
                          <span>streaming</span>
                        </span>
                      )}
                    </div>

                    <button
                      type="button"
                      onClick={(e) => handleCopyThinking(step.content, idx, e)}
                      className="text-[10px] text-[#8a8780] hover:text-[#141413] dark:hover:text-[#f0eee6] transition-colors flex items-center gap-1 cursor-pointer"
                      title="Copy thinking"
                    >
                      {copiedStepIdx === idx ? (
                        <>
                          <Check className="size-2.5 text-emerald-500" />
                          <span className="text-emerald-500">Copied</span>
                        </>
                      ) : (
                        <>
                          <Copy className="size-2.5" />
                          <span>Copy</span>
                        </>
                      )}
                    </button>
                  </div>

                  <div
                    ref={isStepStreaming ? activeThinkingScrollRef : undefined}
                    className="font-serif text-[12.5px] leading-relaxed text-[#5b5950] dark:text-[#b8b5ad] max-h-72 overflow-y-auto pr-1"
                  >
                    <MarkdownRenderer content={step.content} />
                  </div>
                </div>
              );
            }

            // Tool Call Step - rendered seamlessly inline with ToolCallBadge
            return (
              <div key={step.id || `tool-${idx}`}>
                <ToolCallBadge
                  toolCall={step.toolCall}
                  onOpenArtifact={onOpenArtifact}
                  apiBase={apiBase}
                  threadId={threadId}
                />
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
};

export default AgentProcessPanel;

import React, { useState, useEffect, useRef } from 'react';
import { Brain, ChevronDown, ChevronRight, Copy, Check, Sparkles } from 'lucide-react';
import MarkdownRenderer from './MarkdownRenderer';

interface ThinkingPanelProps {
  thinking: string;
  isStreaming?: boolean;
  hasContent?: boolean;
}

export default function ThinkingPanel({
  thinking,
  isStreaming = false,
  hasContent = false,
}: ThinkingPanelProps) {
  // Option 1 (Smart Auto): Auto-expand while thinking streams with no main content yet;
  // auto-collapse once main content prose starts arriving.
  const isActivelyThinking = isStreaming && !hasContent;
  const [isExpanded, setIsExpanded] = useState<boolean>(isActivelyThinking);
  const [copied, setCopied] = useState<boolean>(false);
  const userManuallyToggledRef = useRef<boolean>(false);
  const scrollContainerRef = useRef<HTMLDivElement>(null);

  // Timer tracking
  const startTimeRef = useRef<number>(Date.now());
  const [elapsed, setElapsed] = useState<number>(0);
  const finalDurationRef = useRef<number | null>(null);

  // Tick timer while actively thinking
  useEffect(() => {
    if (isActivelyThinking) {
      const interval = setInterval(() => {
        setElapsed(Math.max(0.1, Number(((Date.now() - startTimeRef.current) / 1000).toFixed(1))));
      }, 100);
      return () => clearInterval(interval);
    } else {
      if (finalDurationRef.current === null && elapsed > 0) {
        finalDurationRef.current = elapsed;
      }
    }
  }, [isActivelyThinking, elapsed]);

  // Smart Auto-expand / Auto-collapse transitions
  useEffect(() => {
    if (userManuallyToggledRef.current) return;

    if (isActivelyThinking) {
      setIsExpanded(true);
    } else if (hasContent) {
      // Auto-collapse when answer prose starts arriving
      setIsExpanded(false);
    }
  }, [isActivelyThinking, hasContent]);

  // Auto-scroll thinking container to bottom as new thinking tokens arrive while open
  useEffect(() => {
    if (isExpanded && isActivelyThinking && scrollContainerRef.current) {
      scrollContainerRef.current.scrollTop = scrollContainerRef.current.scrollHeight;
    }
  }, [thinking, isExpanded, isActivelyThinking]);

  if (!thinking) return null;

  const handleToggle = (e: React.MouseEvent) => {
    e.stopPropagation();
    userManuallyToggledRef.current = true;
    setIsExpanded((prev) => !prev);
  };

  const handleCopy = async (e: React.MouseEvent) => {
    e.stopPropagation();
    try {
      await navigator.clipboard.writeText(thinking);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      // fallback ignore
    }
  };

  const displayTime = finalDurationRef.current ?? (elapsed > 0 ? elapsed : null);

  return (
    <div className="my-2 font-sans select-text">
      {/* Outer Card Container */}
      <div className="rounded-xl border border-[var(--border-main)]/70 bg-[var(--bg-card)]/60 dark:bg-[#1a1917]/50 shadow-xs overflow-hidden transition-all duration-200">
        {/* Accordion Header Bar */}
        <div
          role="button"
          tabIndex={0}
          onClick={handleToggle}
          onKeyDown={(e) => {
            if (e.key === 'Enter' || e.key === ' ') {
              e.preventDefault();
              userManuallyToggledRef.current = true;
              setIsExpanded((v) => !v);
            }
          }}
          className="flex items-center justify-between px-3.5 py-2 cursor-pointer hover:bg-[var(--bg-hover)]/60 transition-colors select-none group"
        >
          {/* Left: Icon + Label + Timer */}
          <div className="flex items-center gap-2 min-w-0">
            <div
              className={`flex size-5 items-center justify-center rounded-md ${
                isActivelyThinking
                  ? 'bg-[#c96442]/15 text-[#c96442]'
                  : 'bg-[var(--bg-primary)] text-[var(--text-secondary)] group-hover:text-[var(--text-primary)]'
              } transition-colors shrink-0`}
            >
              {isActivelyThinking ? (
                <Sparkles className="size-3 animate-spin text-[#c96442]" />
              ) : (
                <Brain className="size-3" />
              )}
            </div>

            <div className="flex items-center gap-2 text-xs font-medium text-[var(--text-secondary)] group-hover:text-[var(--text-primary)] transition-colors truncate">
              {isActivelyThinking ? (
                <span className="flex items-center gap-1.5 text-[#c96442]">
                  <span className="font-semibold">Đang suy nghĩ...</span>
                  {elapsed > 0 && <span className="font-mono text-[11px] opacity-80">({elapsed.toFixed(1)}s)</span>}
                </span>
              ) : (
                <span className="flex items-center gap-1.5">
                  <span>Suy nghĩ</span>
                  {displayTime && (
                    <span className="text-[11px] opacity-75 font-mono">
                      trong {displayTime.toFixed(1)}s
                    </span>
                  )}
                </span>
              )}
            </div>
          </div>

          {/* Right: Copy Button + Chevron Toggle */}
          <div className="flex items-center gap-1 shrink-0 ml-2">
            <button
              type="button"
              onClick={handleCopy}
              className="flex items-center gap-1 px-2 py-0.5 rounded-md text-[11px] font-medium text-[var(--text-secondary)] hover:text-[var(--text-primary)] hover:bg-[var(--bg-primary)] transition-colors cursor-pointer"
              title="Sao chép chuỗi suy nghĩ"
            >
              {copied ? (
                <>
                  <Check className="size-3 text-[#2c6e49]" />
                  <span className="text-[#2c6e49] hidden sm:inline">Đã chép</span>
                </>
              ) : (
                <>
                  <Copy className="size-3" />
                  <span className="hidden sm:inline">Sao chép</span>
                </>
              )}
            </button>

            <div className="flex items-center gap-1 px-1.5 py-0.5 rounded-md text-[11px] text-[var(--text-secondary)] group-hover:text-[var(--text-primary)] transition-colors">
              <span className="hidden md:inline">{isExpanded ? 'Thu gọn' : 'Xổ xuống'}</span>
              {isExpanded ? (
                <ChevronDown className="size-3.5 text-[var(--text-secondary)]" />
              ) : (
                <ChevronRight className="size-3.5 text-[var(--text-secondary)]" />
              )}
            </div>
          </div>
        </div>

        {/* Accordion Content Block (Xổ lên / Xổ xuống) */}
        {isExpanded && (
          <div
            ref={scrollContainerRef}
            className="border-t border-[var(--border-main)]/50 px-4 py-3 max-h-72 overflow-y-auto bg-[var(--bg-primary)]/40 text-[13px] text-[var(--text-secondary)] leading-relaxed font-sans"
          >
            <div className="prose prose-sm dark:prose-invert max-w-none text-[12.5px] leading-relaxed text-[var(--text-secondary)]">
              <MarkdownRenderer content={thinking} />
            </div>
          </div>
        )}
      </div>
    </div>
  );
}

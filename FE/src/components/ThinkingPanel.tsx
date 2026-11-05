import React, { useState } from 'react';
import { ChevronDown, ChevronRight } from 'lucide-react';
import MarkdownRenderer from './MarkdownRenderer';

interface ThinkingPanelProps {
  thinking: string;
}

export default function ThinkingPanel({ thinking }: ThinkingPanelProps) {
  const [isExpanded, setIsExpanded] = useState(false);

  if (!thinking) return null;

  return (
    <div className="mb-2.5 font-sans">
      <button
        type="button"
        onClick={() => setIsExpanded(!isExpanded)}
        className="inline-flex items-center gap-1.5 py-1 text-xs font-medium text-[#5b5950] hover:text-[#141413] transition-colors cursor-pointer"
      >
        <span>Thought process</span>
        {isExpanded ? (
          <ChevronDown className="w-3.5 h-3.5 text-[#8a8780]" />
        ) : (
          <ChevronRight className="w-3.5 h-3.5 text-[#8a8780]" />
        )}
      </button>

      {isExpanded && (
        <div className="mt-1 pl-3.5 border-l-2 border-[#DCD4C2] text-[13.5px] text-[#5b5950] leading-relaxed">
          <MarkdownRenderer content={thinking} />
        </div>
      )}
    </div>
  );
}

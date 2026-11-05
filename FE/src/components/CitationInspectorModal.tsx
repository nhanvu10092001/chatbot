/**
 * @license
 * SPDX-License-Identifier: Apache-2.0
 */

import React, { useEffect } from 'react';
import { X, FileText, Bookmark, Award } from 'lucide-react';
import { Citation } from '../types';

interface CitationInspectorModalProps {
  citation: Citation | null;
  isOpen: boolean;
  onClose: () => void;
}

export default function CitationInspectorModal({
  citation,
  isOpen,
  onClose,
}: CitationInspectorModalProps) {
  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose();
    };
    if (isOpen) {
      window.addEventListener('keydown', handleKeyDown);
    }
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [isOpen, onClose]);

  if (!isOpen || !citation) return null;

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-[#141413]/35 backdrop-blur-[2px] animate-in fade-in duration-150 font-sans"
      onClick={onClose}
    >
      <div
        className="bg-[#FAF9F5] rounded-2xl shadow-[0_16px_48px_rgba(20,20,19,0.16)] border border-[#DCD4C2] w-full max-w-xl overflow-hidden flex flex-col max-h-[85vh]"
        onClick={(e) => e.stopPropagation()}
      >
        {/* Header */}
        <div className="flex items-center justify-between px-6 py-4 border-b border-[#E5E0D6] bg-[#F5F4ED]">
          <div className="flex items-center gap-3 min-w-0">
            <div className="w-9 h-9 rounded-xl bg-[#EAE4D3] border border-[#DCD4C2] flex items-center justify-center text-[#c96442] shrink-0">
              <FileText className="w-5 h-5" />
            </div>
            <div className="min-w-0">
              <div className="flex items-center gap-2">
                <span className="inline-flex items-center justify-center px-2 py-0.5 rounded-md text-xs font-medium bg-[#c96442] text-white">
                  Source [{citation.id}]
                </span>
                <h3 className="font-serif text-base font-medium text-[#141413] truncate">
                  {citation.filename}
                </h3>
              </div>
              <p className="text-xs text-[#8a8780] mt-0.5 font-mono">
                Chunk #{citation.chunk_id}
                {citation.file_id ? ` • UUIDv7: ${citation.file_id}` : ' • Grounded Passage'}
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="p-1.5 text-[#5b5950] hover:text-[#141413] hover:bg-[#EAE4D3] rounded-lg transition cursor-pointer"
            title="Close"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        {/* Content Body */}
        <div className="p-6 overflow-y-auto space-y-4">
          {/* Metadata badges */}
          <div className="flex flex-wrap items-center gap-2">
            <div className="inline-flex items-center gap-1.5 px-3 py-1 rounded-lg text-xs font-medium bg-[#e8f2ec] text-[#2c6e49] border border-[#2c6e49]/20">
              <Award className="w-3.5 h-3.5" />
              Relevance: {(citation.score * 100).toFixed(1)}%
            </div>
            {citation.scores &&
              Object.entries(citation.scores).map(([k, v]) => (
                <div
                  key={k}
                  className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg text-xs bg-[#EAE4D3] text-[#3d3a35] border border-[#DCD4C2] font-mono"
                >
                  <span>{k}:</span>
                  <span className="font-medium">
                    {typeof v === 'number' ? v.toFixed(4) : v}
                  </span>
                </div>
              ))}
          </div>

          {/* Excerpt */}
          <div className="space-y-2">
            <div className="flex items-center justify-between text-xs font-medium text-[#5b5950]">
              <span className="flex items-center gap-1.5">
                <Bookmark className="w-3.5 h-3.5 text-[#c96442]" />
                Passage Excerpt
              </span>
            </div>
            <div className="p-4 rounded-xl bg-white border border-[#E5E0D6] text-[15px] text-[#1a1a18] font-serif leading-relaxed whitespace-pre-wrap select-text">
              {citation.content}
            </div>
          </div>
        </div>

        {/* Footer */}
        <div className="px-6 py-3 border-t border-[#E5E0D6] bg-[#F5F4ED] flex justify-end">
          <button
            type="button"
            onClick={onClose}
            className="px-4 py-1.5 text-xs font-medium text-[#141413] bg-white border border-[#DCD4C2] hover:bg-[#EAE4D3]/60 rounded-lg transition cursor-pointer"
          >
            Close
          </button>
        </div>
      </div>
    </div>
  );
}

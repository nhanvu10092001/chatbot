/**
 * @license
 * SPDX-License-Identifier: Apache-2.0
 */

import React, { useEffect } from 'react';
import { X, FileText, ExternalLink, Bookmark, Award, Hash } from 'lucide-react';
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
      className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/60 backdrop-blur-xs animate-in fade-in duration-200"
      onClick={onClose}
    >
      <div
        className="bg-white rounded-2xl shadow-2xl border border-slate-200 w-full max-w-xl overflow-hidden transform transition-all flex flex-col max-h-[85vh]"
        onClick={(e) => e.stopPropagation()}
      >
        {/* Header */}
        <div className="flex items-center justify-between px-6 py-4 border-b border-slate-100 bg-slate-50/80">
          <div className="flex items-center gap-3 min-w-0">
            <div className="w-9 h-9 rounded-xl bg-indigo-50 border border-indigo-100 flex items-center justify-center text-indigo-600 shrink-0 shadow-xs">
              <FileText className="w-5 h-5" />
            </div>
            <div className="min-w-0">
              <div className="flex items-center gap-2">
                <span className="inline-flex items-center justify-center px-2 py-0.5 rounded-full text-xs font-semibold bg-indigo-600 text-white">
                  Source [{citation.id}]
                </span>
                <h3 className="text-sm font-semibold text-slate-900 truncate">
                  {citation.filename}
                </h3>
              </div>
              <p className="text-xs text-slate-500 mt-0.5 font-mono">
                Chunk #{citation.chunk_id}
                {citation.file_id ? ` • UUIDv7: ${citation.file_id}` : ' • Verified Grounded Source'}
              </p>
            </div>
          </div>
          <button
            onClick={onClose}
            className="p-1.5 text-slate-400 hover:text-slate-600 hover:bg-slate-100 rounded-lg transition"
            title="Close"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        {/* Content Body */}
        <div className="p-6 overflow-y-auto space-y-4">
          {/* Metadata badges */}
          <div className="flex flex-wrap items-center gap-2">
            <div className="inline-flex items-center gap-1.5 px-3 py-1 rounded-lg text-xs font-medium bg-emerald-50 text-emerald-700 border border-emerald-200/60">
              <Award className="w-3.5 h-3.5" />
              Relevance: {(citation.score * 100).toFixed(1)}%
            </div>
            {citation.scores && Object.entries(citation.scores).map(([k, v]) => (
              <div
                key={k}
                className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg text-xs bg-slate-100 text-slate-700 border border-slate-200/60 font-mono"
              >
                <span>{k}:</span>
                <span className="font-semibold">{typeof v === 'number' ? v.toFixed(4) : v}</span>
              </div>
            ))}
          </div>

          {/* Excerpt */}
          <div className="space-y-2">
            <div className="flex items-center justify-between text-xs font-medium text-slate-500">
              <span className="flex items-center gap-1.5">
                <Bookmark className="w-3.5 h-3.5 text-indigo-500" />
                Original Passage Content
              </span>
            </div>
            <div className="p-4 rounded-xl bg-slate-50 border border-slate-200/80 text-sm text-slate-800 font-normal leading-relaxed whitespace-pre-wrap select-text font-sans">
              {citation.content}
            </div>
          </div>
        </div>

        {/* Footer */}
        <div className="px-6 py-3 border-t border-slate-100 bg-slate-50/50 flex justify-end">
          <button
            onClick={onClose}
            className="px-4 py-2 text-xs font-medium text-slate-700 bg-white border border-slate-300 hover:bg-slate-50 rounded-lg shadow-2xs transition"
          >
            Close
          </button>
        </div>
      </div>
    </div>
  );
}

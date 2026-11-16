/**
 * @license
 * SPDX-License-Identifier: Apache-2.0
 */

import React, { useEffect, useState } from 'react';
import { createPortal } from 'react-dom';
import {
  X,
  FileText,
  Bookmark,
  Award,
  ChevronLeft,
  ChevronRight,
  Loader2,
  Copy,
  Check,
  Maximize2,
  Layers,
  MapPin,
} from 'lucide-react';
import { Citation } from '../types';
import { fetchChunkDetail, ChunkDetailResponse } from '../api/workspaceApi';

interface CitationInspectorModalProps {
  citation: Citation | null;
  isOpen: boolean;
  onClose: () => void;
  apiBase?: string;
  scopedFileIds?: string[];
}

export default function CitationInspectorModal({
  citation,
  isOpen,
  onClose,
  apiBase = '',
  scopedFileIds = [],
}: CitationInspectorModalProps) {
  const [loading, setLoading] = useState(false);
  const [chunkData, setChunkData] = useState<ChunkDetailResponse | null>(null);
  const [activeChunkIdx, setActiveChunkIdx] = useState<number>(0);
  const [showParent, setShowParent] = useState(false);
  const [copied, setCopied] = useState(false);

  // Close on Escape & Lock Body Scroll
  useEffect(() => {
    if (!isOpen) return;

    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        onClose();
      }
    };

    window.addEventListener('keydown', handleKeyDown);
    const originalOverflow = document.body.style.overflow;
    document.body.style.overflow = 'hidden';

    return () => {
      window.removeEventListener('keydown', handleKeyDown);
      document.body.style.overflow = originalOverflow;
    };
  }, [isOpen, onClose]);

  // Fetch real chunk content from Backend API on open or citation change
  useEffect(() => {
    if (!isOpen || !citation) {
      setChunkData(null);
      setShowParent(false);
      return;
    }

    let cancelled = false;
    setLoading(true);
    setShowParent(false);

    const initialIdx =
      citation.chunk_id !== undefined && citation.chunk_id !== null
        ? citation.chunk_id
        : citation.id !== undefined
          ? Math.max(0, citation.id - 1)
          : 0;
    setActiveChunkIdx(initialIdx);

    fetchChunkDetail(apiBase, {
      file_id: citation.file_id,
      filename: citation.filename !== 'Source Document' ? citation.filename : undefined,
      chunk_id: citation.chunk_id,
      citation_id: citation.id,
      scoped_file_ids: scopedFileIds,
    })
      .then((data) => {
        if (cancelled) return;
        if (data) {
          setChunkData(data);
          setActiveChunkIdx(data.chunk_index);
        }
        setLoading(false);
      })
      .catch(() => {
        if (!cancelled) setLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, [isOpen, citation, apiBase, scopedFileIds]);

  // Navigate to specific chunk index (Previous / Next)
  const handleNavigateChunk = (newIdx: number) => {
    if (newIdx < 0 || (chunkData && newIdx >= chunkData.total_chunks)) return;
    setLoading(true);

    fetchChunkDetail(apiBase, {
      file_id: chunkData?.file_id || citation?.file_id,
      filename: chunkData?.filename || citation?.filename,
      chunk_index: newIdx,
      scoped_file_ids: scopedFileIds,
    })
      .then((data) => {
        if (data) {
          setChunkData(data);
          setActiveChunkIdx(data.chunk_index);
        }
        setLoading(false);
      })
      .catch(() => {
        setLoading(false);
      });
  };

  const handleCopy = () => {
    const textToCopy =
      showParent && chunkData?.parent_content
        ? chunkData.parent_content
        : chunkData?.content || citation?.content || '';
    if (textToCopy) {
      navigator.clipboard.writeText(textToCopy);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    }
  };

  if (!isOpen || !citation) return null;
  if (typeof document === 'undefined') return null;

  const scorePercent =
    typeof citation.score === 'number' && !isNaN(citation.score)
      ? (citation.score * 100).toFixed(1)
      : '100.0';

  const displayedFilename =
    chunkData?.filename ||
    (citation.filename && citation.filename !== 'Source Document'
      ? citation.filename
      : 'Tài liệu nguồn (Document)');

  const displayedFileId = chunkData?.file_id || citation.file_id || '';

  const displayedContent = showParent && chunkData?.parent_content
    ? chunkData.parent_content
    : chunkData?.content || citation.content || 'Đang tải nội dung chunk...';

  const totalChunks = chunkData?.total_chunks || 1;
  const currentNum = activeChunkIdx + 1;

  const modalContent = (
    <div
      className="fixed inset-0 z-[9999] flex items-center justify-center p-4 bg-black/50 backdrop-blur-[3px] animate-in fade-in duration-150 font-sans"
      onClick={onClose}
    >
      <div
        className="bg-[#FAF9F5] dark:bg-zinc-900 rounded-2xl shadow-[0_24px_64px_rgba(0,0,0,0.35)] border border-[#DCD4C2] dark:border-zinc-700 w-full max-w-2xl overflow-hidden flex flex-col max-h-[88vh] animate-in zoom-in-95 duration-150"
        onClick={(e) => e.stopPropagation()}
      >
        {/* Header */}
        <div className="flex items-center justify-between px-6 py-4 border-b border-[#E5E0D6] dark:border-zinc-800 bg-[#F5F4ED] dark:bg-zinc-900/95">
          <div className="flex items-center gap-3 min-w-0">
            <div className="w-10 h-10 rounded-xl bg-[#EAE4D3] dark:bg-zinc-800 border border-[#DCD4C2] dark:border-zinc-700 flex items-center justify-center text-[#c96442] shrink-0 shadow-2xs">
              <FileText className="w-5 h-5" />
            </div>
            <div className="min-w-0">
              <div className="flex items-center gap-2">
                <span className="inline-flex items-center justify-center px-2 py-0.5 rounded-md text-xs font-semibold bg-[#c96442] text-white shadow-2xs">
                  Source [{citation.id ?? '?'}]
                </span>
                <h3 className="font-serif text-base font-semibold text-[#141413] dark:text-zinc-100 truncate">
                  {displayedFilename}
                </h3>
              </div>
              <p className="text-xs text-[#8a8780] mt-0.5 font-mono truncate">
                Chunk #{activeChunkIdx}
                {chunkData ? ` (Đoạn ${currentNum}/${totalChunks})` : ''}
                {displayedFileId ? ` • UUID: ${displayedFileId.slice(0, 18)}...` : ''}
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="p-1.5 text-[#5b5950] dark:text-zinc-400 hover:text-[#141413] dark:hover:text-zinc-100 hover:bg-[#EAE4D3] dark:hover:bg-zinc-800 rounded-lg transition cursor-pointer"
            title="Đóng"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        {/* Content Body */}
        <div className="p-6 overflow-y-auto space-y-4">
          {/* Metadata badges & Controls */}
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex flex-wrap items-center gap-2">
              <div className="inline-flex items-center gap-1.5 px-3 py-1 rounded-lg text-xs font-semibold bg-[#e8f2ec] text-[#2c6e49] border border-[#2c6e49]/20 shadow-2xs">
                <Award className="w-3.5 h-3.5" />
                Relevance: {scorePercent}%
              </div>
              {citation.locator && (
                <div
                  className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg text-xs font-medium bg-[#EAE4D3] dark:bg-zinc-800 text-[#3d3a35] dark:text-zinc-300 border border-[#DCD4C2] dark:border-zinc-700"
                  title="Vị trí trong tài liệu"
                >
                  <MapPin className="w-3.5 h-3.5" />
                  {citation.locator}
                </div>
              )}
              {citation.scores &&
                typeof citation.scores === 'object' &&
                Object.entries(citation.scores).map(([k, v]) => (
                  <div
                    key={k}
                    className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg text-xs bg-[#EAE4D3] dark:bg-zinc-800 text-[#3d3a35] dark:text-zinc-300 border border-[#DCD4C2] dark:border-zinc-700 font-mono"
                  >
                    <span>{k}:</span>
                    <span className="font-medium">
                      {typeof v === 'number' ? v.toFixed(4) : String(v)}
                    </span>
                  </div>
                ))}
            </div>

            {/* Parent Chunk Toggle (if available) */}
            {chunkData?.parent_content && (
              <button
                type="button"
                onClick={() => setShowParent(!showParent)}
                className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg text-xs font-medium border transition cursor-pointer shadow-2xs ${
                  showParent
                    ? 'bg-[#c96442] text-white border-[#c96442]'
                    : 'bg-white dark:bg-zinc-800 text-[#5b5950] dark:text-zinc-300 border-[#DCD4C2] dark:border-zinc-700 hover:border-[#c96442]'
                }`}
                title="Bật/tắt toàn bộ ngữ cảnh cha (Parent Section Context)"
              >
                <Layers className="w-3.5 h-3.5" />
                <span>{showParent ? 'Ngữ cảnh mở rộng (Parent)' : 'Xem ngữ cảnh cha'}</span>
              </button>
            )}
          </div>

          {/* Excerpt Container */}
          <div className="space-y-2">
            <div className="flex items-center justify-between text-xs font-medium text-[#5b5950] dark:text-zinc-400">
              <span className="flex items-center gap-1.5">
                <Bookmark className="w-3.5 h-3.5 text-[#c96442]" />
                {showParent
                  ? 'Toàn bộ nội dung phần tài liệu (Parent Section Context)'
                  : 'Nội dung chi tiết của Chunk (Passage Chunk)'}
              </span>
              <button
                type="button"
                onClick={handleCopy}
                className="inline-flex items-center gap-1 px-2 py-0.5 rounded text-xs text-[#5b5950] hover:text-[#141413] dark:text-zinc-400 dark:hover:text-zinc-100 hover:bg-[#EAE4D3] dark:hover:bg-zinc-800 transition cursor-pointer"
                title="Sao chép nội dung"
              >
                {copied ? <Check className="w-3.5 h-3.5 text-[#2c6e49]" /> : <Copy className="w-3.5 h-3.5" />}
                <span>{copied ? 'Đã sao chép' : 'Sao chép'}</span>
              </button>
            </div>

            <div className="relative p-4 rounded-xl bg-white dark:bg-zinc-950 border border-[#E5E0D6] dark:border-zinc-800 text-[14.5px] text-[#1a1a18] dark:text-zinc-200 font-serif leading-relaxed whitespace-pre-wrap select-text max-h-[46vh] overflow-y-auto shadow-inner">
              {loading ? (
                <div className="py-12 flex flex-col items-center justify-center gap-2.5 text-[#8a8780] font-sans text-xs">
                  <Loader2 className="w-6 h-6 animate-spin text-[#c96442]" />
                  <span>Đang tải trích đoạn chunk từ cơ sở dữ liệu...</span>
                </div>
              ) : (
                displayedContent
              )}
            </div>
          </div>
        </div>

        {/* Footer with Chunk Pagination & Close */}
        <div className="px-6 py-3.5 border-t border-[#E5E0D6] dark:border-zinc-800 bg-[#F5F4ED] dark:bg-zinc-900/95 flex items-center justify-between font-sans">
          {/* Chunk Navigator */}
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => handleNavigateChunk(activeChunkIdx - 1)}
              disabled={loading || activeChunkIdx <= 0}
              className="inline-flex items-center gap-1 px-2.5 py-1.5 text-xs font-medium text-[#3d3a35] dark:text-zinc-300 bg-white dark:bg-zinc-800 border border-[#DCD4C2] dark:border-zinc-700 rounded-lg hover:bg-[#EAE4D3]/60 dark:hover:bg-zinc-700 disabled:opacity-40 disabled:pointer-events-none transition cursor-pointer shadow-2xs"
            >
              <ChevronLeft className="w-4 h-4" />
              <span>Chunk trước</span>
            </button>
            <span className="text-xs font-mono text-[#8a8780] px-1">
              {currentNum} / {totalChunks}
            </span>
            <button
              type="button"
              onClick={() => handleNavigateChunk(activeChunkIdx + 1)}
              disabled={loading || activeChunkIdx >= totalChunks - 1}
              className="inline-flex items-center gap-1 px-2.5 py-1.5 text-xs font-medium text-[#3d3a35] dark:text-zinc-300 bg-white dark:bg-zinc-800 border border-[#DCD4C2] dark:border-zinc-700 rounded-lg hover:bg-[#EAE4D3]/60 dark:hover:bg-zinc-700 disabled:opacity-40 disabled:pointer-events-none transition cursor-pointer shadow-2xs"
            >
              <span>Chunk tiếp theo</span>
              <ChevronRight className="w-4 h-4" />
            </button>
          </div>

          <button
            type="button"
            onClick={onClose}
            className="px-4 py-1.5 text-xs font-medium text-[#141413] dark:text-zinc-200 bg-white dark:bg-zinc-800 border border-[#DCD4C2] dark:border-zinc-700 hover:bg-[#EAE4D3]/60 dark:hover:bg-zinc-700 rounded-lg transition cursor-pointer shadow-2xs"
          >
            Đóng
          </button>
        </div>
      </div>
    </div>
  );

  return createPortal(modalContent, document.body);
}

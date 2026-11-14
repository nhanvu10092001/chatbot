/**
 * @license
 * SPDX-License-Identifier: Apache-2.0
 *
 * Modal component for inspecting, navigating, and editing document chunks in PGVector.
 */

import React, { useEffect, useState } from 'react';
import { createPortal } from 'react-dom';
import {
  X,
  Layers,
  ChevronLeft,
  ChevronRight,
  Loader2,
  Copy,
  Check,
  Edit3,
  Save,
  RotateCcw,
  Search,
  FileText,
  AlertCircle,
  Sparkles,
} from 'lucide-react';
import {
  DocumentChunkItem,
  fetchFileAllChunks,
  updateFileChunk,
} from '../api/workspaceApi';

interface DocumentChunksModalProps {
  isOpen: boolean;
  onClose: () => void;
  fileId: string;
  filename: string;
  apiBase?: string;
  onChunkUpdated?: () => void;
}

export default function DocumentChunksModal({
  isOpen,
  onClose,
  fileId,
  filename,
  apiBase = '',
  onChunkUpdated,
}: DocumentChunksModalProps) {
  const [loading, setLoading] = useState(false);
  const [chunks, setChunks] = useState<DocumentChunkItem[]>([]);
  const [totalChunks, setTotalChunks] = useState(0);
  const [activeIdx, setActiveIdx] = useState(0);
  const [searchQuery, setSearchQuery] = useState('');
  const [isEditing, setIsEditing] = useState(false);
  const [editContent, setEditContent] = useState('');
  const [saving, setSaving] = useState(false);
  const [saveSuccess, setSaveSuccess] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);
  const [showParent, setShowParent] = useState(false);

  // Close on Escape & Lock Body Scroll
  useEffect(() => {
    if (!isOpen) return;

    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape' && !isEditing) {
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
  }, [isOpen, onClose, isEditing]);

  // Load all chunks when opened
  useEffect(() => {
    if (!isOpen || !fileId) {
      setChunks([]);
      setTotalChunks(0);
      setActiveIdx(0);
      setIsEditing(false);
      setErrorMsg(null);
      setSearchQuery('');
      return;
    }

    let isMounted = true;
    setLoading(true);
    setErrorMsg(null);
    setIsEditing(false);
    setShowParent(false);

    fetchFileAllChunks(apiBase, fileId)
      .then((data) => {
        if (!isMounted) return;
        setChunks(data.chunks || []);
        setTotalChunks(data.total_chunks || data.chunks?.length || 0);
        setActiveIdx(0);
        setLoading(false);
      })
      .catch((err) => {
        if (!isMounted) return;
        setErrorMsg(err.message || 'Không thể tải danh sách chunks');
        setLoading(false);
      });

    return () => {
      isMounted = false;
    };
  }, [isOpen, fileId, apiBase]);

  const currentChunk: DocumentChunkItem | undefined = chunks[activeIdx];

  // Sync editContent when switching chunks or entering edit mode
  useEffect(() => {
    if (currentChunk) {
      setEditContent(currentChunk.content || '');
    }
  }, [activeIdx, currentChunk]);

  const handleCopy = () => {
    const text = showParent && currentChunk?.parent_content
      ? currentChunk.parent_content
      : currentChunk?.content || '';
    if (text) {
      navigator.clipboard.writeText(text);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    }
  };

  const handleStartEdit = () => {
    if (!currentChunk) return;
    setEditContent(currentChunk.content || '');
    setIsEditing(true);
    setShowParent(false);
    setSaveSuccess(false);
    setErrorMsg(null);
  };

  const handleCancelEdit = () => {
    if (currentChunk) {
      setEditContent(currentChunk.content || '');
    }
    setIsEditing(false);
    setErrorMsg(null);
  };

  const handleSaveEdit = async () => {
    if (!currentChunk || !fileId) return;
    const trimmed = editContent.trim();
    if (!trimmed) {
      setErrorMsg('Nội dung chunk không được để trống.');
      return;
    }

    setSaving(true);
    setErrorMsg(null);
    try {
      const res = await updateFileChunk(apiBase, fileId, currentChunk.id, trimmed);
      // Update local chunk in state
      setChunks((prev) =>
        prev.map((c, i) => (i === activeIdx ? { ...c, content: trimmed, metadata: res.chunk.metadata } : c))
      );
      setIsEditing(false);
      setSaveSuccess(true);
      setTimeout(() => setSaveSuccess(false), 3000);
      if (onChunkUpdated) onChunkUpdated();
    } catch (err: any) {
      setErrorMsg(err.message || 'Lỗi khi lưu và tính toán lại vector embedding.');
    } finally {
      setSaving(false);
    }
  };

  if (!isOpen) return null;
  if (typeof document === 'undefined') return null;

  // Filter chunks for quick search
  const filteredChunks = searchQuery.trim()
    ? chunks
        .map((c, originalIdx) => ({ chunk: c, originalIdx }))
        .filter(({ chunk }) =>
          chunk.content.toLowerCase().includes(searchQuery.toLowerCase())
        )
    : chunks.map((c, originalIdx) => ({ chunk: c, originalIdx }));

  const modalContent = (
    <div
      className="fixed inset-0 z-[9999] flex items-center justify-center p-3 sm:p-5 bg-black/55 backdrop-blur-[4px] animate-in fade-in duration-150 font-sans"
      onClick={isEditing ? undefined : onClose}
    >
      <div
        className="bg-[#FAF9F5] dark:bg-zinc-900 rounded-2xl shadow-[0_24px_64px_rgba(0,0,0,0.4)] border border-[#DCD4C2] dark:border-zinc-700 w-full max-w-4xl overflow-hidden flex flex-col max-h-[90vh] animate-in zoom-in-95 duration-150"
        onClick={(e) => e.stopPropagation()}
      >
        {/* Header */}
        <div className="flex items-center justify-between px-6 py-3.5 border-b border-[#E5E0D6] dark:border-zinc-800 bg-[#F5F4ED] dark:bg-zinc-900/95 shrink-0">
          <div className="flex items-center gap-3 min-w-0">
            <div className="w-10 h-10 rounded-xl bg-[#EAE4D3] dark:bg-zinc-800 border border-[#DCD4C2] dark:border-zinc-700 flex items-center justify-center text-[#c96442] shrink-0 shadow-2xs">
              <Layers className="w-5 h-5" />
            </div>
            <div className="min-w-0">
              <div className="flex items-center gap-2">
                <span className="inline-flex items-center justify-center px-2 py-0.5 rounded-md text-[11px] font-semibold bg-[#c96442] text-white shadow-2xs">
                  Chunks Manager
                </span>
                <h3 className="font-serif text-base font-semibold text-[#141413] dark:text-zinc-100 truncate">
                  {filename}
                </h3>
              </div>
              <p className="text-xs text-[#8a8780] mt-0.5 font-mono truncate">
                Tổng cộng: <strong className="text-[#141413] dark:text-zinc-200">{totalChunks}</strong> chunks
                {fileId ? ` • ID: ${fileId.slice(0, 16)}...` : ''}
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="p-1.5 text-[#5b5950] dark:text-zinc-400 hover:text-[#141413] dark:hover:text-zinc-100 hover:bg-[#EAE4D3] dark:hover:bg-zinc-800 rounded-lg transition cursor-pointer"
            title="Đóng (Esc)"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        {/* Content Container */}
        <div className="flex-1 flex overflow-hidden min-h-[420px]">
          {loading ? (
            <div className="flex-1 flex flex-col items-center justify-center gap-3 p-12 text-[#8a8780]">
              <Loader2 className="w-8 h-8 animate-spin text-[#c96442]" />
              <p className="text-sm">Đang tải danh sách chunks từ PGVector...</p>
            </div>
          ) : errorMsg && chunks.length === 0 ? (
            <div className="flex-1 flex flex-col items-center justify-center gap-3 p-12 text-center">
              <AlertCircle className="w-10 h-10 text-rose-500" />
              <h4 className="text-sm font-semibold text-[#141413] dark:text-zinc-100">
                Không thể tải chunks
              </h4>
              <p className="text-xs text-[#8a8780] max-w-md">{errorMsg}</p>
            </div>
          ) : chunks.length === 0 ? (
            <div className="flex-1 flex flex-col items-center justify-center gap-3 p-12 text-center text-[#8a8780]">
              <FileText className="w-10 h-10 opacity-40" />
              <h4 className="text-sm font-semibold text-[#141413] dark:text-zinc-200">
                Tài liệu chưa có chunks
              </h4>
              <p className="text-xs max-w-md">
                Tài liệu này có thể đang trong hàng đợi xử lý indexing (status: queued/processing) hoặc không có văn bản trích xuất.
              </p>
            </div>
          ) : (
            <>
              {/* Left Sidebar: Chunks List & Search */}
              <div className="w-64 sm:w-72 border-r border-[#E5E0D6] dark:border-zinc-800 flex flex-col bg-[#F9F8F3] dark:bg-zinc-900/60 shrink-0">
                {/* Search in chunks */}
                <div className="p-3 border-b border-[#E5E0D6] dark:border-zinc-800">
                  <div className="relative">
                    <Search className="w-3.5 h-3.5 text-[#8a8780] absolute left-2.5 top-1/2 -translate-y-1/2" />
                    <input
                      type="text"
                      placeholder="Tìm từ khóa trong chunks..."
                      value={searchQuery}
                      onChange={(e) => setSearchQuery(e.target.value)}
                      className="w-full pl-8 pr-3 py-1.5 rounded-lg border border-[#DCD4C2] dark:border-zinc-700 bg-white dark:bg-zinc-800 text-xs text-[#141413] dark:text-zinc-100 placeholder:text-[#9a9893] outline-none focus:border-[#c96442]"
                    />
                  </div>
                  {searchQuery && (
                    <div className="text-[11px] text-[#8a8780] mt-1.5 px-0.5">
                      Tìm thấy {filteredChunks.length}/{chunks.length} chunks
                    </div>
                  )}
                </div>

                {/* Chunks List */}
                <div className="flex-1 overflow-y-auto p-2 space-y-1">
                  {filteredChunks.map(({ chunk, originalIdx }) => {
                    const isSelected = originalIdx === activeIdx;
                    const charCount = chunk.content?.length || 0;
                    const isEdited = chunk.metadata?.user_edited;
                    return (
                      <button
                        key={chunk.id || `chunk-${originalIdx}`}
                        type="button"
                        onClick={() => {
                          if (isEditing) {
                            if (!window.confirm('Bạn có thay đổi chưa lưu. Bạn có muốn bỏ qua?')) {
                              return;
                            }
                            setIsEditing(false);
                          }
                          setActiveIdx(originalIdx);
                          setErrorMsg(null);
                        }}
                        className={`w-full text-left p-2.5 rounded-xl text-xs transition cursor-pointer flex flex-col gap-1 border ${
                          isSelected
                            ? 'bg-[#EAE4D3] dark:bg-zinc-800 border-[#c96442] shadow-2xs'
                            : 'hover:bg-[#F2EFE6] dark:hover:bg-zinc-800/50 border-transparent text-[#5b5950] dark:text-zinc-400'
                        }`}
                      >
                        <div className="flex items-center justify-between">
                          <span
                            className={`font-mono font-medium ${
                              isSelected ? 'text-[#c96442]' : 'text-[#141413] dark:text-zinc-200'
                            }`}
                          >
                            Chunk #{chunk.chunk_index ?? originalIdx}
                          </span>
                          <span className="text-[10px] text-[#8a8780] font-mono">
                            {charCount} ký tự
                          </span>
                        </div>
                        <p className="line-clamp-2 text-[11px] text-[#6d6b63] dark:text-zinc-400 font-sans leading-tight">
                          {chunk.content || '(Trống)'}
                        </p>
                        {isEdited && (
                          <div className="flex items-center gap-1 text-[10px] text-emerald-600 font-medium">
                            <Sparkles className="w-2.5 h-2.5" />
                            Đã chỉnh sửa
                          </div>
                        )}
                      </button>
                    );
                  })}
                </div>
              </div>

              {/* Right Main Panel: Chunk Viewer & Editor */}
              <div className="flex-1 flex flex-col overflow-hidden bg-[#FAF9F5] dark:bg-zinc-900">
                {/* Chunk Top Toolbar */}
                <div className="px-5 py-3 border-b border-[#E5E0D6] dark:border-zinc-800 flex flex-wrap items-center justify-between gap-2 shrink-0">
                  <div className="flex items-center gap-2">
                    <span className="text-xs font-semibold text-[#141413] dark:text-zinc-200 font-mono">
                      Chunk {activeIdx + 1}/{totalChunks}
                    </span>
                    <span className="text-[11px] text-[#8a8780] font-mono">
                      ({(currentChunk?.content?.length || 0)} ký tự)
                    </span>

                    {currentChunk?.parent_content && !isEditing && (
                      <button
                        type="button"
                        onClick={() => setShowParent(!showParent)}
                        className={`text-[11px] px-2 py-0.5 rounded-md border font-medium transition cursor-pointer ${
                          showParent
                            ? 'bg-[#c96442] text-white border-[#c96442]'
                            : 'bg-white dark:bg-zinc-800 text-[#5b5950] dark:text-zinc-300 border-[#DCD4C2] dark:border-zinc-700 hover:bg-[#F2EFE6]'
                        }`}
                        title="Xem toàn bộ ngữ cảnh đoạn cha (Hierarchical Parent Context)"
                      >
                        {showParent ? 'Ẩn ngữ cảnh cha' : 'Xem ngữ cảnh cha'}
                      </button>
                    )}

                    {saveSuccess && (
                      <span className="inline-flex items-center gap-1 text-[11px] font-semibold text-emerald-600 bg-emerald-50 dark:bg-emerald-950/40 px-2 py-0.5 rounded border border-emerald-300">
                        <Check className="w-3 h-3" />
                        Đã lưu & re-embed vector!
                      </span>
                    )}
                  </div>

                  {/* Actions: Navigation & Edit/Save */}
                  <div className="flex items-center gap-1.5">
                    {/* Navigation Previous/Next */}
                    <div className="flex items-center border border-[#DCD4C2] dark:border-zinc-700 rounded-lg bg-white dark:bg-zinc-800 mr-2">
                      <button
                        type="button"
                        disabled={activeIdx <= 0 || isEditing}
                        onClick={() => {
                          setActiveIdx((prev) => Math.max(0, prev - 1));
                          setShowParent(false);
                        }}
                        className="p-1 text-[#5b5950] hover:text-[#141413] disabled:opacity-30 disabled:cursor-not-allowed transition cursor-pointer"
                        title="Chunk trước"
                      >
                        <ChevronLeft className="w-4 h-4" />
                      </button>
                      <button
                        type="button"
                        disabled={activeIdx >= chunks.length - 1 || isEditing}
                        onClick={() => {
                          setActiveIdx((prev) => Math.min(chunks.length - 1, prev + 1));
                          setShowParent(false);
                        }}
                        className="p-1 text-[#5b5950] hover:text-[#141413] disabled:opacity-30 disabled:cursor-not-allowed transition cursor-pointer"
                        title="Chunk tiếp theo"
                      >
                        <ChevronRight className="w-4 h-4" />
                      </button>
                    </div>

                    {/* Copy Button */}
                    <button
                      type="button"
                      onClick={handleCopy}
                      className="px-2.5 py-1 text-xs font-medium rounded-lg border border-[#DCD4C2] dark:border-zinc-700 bg-white dark:bg-zinc-800 hover:bg-[#F2EFE6] text-[#5b5950] dark:text-zinc-300 flex items-center gap-1 transition cursor-pointer"
                      title="Sao chép nội dung"
                    >
                      {copied ? <Check className="w-3.5 h-3.5 text-emerald-600" /> : <Copy className="w-3.5 h-3.5" />}
                      <span>{copied ? 'Đã sao chép' : 'Copy'}</span>
                    </button>

                    {/* Edit or Save/Cancel Buttons */}
                    {isEditing ? (
                      <>
                        <button
                          type="button"
                          onClick={handleCancelEdit}
                          disabled={saving}
                          className="px-2.5 py-1 text-xs font-medium rounded-lg border border-[#DCD4C2] dark:border-zinc-700 bg-white dark:bg-zinc-800 hover:bg-[#F2EFE6] text-[#5b5950] dark:text-zinc-300 flex items-center gap-1 transition cursor-pointer disabled:opacity-50"
                        >
                          <RotateCcw className="w-3.5 h-3.5" />
                          <span>Hủy</span>
                        </button>
                        <button
                          type="button"
                          onClick={handleSaveEdit}
                          disabled={saving}
                          className="px-3 py-1 text-xs font-semibold rounded-lg bg-[#c96442] hover:bg-[#b1573a] text-white flex items-center gap-1.5 transition cursor-pointer shadow-2xs disabled:opacity-60"
                        >
                          {saving ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Save className="w-3.5 h-3.5" />}
                          <span>{saving ? 'Đang tính vector...' : 'Lưu chunk'}</span>
                        </button>
                      </>
                    ) : (
                      <button
                        type="button"
                        onClick={handleStartEdit}
                        className="px-3 py-1 text-xs font-semibold rounded-lg bg-[#c96442] hover:bg-[#b1573a] text-white flex items-center gap-1.5 transition cursor-pointer shadow-2xs"
                      >
                        <Edit3 className="w-3.5 h-3.5" />
                        <span>Sửa chunk</span>
                      </button>
                    )}
                  </div>
                </div>

                {/* Error Banner */}
                {errorMsg && (
                  <div className="mx-5 mt-3 p-2.5 bg-rose-50 dark:bg-rose-950/40 border border-rose-300 text-rose-700 dark:text-rose-300 text-xs rounded-xl flex items-center gap-2 shrink-0">
                    <AlertCircle className="w-4 h-4 shrink-0 text-rose-500" />
                    <span>{errorMsg}</span>
                  </div>
                )}

                {/* Content Area */}
                <div className="flex-1 p-5 overflow-y-auto">
                  {isEditing ? (
                    <div className="h-full flex flex-col space-y-2">
                      <div className="flex items-center justify-between text-[11px] text-[#8a8780]">
                        <span>Chỉnh sửa nội dung văn bản của chunk:</span>
                        <span className="font-mono">{editContent.length} ký tự</span>
                      </div>
                      <textarea
                        value={editContent}
                        onChange={(e) => setEditContent(e.target.value)}
                        placeholder="Nhập nội dung văn bản cho chunk này..."
                        className="flex-1 w-full p-4 rounded-xl border border-[#c96442] bg-white dark:bg-zinc-800 text-xs sm:text-[13px] text-[#141413] dark:text-zinc-100 font-mono leading-relaxed outline-none resize-none shadow-inner focus:ring-2 focus:ring-[#c96442]/30 min-h-[250px]"
                      />
                      <p className="text-[11px] text-[#8a8780] italic">
                        * Khi bạn lưu, hệ thống sẽ tự động gọi embedding model để tính toán lại vector cho chunk này trong cơ sở dữ liệu PostgreSQL.
                      </p>
                    </div>
                  ) : (
                    <div className="space-y-4">
                      {showParent && currentChunk?.parent_content ? (
                        <div className="space-y-2">
                          <div className="flex items-center gap-1.5 text-xs font-semibold text-[#c96442]">
                            <Layers className="w-3.5 h-3.5" />
                            Ngữ cảnh cha mở rộng (Parent Context Section):
                          </div>
                          <div className="p-4 rounded-xl bg-white dark:bg-zinc-800/80 border border-[#c96442]/30 text-xs sm:text-[13px] text-[#141413] dark:text-zinc-100 font-serif leading-relaxed whitespace-pre-wrap select-text">
                            {currentChunk.parent_content}
                          </div>
                        </div>
                      ) : (
                        <div className="p-4 rounded-xl bg-white dark:bg-zinc-800/80 border border-[#E5E0D6] dark:border-zinc-700/80 text-xs sm:text-[13px] text-[#141413] dark:text-zinc-100 font-serif leading-relaxed whitespace-pre-wrap select-text shadow-2xs">
                          {currentChunk?.content || '(Nội dung chunk trống)'}
                        </div>
                      )}

                      {/* Chunk Metadata Details */}
                      {currentChunk?.metadata && Object.keys(currentChunk.metadata).length > 0 && (
                        <div className="pt-2">
                          <h5 className="text-[11px] font-mono uppercase tracking-wider text-[#8a8780] mb-1.5">
                            Metadata của Chunk
                          </h5>
                          <pre className="p-3 rounded-xl bg-[#191918] text-[#ecebe4] text-[11px] font-mono overflow-x-auto max-h-40">
                            {JSON.stringify(currentChunk.metadata, null, 2)}
                          </pre>
                        </div>
                      )}
                    </div>
                  )}
                </div>
              </div>
            </>
          )}
        </div>
      </div>
    </div>
  );

  return createPortal(modalContent, document.body);
}

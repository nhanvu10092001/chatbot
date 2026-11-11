/**
 * @license
 * SPDX-License-Identifier: Apache-2.0
 */

import React, { useState, useRef, useEffect } from 'react';
import {
  ChevronDown,
  ChevronUp,
  Plus,
  X,
  Loader2,
  Pin,
  FolderOpen,
  Check,
} from 'lucide-react';
import { StorageFileItem, ThreadFileItem } from '../types';
import {
  ALLOWED_UPLOAD_ACCEPT,
  formatBytes,
  getFileTypeIcon,
} from './FileStorageModal';

interface ThreadFilesPanelProps {
  threadId?: string | null;
  files: ThreadFileItem[];
  globalFiles?: StorageFileItem[];
  onToggle: (fileId: string, isActive: boolean) => void;
  onRemove: (fileId: string) => void;
  onUpload: (files: FileList | File[]) => void;
  onPinGlobalFile?: (fileId: string) => void;
  onInspectFile?: (fileId: string) => void;
  isUploading: boolean;
  maxFiles: number;
}

export default function ThreadFilesPanel({
  files,
  globalFiles = [],
  onToggle,
  onRemove,
  onUpload,
  onPinGlobalFile,
  onInspectFile,
  isUploading,
  maxFiles,
}: ThreadFilesPanelProps) {
  const [isCollapsed, setIsCollapsed] = useState(false);
  const [isGlobalPickerOpen, setIsGlobalPickerOpen] = useState(false);
  const fileInputRef = useRef<HTMLInputElement>(null);
  const globalPickerRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const handleClickOutside = (e: MouseEvent) => {
      if (
        globalPickerRef.current &&
        !globalPickerRef.current.contains(e.target as Node)
      ) {
        setIsGlobalPickerOpen(false);
      }
    };
    document.addEventListener('mousedown', handleClickOutside);
    return () => document.removeEventListener('mousedown', handleClickOutside);
  }, []);

  const handleAddClick = () => {
    fileInputRef.current?.click();
  };

  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    if (e.target.files && e.target.files.length > 0) {
      onUpload(e.target.files);
      e.target.value = '';
    }
  };

  const attachedIds = new Set(files.map((f) => f.file_id));
  const availableGlobalFiles = globalFiles.filter(
    (gf) => !attachedIds.has(gf.id) && gf.status !== 'deleting' && gf.status !== 'deleted'
  );
  const activeCount = files.filter((f) => f.is_active).length;
  const isAtLimit = files.length >= maxFiles;

  return (
    <div
      className="mb-2 rounded-2xl border border-[var(--border-main)] bg-[var(--bg-card)] shadow-2xs transition-all"
      id="thread-files-inline-panel"
    >
      {/* Header */}
      <div
        className={`flex items-center justify-between px-3.5 py-2 ${
          !isCollapsed ? 'border-b border-[var(--border-main)]/70' : ''
        }`}
      >
        <div className="flex items-center gap-2 min-w-0">
          <Pin className="size-3.5 text-[#c96442] shrink-0" />
          <span className="text-xs font-semibold text-[var(--text-primary)] tracking-tight">
            Thread Files
          </span>
          <span className="text-[11px] font-mono text-[var(--text-secondary)]">
            ({activeCount} active • {files.length}/{maxFiles})
          </span>
        </div>

        <div className="flex items-center gap-1.5 shrink-0">
          {!isAtLimit && onPinGlobalFile && availableGlobalFiles.length > 0 && (
            <div className="relative" ref={globalPickerRef}>
              <button
                type="button"
                onClick={() => setIsGlobalPickerOpen((v) => !v)}
                className="flex items-center gap-1 rounded-lg border border-[var(--border-main)] bg-[var(--bg-primary)] px-2 py-1 text-[11px] font-medium text-[var(--text-secondary)] hover:text-[var(--text-primary)] hover:border-[#c96442]/40 transition cursor-pointer"
                title="Pin an existing Global Storage file to this thread"
              >
                <FolderOpen className="size-3 text-[#c96442]" />
                <span>Pin Global</span>
              </button>

              {isGlobalPickerOpen && (
                <div className="absolute right-0 bottom-full mb-1.5 z-50 w-64 max-h-52 overflow-y-auto rounded-xl border border-[var(--border-main)] bg-[var(--bg-card)] p-1.5 shadow-lg">
                  <div className="px-2 py-1 text-[10px] font-semibold uppercase tracking-wider text-[var(--text-secondary)]">
                    Attach Global File to Thread
                  </div>
                  {availableGlobalFiles.map((gf) => (
                    <button
                      key={gf.id}
                      type="button"
                      onClick={() => {
                        onPinGlobalFile(gf.id);
                        setIsGlobalPickerOpen(false);
                      }}
                      className="flex w-full items-center gap-2 rounded-lg px-2 py-1.5 text-left text-xs text-[var(--text-primary)] hover:bg-[var(--bg-primary)] transition cursor-pointer"
                    >
                      <span className="shrink-0">
                        {getFileTypeIcon(gf.file_type, 'w-3.5 h-3.5')}
                      </span>
                      <span className="flex-1 truncate" title={gf.filename}>
                        {gf.filename}
                      </span>
                      <span className="text-[10px] font-mono text-[var(--text-secondary)] shrink-0">
                        {formatBytes(gf.file_size)}
                      </span>
                    </button>
                  ))}
                </div>
              )}
            </div>
          )}

          {!isAtLimit ? (
            <button
              type="button"
              onClick={handleAddClick}
              disabled={isUploading}
              className="flex items-center gap-1 rounded-lg border border-[#c96442]/35 bg-[#c96442]/10 hover:bg-[#c96442]/20 px-2 py-1 text-[11px] font-medium text-[#c96442] transition disabled:opacity-50 cursor-pointer"
              title="Upload file exclusive to this thread"
            >
              {isUploading ? (
                <Loader2 className="size-3 animate-spin" />
              ) : (
                <Plus className="size-3" />
              )}
              <span>Upload</span>
            </button>
          ) : (
            <span className="px-1.5 py-0.5 rounded bg-[#c96442]/10 text-[#c96442] text-[10px] font-mono">
              Max {maxFiles}
            </span>
          )}

          <button
            type="button"
            onClick={() => setIsCollapsed(!isCollapsed)}
            className="flex items-center gap-0.5 rounded-lg px-1.5 py-1 text-[11px] text-[var(--text-secondary)] hover:text-[var(--text-primary)] hover:bg-[var(--bg-primary)] transition cursor-pointer"
            aria-label={isCollapsed ? 'Show thread files' : 'Hide thread files'}
          >
            {isCollapsed ? (
              <>
                <ChevronDown className="size-3.5" />
                <span>Show</span>
              </>
            ) : (
              <>
                <ChevronUp className="size-3.5" />
                <span>Hide</span>
              </>
            )}
          </button>
        </div>
      </div>

      {/* File List */}
      {!isCollapsed && (
        <div className="px-2.5 py-1.5 max-h-40 overflow-y-auto space-y-0.5">
          {files.length === 0 ? (
            <div className="py-2.5 text-center text-xs text-[var(--text-secondary)]">
              Chưa có tệp riêng nào trong thread này. Tệp tải lên tại đây chỉ thuộc về cuộc hội thoại này.
            </div>
          ) : (
            files.map((file) => {
              const rowKey = file.thread_file_id || file.id || file.file_id;
              return (
                <div
                  key={rowKey}
                  className="group flex items-center gap-2.5 rounded-xl px-2 py-1.5 hover:bg-[var(--bg-primary)]/80 transition"
                >
                  {/* Active toggle checkbox */}
                  <button
                    type="button"
                    onClick={() => onToggle(file.file_id, !file.is_active)}
                    className={`flex size-4 shrink-0 items-center justify-center rounded border transition cursor-pointer ${
                      file.is_active
                        ? 'border-[#c96442] bg-[#c96442] text-white'
                        : 'border-[var(--border-main)] bg-transparent hover:border-[#c96442]/60'
                    }`}
                    title={
                      file.is_active
                        ? 'Đang bật trong ngữ cảnh AI (Nhấp để tắt)'
                        : 'Đang tắt khỏi ngữ cảnh AI (Nhấp để bật)'
                    }
                    aria-label={file.is_active ? 'Deactivate thread file' : 'Activate thread file'}
                  >
                    {file.is_active && <Check className="size-2.5 stroke-[3]" />}
                  </button>

                  {/* File type icon */}
                  <span className="shrink-0 opacity-90">
                    {getFileTypeIcon(file.file_type, 'w-3.5 h-3.5')}
                  </span>

                  {/* Filename */}
                  <button
                    type="button"
                    onClick={() => onInspectFile?.(file.file_id)}
                    className={`flex-1 min-w-0 truncate text-left text-xs font-medium transition cursor-pointer hover:underline ${
                      file.is_active
                        ? 'text-[var(--text-primary)]'
                        : 'text-[var(--text-secondary)] line-through opacity-70'
                    }`}
                    title={file.filename}
                  >
                    {file.filename}
                  </button>

                  {/* Scope pill if global file pinned */}
                  {file.scope_type === 'global' && (
                    <span className="px-1.5 py-px rounded bg-[var(--bg-primary)] border border-[var(--border-main)] text-[9px] font-mono uppercase text-[var(--text-secondary)] shrink-0">
                      global
                    </span>
                  )}

                  {/* File size */}
                  <span className="text-[10.5px] font-mono text-[var(--text-secondary)] shrink-0">
                    {formatBytes(file.file_size)}
                  </span>

                  {/* Status badge */}
                  <span
                    className={`px-1.5 py-0.5 rounded text-[9.5px] font-mono shrink-0 ${
                      file.status === 'indexed'
                        ? 'bg-emerald-500/15 text-emerald-700 dark:text-emerald-400'
                        : file.status === 'processing'
                          ? 'bg-[#c96442]/15 text-[#c96442]'
                          : file.status === 'queued' || file.status === 'pending'
                            ? 'bg-zinc-500/15 text-[var(--text-secondary)]'
                            : 'bg-red-500/15 text-red-600 dark:text-red-400'
                    }`}
                  >
                    {file.status}
                  </span>

                  {/* Remove button */}
                  <button
                    type="button"
                    onClick={() => onRemove(file.file_id)}
                    className="flex size-5 shrink-0 items-center justify-center rounded-md text-[var(--text-secondary)] hover:text-red-600 hover:bg-red-500/10 transition cursor-pointer"
                    title={
                      file.scope_type === 'global'
                        ? 'Gỡ tệp global khỏi thread này'
                        : 'Xoá tệp khỏi thread này'
                    }
                    aria-label="Remove thread file"
                  >
                    <X className="size-3.5" />
                  </button>
                </div>
              );
            })
          )}
        </div>
      )}

      {/* Hidden file input */}
      <input
        ref={fileInputRef}
        type="file"
        multiple
        accept={ALLOWED_UPLOAD_ACCEPT}
        onChange={handleFileChange}
        className="hidden"
      />
    </div>
  );
}

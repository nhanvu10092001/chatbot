/**
 * @license
 * SPDX-License-Identifier: Apache-2.0
 */

import React, { useState, useMemo, useRef } from 'react';
import {
  X,
  Upload,
  Trash2,
  Search,
  FileText,
  Image as ImageIcon,
  FileCode,
  FileSpreadsheet,
  Presentation,
  CheckSquare,
  Square,
  Copy,
  Check,
  ExternalLink,
  Sparkle,
  RefreshCw,
  FolderOpen,
  Eye,
  Layers,
} from 'lucide-react';
import { StorageFileItem } from '../types';
import { withAuthUrl } from '../authClient';
import DocumentChunksModal from './DocumentChunksModal';

export const ALLOWED_UPLOAD_ACCEPT =
  '.pdf,.txt,.md,.docx,.doc,.jpg,.jpeg,.png,.webp,.gif,.bmp,.tiff,.tif,' +
  '.py,.js,.ts,.tsx,.jsx,.java,.go,.rs,.cpp,.c,.h,.hpp,.cs,.rb,.php,.sql,.sh,.yaml,.yml,.json,.toml,' +
  '.csv,.xlsx,.xls,.pptx,.ppt';

interface FileStorageModalProps {
  isOpen: boolean;
  onClose: () => void;
  files: StorageFileItem[];
  isUploading: boolean;
  onUploadFiles: (files: FileList | File[]) => void;
  onDeleteFile: (id: string) => void;
  onRefreshFiles: () => void;
  selectedFileIds: string[];
  onToggleSelectFile: (id: string) => void;
  onSetSelectedFileIds: (ids: string[]) => void;
  apiBase: string;
  initialInspectFileId?: string | null;
}

type CategoryTab = 'all' | 'document' | 'image' | 'code' | 'data';

export function formatBytes(bytes?: number): string {
  if (!bytes || bytes <= 0) return '0 B';
  const k = 1024;
  const sizes = ['B', 'KB', 'MB', 'GB'];
  const i = Math.floor(Math.log(bytes) / Math.log(k));
  return `${parseFloat((bytes / Math.pow(k, i)).toFixed(1))} ${sizes[i]}`;
}

export function getFileFormatBadge(
  filename?: string,
  extension?: string,
  fileType?: string
): string {
  const rawExt = (
    extension ||
    (filename && filename.includes('.') ? `.${filename.split('.').pop()}` : '') ||
    ''
  )
    .replace(/^\./, '')
    .trim()
    .toUpperCase();
  if (rawExt) {
    return rawExt === 'JPEG' ? 'JPG' : rawExt;
  }
  return (fileType || 'FILE').toUpperCase();
}

export function getFileTypeIcon(fileType: string, className = 'w-4 h-4') {
  switch (fileType) {
    case 'image':
      return <ImageIcon className={`${className} text-[#c96442]`} />;
    case 'code':
      return <FileCode className={`${className} text-[#2c6e49]`} />;
    case 'spreadsheet':
      return <FileSpreadsheet className={`${className} text-[#2c6e49]`} />;
    case 'presentation':
      return <Presentation className={`${className} text-[#d97757]`} />;
    default:
      return <FileText className={`${className} text-[#5b5950]`} />;
  }
}

export default function FileStorageModal({
  isOpen,
  onClose,
  files,
  isUploading,
  onUploadFiles,
  onDeleteFile,
  onRefreshFiles,
  selectedFileIds,
  onToggleSelectFile,
  onSetSelectedFileIds,
  apiBase,
  initialInspectFileId,
}: FileStorageModalProps) {
  const [activeTab, setActiveTab] = useState<CategoryTab>('all');
  const [searchQuery, setSearchQuery] = useState('');
  const [inspectedFileId, setInspectedFileId] = useState<string | null>(
    initialInspectFileId || null
  );
  const [copiedId, setCopiedId] = useState<string | null>(null);
  const [chunksModalFile, setChunksModalFile] = useState<{ id: string; filename: string } | null>(null);
  const [isDragging, setIsDragging] = useState(false);
  const fileInputRef = useRef<HTMLInputElement>(null);

  React.useEffect(() => {
    if (initialInspectFileId) {
      setInspectedFileId(initialInspectFileId);
    }
  }, [initialInspectFileId]);

  const filteredFiles = useMemo(() => {
    return files.filter((f) => {
      if (activeTab === 'document' && f.file_type !== 'document') return false;
      if (activeTab === 'image' && f.file_type !== 'image') return false;
      if (activeTab === 'code' && f.file_type !== 'code') return false;
      if (
        activeTab === 'data' &&
        f.file_type !== 'spreadsheet' &&
        f.file_type !== 'presentation'
      )
        return false;

      if (searchQuery.trim()) {
        const q = searchQuery.toLowerCase();
        const matchName = f.filename.toLowerCase().includes(q);
        const matchId = f.id.toLowerCase().includes(q);
        const matchCaption = (f.caption || '').toLowerCase().includes(q);
        const matchOcr = (f.ocr_text || '').toLowerCase().includes(q);
        return matchName || matchId || matchCaption || matchOcr;
      }
      return true;
    });
  }, [files, activeTab, searchQuery]);

  const inspectedFile = useMemo(
    () => files.find((f) => f.id === inspectedFileId) || filteredFiles[0] || null,
    [files, filteredFiles, inspectedFileId]
  );

  if (!isOpen) return null;

  const handleCopyUuid = (id: string, e?: React.MouseEvent) => {
    e?.stopPropagation();
    navigator.clipboard.writeText(id);
    setCopiedId(id);
    setTimeout(() => setCopiedId(null), 1800);
  };

  const handleDrop = (e: React.DragEvent) => {
    e.preventDefault();
    setIsDragging(false);
    if (e.dataTransfer.files && e.dataTransfer.files.length > 0) {
      onUploadFiles(e.dataTransfer.files);
    }
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-[#141413]/35 backdrop-blur-[2px] animate-in fade-in duration-150 font-sans"
      onClick={onClose}
      id="file-storage-modal"
    >
      <div
        className="bg-[#FAF9F5] border border-[#DCD4C2] rounded-2xl shadow-[0_16px_48px_rgba(20,20,19,0.16)] w-full max-w-6xl h-[86vh] flex flex-col overflow-hidden"
        onClick={(e) => e.stopPropagation()}
      >
        {/* Top Bar */}
        <div className="flex items-center justify-between px-6 py-4 border-b border-[#E5E0D6] bg-[#F5F4ED]">
          <div className="flex items-center gap-3">
            <div className="p-2 bg-[#EAE4D3] border border-[#DCD4C2] text-[#141413] rounded-xl">
              <FolderOpen className="w-5 h-5 text-[#c96442]" />
            </div>
            <div>
              <h2 className="font-serif text-lg font-medium text-[#141413] flex items-center gap-2">
                Project Knowledge &amp; Storage
                <span className="font-sans text-[11px] font-mono px-2 py-0.5 bg-[#EAE4D3] text-[#5b5950] border border-[#DCD4C2] rounded-full">
                  UUIDv7
                </span>
              </h2>
              <p className="text-xs text-[#5b5950]">
                Upload documents, images, code, or spreadsheets • Automatic OCR, Vision Captioning &amp; CLIP Indexing
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2">
            {selectedFileIds.length > 0 && (
              <button
                type="button"
                onClick={onClose}
                className="flex items-center gap-1.5 px-3.5 py-2 bg-[#c96442] hover:bg-[#b1573a] text-white text-xs font-medium rounded-xl transition cursor-pointer"
              >
                <Sparkle className="w-3.5 h-3.5 fill-current" />
                Use {selectedFileIds.length} selected file{selectedFileIds.length > 1 ? 's' : ''} in chat
              </button>
            )}
            <button
              type="button"
              onClick={onRefreshFiles}
              className="p-2 text-[#5b5950] hover:text-[#141413] hover:bg-[#EAE4D3] rounded-xl transition cursor-pointer"
              title="Refresh storage"
            >
              <RefreshCw className="w-4 h-4" />
            </button>
            <button
              type="button"
              onClick={onClose}
              className="p-2 text-[#5b5950] hover:text-[#141413] hover:bg-[#EAE4D3] rounded-xl transition cursor-pointer"
            >
              <X className="w-5 h-5" />
            </button>
          </div>
        </div>

        {/* Toolbar: Tabs + Search + Upload */}
        <div className="flex flex-wrap items-center justify-between gap-3 px-6 py-3 border-b border-[#E5E0D6] bg-[#FAF9F5]">
          <div className="flex items-center gap-1 bg-[#EAE4D3]/70 p-1 rounded-xl border border-[#E5E0D6]">
            {(
              [
                { id: 'all', label: `All (${files.length})` },
                {
                  id: 'document',
                  label: `Docs (${files.filter((f) => f.file_type === 'document').length})`,
                },
                {
                  id: 'image',
                  label: `Images (${files.filter((f) => f.file_type === 'image').length})`,
                },
                {
                  id: 'code',
                  label: `Code (${files.filter((f) => f.file_type === 'code').length})`,
                },
                {
                  id: 'data',
                  label: `Sheets & Slides (${
                    files.filter(
                      (f) => f.file_type === 'spreadsheet' || f.file_type === 'presentation'
                    ).length
                  })`,
                },
              ] as { id: CategoryTab; label: string }[]
            ).map((tab) => (
              <button
                key={tab.id}
                type="button"
                onClick={() => setActiveTab(tab.id)}
                className={`px-3 py-1.5 rounded-lg text-xs font-medium transition cursor-pointer ${
                  activeTab === tab.id
                    ? 'bg-white text-[#141413] shadow-2xs'
                    : 'text-[#5b5950] hover:text-[#141413]'
                }`}
              >
                {tab.label}
              </button>
            ))}
          </div>

          <div className="flex items-center gap-2.5 flex-1 max-w-md">
            <div className="relative flex-1">
              <Search className="w-3.5 h-3.5 text-[#8a8780] absolute left-3 top-1/2 -translate-y-1/2" />
              <input
                type="text"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder="Search by filename, UUIDv7, caption, or OCR text..."
                className="w-full pl-8 pr-3 py-1.5 bg-white border border-[#E5E0D6] rounded-xl text-xs text-[#141413] placeholder:text-[#8a8780] focus:outline-none focus:border-[#c96442]"
              />
            </div>

            <input
              ref={fileInputRef}
              type="file"
              multiple
              accept={ALLOWED_UPLOAD_ACCEPT}
              disabled={isUploading}
              onChange={(e) => {
                if (e.target.files && e.target.files.length > 0) {
                  onUploadFiles(e.target.files);
                  e.target.value = '';
                }
              }}
              className="hidden"
              id="file-storage-modal-upload-input"
            />
            <button
              type="button"
              onClick={() => fileInputRef.current?.click()}
              disabled={isUploading}
              aria-label="Add files"
              className={`inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-xl text-xs font-medium cursor-pointer transition ${
                isUploading
                  ? 'bg-[#EAE4D3] text-[#8a8780] cursor-not-allowed'
                  : 'bg-[#c96442] hover:bg-[#b1573a] text-white'
              }`}
            >
              <Upload className="w-3.5 h-3.5" />
              <span>{isUploading ? 'Uploading...' : 'Add files'}</span>
            </button>
          </div>
        </div>

        {/* Main Split View: File Grid/List (Left) + Extracted Content Inspector (Right) */}
        <div
          className="flex-1 flex min-h-0 overflow-hidden"
          onDragOver={(e) => {
            e.preventDefault();
            setIsDragging(true);
          }}
          onDragLeave={() => setIsDragging(false)}
          onDrop={handleDrop}
        >
          {/* Left Column: Files List */}
          <div className="w-full lg:w-7/12 border-r border-[#E5E0D6] overflow-y-auto p-4 space-y-2 bg-[#F5F4ED] relative">
            {isDragging && (
              <div className="absolute inset-3 z-20 bg-[#FAF9F5]/95 border-2 border-dashed border-[#c96442] rounded-2xl flex flex-col items-center justify-center text-[#c96442] font-medium text-sm">
                <Upload className="w-8 h-8 mb-2 animate-bounce" />
                Drop files here to add to Project Knowledge (max 50MB)
              </div>
            )}

            <div className="flex items-center justify-between px-2 pb-1 text-[11px] text-[#5b5950]">
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={() => {
                    const allIds = filteredFiles.map((f) => f.id);
                    const allSelected = allIds.every((id) => selectedFileIds.includes(id));
                    if (allSelected) {
                      onSetSelectedFileIds(
                        selectedFileIds.filter((id) => !allIds.includes(id))
                      );
                    } else {
                      onSetSelectedFileIds(
                        Array.from(new Set([...selectedFileIds, ...allIds]))
                      );
                    }
                  }}
                  className="text-[#c96442] hover:underline font-medium cursor-pointer"
                >
                  Select / deselect visible
                </button>
                {selectedFileIds.length > 0 && (
                  <button
                    type="button"
                    onClick={() => onSetSelectedFileIds([])}
                    className="text-[#8a8780] hover:text-[#141413] cursor-pointer"
                  >
                    • Clear ({selectedFileIds.length})
                  </button>
                )}
              </div>
              <span className="font-mono text-[10px]">
                Showing {filteredFiles.length} file(s)
              </span>
            </div>

            {filteredFiles.length === 0 ? (
              <div className="flex flex-col items-center justify-center py-16 text-center text-[#8a8780] space-y-2">
                <FolderOpen className="w-10 h-10 stroke-[1.2] text-[#c2c0b6]" />
                <p className="font-serif text-base text-[#141413]">No files in this view</p>
                <p className="text-xs max-w-xs">
                  Drag &amp; drop PDFs, Word, Excel, CSV, PowerPoint, Code, or Images here to extract and index them.
                </p>
                <button
                  type="button"
                  onClick={() => fileInputRef.current?.click()}
                  disabled={isUploading}
                  className="mt-2 inline-flex items-center gap-1.5 px-4 py-2 rounded-xl text-xs font-medium bg-[#c96442] hover:bg-[#b1573a] text-white cursor-pointer transition disabled:opacity-50"
                >
                  <Upload className="w-3.5 h-3.5" />
                  <span>Add files</span>
                </button>
              </div>
            ) : (
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                {filteredFiles.map((file) => {
                  const isSelected = selectedFileIds.includes(file.id);
                  const isInspected = inspectedFile?.id === file.id;
                  const isImage = file.file_type === 'image';

                  return (
                    <div
                      key={file.id}
                      onClick={() => setInspectedFileId(file.id)}
                      className={`group flex flex-col justify-between p-3 rounded-xl border transition cursor-pointer ${
                        isInspected
                          ? 'bg-white border-[#c96442] ring-1 ring-[#c96442]/30 shadow-2xs'
                          : isSelected
                            ? 'bg-white border-[#c2c0b6]'
                            : 'bg-white/80 border-[#E5E0D6] hover:bg-white hover:border-[#c2c0b6]'
                      }`}
                    >
                      <div className="flex items-start gap-3">
                        <button
                          type="button"
                          onClick={(e) => {
                            e.stopPropagation();
                            onToggleSelectFile(file.id);
                          }}
                          className="mt-0.5 text-[#8a8780] hover:text-[#c96442] cursor-pointer"
                          title="Select file for Chat scope (by UUIDv7)"
                        >
                          {isSelected ? (
                            <CheckSquare className="w-4 h-4 text-[#c96442]" />
                          ) : (
                            <Square className="w-4 h-4" />
                          )}
                        </button>

                        {isImage ? (
                          <div className="relative w-12 h-12 rounded-lg bg-[#F5F4ED] border border-[#E5E0D6] overflow-hidden shrink-0 flex items-center justify-center">
                            <img
                              src={withAuthUrl(`${apiBase}/api/files/${file.id}/thumbnail`)}
                              alt={file.filename}
                              className="w-full h-full object-cover"
                              onError={(e) => {
                                const imgEl = e.target as HTMLImageElement;
                                const fallback = withAuthUrl(`${apiBase}/api/files/${file.id}/content`);
                                if (imgEl.src !== fallback) {
                                  imgEl.src = fallback;
                                }
                              }}
                            />
                            <span className="absolute bottom-0 right-0 px-1 py-px bg-[#141413]/75 text-white text-[8px] font-mono font-bold uppercase rounded-tl">
                              {getFileFormatBadge(file.filename, file.extension, file.file_type)}
                            </span>
                          </div>
                        ) : (
                          <div className="relative w-11 h-11 rounded-lg bg-[#F5F4ED] border border-[#E5E0D6] flex flex-col items-center justify-center shrink-0 gap-0.5">
                            {getFileTypeIcon(file.file_type, 'w-4 h-4')}
                            <span className="px-1 py-px bg-[#EAE4D3] text-[#141413] text-[8.5px] font-mono font-bold uppercase rounded">
                              {getFileFormatBadge(file.filename, file.extension, file.file_type)}
                            </span>
                          </div>
                        )}

                        <div className="min-w-0 flex-1">
                          <div className="flex items-center justify-between gap-1">
                            <p
                              className="text-xs font-medium text-[#141413] truncate"
                              title={file.filename}
                            >
                              {file.filename}
                            </p>
                            <div className="flex items-center gap-1 shrink-0">
                              <span
                                className={`px-1.5 py-0.5 rounded text-[9px] font-mono shrink-0 ${
                                  file.status === 'indexed'
                                    ? 'bg-[#e8f2ec] text-[#2c6e49]'
                                    : file.status === 'processing'
                                      ? 'bg-[#c96442]/15 text-[#c96442] animate-pulse'
                                      : file.status === 'queued' || file.status === 'pending'
                                        ? 'bg-[#8a8780]/15 text-[#8a8780]'
                                        : 'bg-[#b53333]/10 text-[#b53333]'
                                }`}
                              >
                                {file.status}
                              </span>
                              {file.file_type !== 'image' && (
                                <button
                                  type="button"
                                  onClick={(e) => {
                                    e.stopPropagation();
                                    setChunksModalFile({ id: file.id, filename: file.filename });
                                  }}
                                  title="Xem & sửa chunks"
                                  className="opacity-0 group-hover:opacity-100 p-0.5 text-[#8a8780] hover:text-[#c96442] hover:bg-[#c96442]/10 rounded transition cursor-pointer"
                                >
                                  <Layers className="w-3.5 h-3.5" />
                                </button>
                              )}
                              <button
                                type="button"
                                onClick={(e) => {
                                  e.stopPropagation();
                                  onDeleteFile(file.id);
                                }}
                                disabled={file.status === 'deleting'}
                                title={file.status === 'deleting' ? 'File is being deleted...' : 'Delete file'}
                                className="opacity-0 group-hover:opacity-100 p-0.5 text-[#8a8780] hover:text-[#b53333] hover:bg-[#b53333]/10 rounded transition cursor-pointer disabled:opacity-30 disabled:cursor-not-allowed"
                              >
                                <Trash2 className="w-3.5 h-3.5" />
                              </button>
                            </div>
                          </div>

                          <div className="flex items-center gap-1.5 mt-1 text-[10px] text-[#8a8780] font-mono">
                            <span className="truncate max-w-[115px]" title={`UUIDv7: ${file.id}`}>
                              {file.id.slice(0, 8)}…{file.id.slice(-4)}
                            </span>
                            <span>•</span>
                            <span>{formatBytes(file.file_size)}</span>
                            {isImage && file.width && file.height ? (
                              <>
                                <span>•</span>
                                <span>
                                  {file.width}×{file.height}
                                </span>
                              </>
                            ) : (
                              (file.chunk_count || file.entity_count || 0) > 0 && (
                                <>
                                  <span>•</span>
                                  <span>{file.chunk_count || file.entity_count} chunks</span>
                                </>
                              )
                            )}
                          </div>

                          {file.caption && (
                            <p className="text-[11px] text-[#5b5950] line-clamp-1 mt-1 italic font-serif">
                              &ldquo;{file.caption}&rdquo;
                            </p>
                          )}
                        </div>
                      </div>
                    </div>
                  );
                })}
              </div>
            )}
          </div>

          {/* Right Column: File Extracted Data Inspector */}
          <div className="hidden lg:flex lg:w-5/12 flex-col bg-[#FAF9F5] overflow-y-auto p-6 space-y-5">
            {!inspectedFile ? (
              <div className="flex-1 flex flex-col items-center justify-center text-center text-[#8a8780] space-y-2">
                <Eye className="w-8 h-8 stroke-[1.5]" />
                <p className="text-xs">
                  Select a file on the left to inspect extracted content &amp; metadata
                </p>
              </div>
            ) : (
              <>
                <div className="flex items-start justify-between gap-3 border-b border-[#E5E0D6] pb-4">
                  <div className="min-w-0">
                    <div className="flex items-center gap-2">
                      {getFileTypeIcon(inspectedFile.file_type, 'w-4 h-4')}
                      <span className="text-[10px] font-mono uppercase tracking-wider px-2 py-0.5 rounded bg-[#c96442]/15 text-[#c96442] font-bold">
                        {getFileFormatBadge(
                          inspectedFile.filename,
                          inspectedFile.extension,
                          inspectedFile.file_type
                        )}
                      </span>
                      <span className="text-[10px] font-mono uppercase tracking-wider px-2 py-0.5 rounded bg-[#EAE4D3] text-[#3d3a35] font-medium">
                        {inspectedFile.file_type}
                      </span>
                      <span className="text-[10px] font-mono text-[#8a8780]">
                        {formatBytes(inspectedFile.file_size)}
                      </span>
                    </div>
                    <h3 className="font-serif text-base font-medium text-[#141413] mt-1.5 break-all">
                      {inspectedFile.filename}
                    </h3>

                    {/* UUIDv7 Badge with Copy */}
                    <div className="flex items-center gap-1.5 mt-2">
                      <code className="text-[11px] font-mono bg-[#F5F4ED] text-[#3d3a35] px-2 py-0.5 rounded border border-[#E5E0D6]">
                        file_id: {inspectedFile.id}
                      </code>
                      <button
                        type="button"
                        onClick={(e) => handleCopyUuid(inspectedFile.id, e)}
                        className="p-1 text-[#8a8780] hover:text-[#141413] rounded hover:bg-[#EAE4D3] cursor-pointer"
                        title="Copy UUIDv7 file_id"
                      >
                        {copiedId === inspectedFile.id ? (
                          <Check className="w-3.5 h-3.5 text-[#2c6e49]" />
                        ) : (
                          <Copy className="w-3.5 h-3.5" />
                        )}
                      </button>
                    </div>
                  </div>

                  <div className="flex items-center gap-1.5 shrink-0">
                    <a
                      href={withAuthUrl(`${apiBase}/api/files/${inspectedFile.id}/content`)}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="p-2 text-[#5b5950] hover:text-[#141413] hover:bg-[#EAE4D3] rounded-xl transition"
                      title="Open raw file"
                    >
                      <ExternalLink className="w-4 h-4" />
                    </a>
                    <button
                      type="button"
                      onClick={() => onDeleteFile(inspectedFile.id)}
                      disabled={inspectedFile.status === 'deleting'}
                      className="p-2 text-[#8a8780] hover:text-[#b53333] hover:bg-[#b53333]/10 disabled:opacity-40 disabled:cursor-not-allowed rounded-xl transition cursor-pointer"
                      title={inspectedFile.status === 'deleting' ? 'File is being deleted...' : 'Delete file'}
                    >
                      <Trash2 className="w-4 h-4" />
                    </button>
                  </div>
                </div>

                {/* Action Buttons: Scope this file in Chat & Inspect Chunks */}
                <div className="space-y-2">
                  <div className="flex items-center gap-2">
                    <button
                      type="button"
                      onClick={() => onToggleSelectFile(inspectedFile.id)}
                      className={`flex-1 flex items-center justify-center gap-2 py-2 px-3 rounded-xl text-xs font-medium border transition cursor-pointer ${
                        selectedFileIds.includes(inspectedFile.id)
                          ? 'bg-[#c96442] text-white border-[#c96442]'
                          : 'bg-white hover:bg-[#F5F4ED] text-[#141413] border-[#E5E0D6]'
                      }`}
                    >
                      <CheckSquare className="w-3.5 h-3.5" />
                      {selectedFileIds.includes(inspectedFile.id)
                        ? 'Scoped for Chat Interaction (UUIDv7)'
                        : 'Scope file for Chat Interaction'}
                    </button>
                  </div>

                  {inspectedFile.file_type !== 'image' && (
                    <button
                      type="button"
                      onClick={() =>
                        setChunksModalFile({
                          id: inspectedFile.id,
                          filename: inspectedFile.filename,
                        })
                      }
                      className="w-full flex items-center justify-center gap-2 py-2 px-3 rounded-xl text-xs font-semibold bg-[#FAF9F5] hover:bg-[#EAE4D3] text-[#c96442] border border-[#c96442]/30 transition cursor-pointer shadow-2xs"
                      title="Xem và chỉnh sửa từng chunk của tài liệu này"
                    >
                      <Layers className="w-3.5 h-3.5" />
                      <span>Xem &amp; Quản lý Chunks ({inspectedFile.chunk_count || 0})</span>
                    </button>
                  )}
                </div>

                {/* Image Preview if Image */}
                {inspectedFile.file_type === 'image' && (
                  <div className="space-y-2">
                    <h4 className="text-[11px] font-medium text-[#8a8780] uppercase tracking-wider font-mono">
                      Image Preview ({inspectedFile.width || '?'}×{inspectedFile.height || '?'} px)
                    </h4>
                    <div className="rounded-xl border border-[#E5E0D6] bg-white p-2 flex items-center justify-center max-h-64 overflow-hidden">
                      <img
                        src={withAuthUrl(`${apiBase}/api/files/${inspectedFile.id}/content`)}
                        alt={inspectedFile.filename}
                        className="max-h-60 object-contain rounded-lg"
                      />
                    </div>
                  </div>
                )}

                {/* AI Vision Auto-Caption */}
                {inspectedFile.caption && (
                  <div className="space-y-1.5">
                    <h4 className="text-[11px] font-medium text-[#8a8780] uppercase tracking-wider font-mono">
                      AI Vision Caption
                    </h4>
                    <div className="p-3 rounded-xl bg-white border border-[#E5E0D6] text-xs text-[#1a1a18] font-serif leading-relaxed whitespace-pre-wrap">
                      {inspectedFile.caption}
                    </div>
                  </div>
                )}

                {/* Extracted OCR Text */}
                {inspectedFile.ocr_text && (
                  <div className="space-y-1.5">
                    <h4 className="text-[11px] font-medium text-[#8a8780] uppercase tracking-wider font-mono">
                      Extracted OCR Text
                    </h4>
                    <div className="p-3 rounded-xl bg-white border border-[#E5E0D6] text-xs text-[#3d3a35] font-mono leading-relaxed whitespace-pre-wrap max-h-48 overflow-y-auto">
                      {inspectedFile.ocr_text}
                    </div>
                  </div>
                )}

                {/* Extracted Metadata (Preview #1 removed) */}
                {inspectedFile.extracted_metadata &&
                  Object.keys(inspectedFile.extracted_metadata).length > 0 && (
                    <div className="space-y-2">
                      <h4 className="text-[11px] font-medium text-[#8a8780] uppercase tracking-wider font-mono pt-1">
                        Extracted Metadata
                      </h4>
                      <pre className="p-3 rounded-xl bg-[#191918] text-[#ecebe4] text-[11px] font-mono overflow-x-auto max-h-56">
                        {JSON.stringify(inspectedFile.extracted_metadata, null, 2)}
                      </pre>
                    </div>
                  )}
              </>
            )}
          </div>
        </div>
      </div>

      {/* Document Chunks Inspector & Editor Modal */}
      {chunksModalFile && (
        <DocumentChunksModal
          isOpen={!!chunksModalFile}
          onClose={() => setChunksModalFile(null)}
          fileId={chunksModalFile.id}
          filename={chunksModalFile.filename}
          apiBase={apiBase}
          onChunkUpdated={onRefreshFiles}
        />
      )}
    </div>
  );
}

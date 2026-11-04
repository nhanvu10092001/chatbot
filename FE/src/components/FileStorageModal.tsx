/**
 * @license
 * SPDX-License-Identifier: Apache-2.0
 */

import React, { useState, useMemo } from 'react';
import {
  X, Upload, Trash2, Search, FileText, Image as ImageIcon,
  FileCode, FileSpreadsheet, Presentation, CheckSquare, Square,
  Copy, Check, ExternalLink, Sparkles, RefreshCw, HardDrive, Eye
} from 'lucide-react';
import { StorageFileItem } from '../types';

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

function formatBytes(bytes: number): string {
  if (!bytes || bytes <= 0) return '0 B';
  const k = 1024;
  const sizes = ['B', 'KB', 'MB', 'GB'];
  const i = Math.floor(Math.log(bytes) / Math.log(k));
  return `${parseFloat((bytes / Math.pow(k, i)).toFixed(1))} ${sizes[i]}`;
}

export function getFileTypeIcon(fileType: string, className = 'w-4 h-4') {
  switch (fileType) {
    case 'image':
      return <ImageIcon className={`${className} text-pink-500`} />;
    case 'code':
      return <FileCode className={`${className} text-emerald-600`} />;
    case 'spreadsheet':
      return <FileSpreadsheet className={`${className} text-teal-600`} />;
    case 'presentation':
      return <Presentation className={`${className} text-amber-500`} />;
    default:
      return <FileText className={`${className} text-indigo-600`} />;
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
  const [inspectedFileId, setInspectedFileId] = useState<string | null>(initialInspectFileId || null);
  const [copiedId, setCopiedId] = useState<string | null>(null);
  const [isDragging, setIsDragging] = useState(false);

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
      if (activeTab === 'data' && f.file_type !== 'spreadsheet' && f.file_type !== 'presentation') return false;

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
      className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/60 backdrop-blur-xs animate-in fade-in duration-200"
      onClick={onClose}
      id="file-storage-modal"
    >
      <div
        className="bg-white border border-slate-200 rounded-2xl shadow-2xl w-full max-w-6xl h-[86vh] flex flex-col overflow-hidden"
        onClick={(e) => e.stopPropagation()}
      >
        {/* Top Bar */}
        <div className="flex items-center justify-between px-6 py-4 border-b border-slate-200 bg-slate-50/80">
          <div className="flex items-center gap-3">
            <div className="p-2.5 bg-indigo-600 text-white rounded-xl shadow-xs">
              <HardDrive className="w-5 h-5" />
            </div>
            <div>
              <h2 className="text-base font-bold text-slate-900 flex items-center gap-2">
                Unified File &amp; Multimodal Storage
                <span className="text-[11px] font-mono px-2 py-0.5 bg-indigo-50 text-indigo-700 border border-indigo-200 rounded-full">
                  UUIDv7 Powered
                </span>
              </h2>
              <p className="text-xs text-slate-500">
                Upload any file (up to 50MB) • Automatic Text, OCR, Vision Auto-Captioning &amp; CLIP ViT-L-14 Indexing
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2">
            {selectedFileIds.length > 0 && (
              <button
                type="button"
                onClick={onClose}
                className="flex items-center gap-1.5 px-3.5 py-2 bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-semibold rounded-xl shadow-xs transition cursor-pointer"
              >
                <Sparkles className="w-3.5 h-3.5" />
                Chat with {selectedFileIds.length} Selected File{selectedFileIds.length > 1 ? 's' : ''}
              </button>
            )}
            <button
              type="button"
              onClick={onRefreshFiles}
              className="p-2 text-slate-500 hover:text-indigo-600 hover:bg-slate-100 rounded-xl transition cursor-pointer"
              title="Refresh storage"
            >
              <RefreshCw className="w-4 h-4" />
            </button>
            <button
              type="button"
              onClick={onClose}
              className="p-2 text-slate-400 hover:text-slate-700 hover:bg-slate-100 rounded-xl transition cursor-pointer"
            >
              <X className="w-5 h-5" />
            </button>
          </div>
        </div>

        {/* Toolbar: Tabs + Search + Upload */}
        <div className="flex flex-wrap items-center justify-between gap-3 px-6 py-3 border-b border-slate-200 bg-white">
          <div className="flex items-center gap-1 bg-slate-100 p-1 rounded-xl">
            {(
              [
                { id: 'all', label: `All (${files.length})` },
                { id: 'document', label: `Docs (${files.filter((f) => f.file_type === 'document').length})` },
                { id: 'image', label: `Images (${files.filter((f) => f.file_type === 'image').length})` },
                { id: 'code', label: `Code (${files.filter((f) => f.file_type === 'code').length})` },
                {
                  id: 'data',
                  label: `Sheets & Slides (${files.filter((f) => f.file_type === 'spreadsheet' || f.file_type === 'presentation').length})`,
                },
              ] as { id: CategoryTab; label: string }[]
            ).map((tab) => (
              <button
                key={tab.id}
                type="button"
                onClick={() => setActiveTab(tab.id)}
                className={`px-3 py-1.5 rounded-lg text-xs font-semibold transition cursor-pointer ${
                  activeTab === tab.id
                    ? 'bg-white text-indigo-700 shadow-2xs'
                    : 'text-slate-600 hover:text-slate-900'
                }`}
              >
                {tab.label}
              </button>
            ))}
          </div>

          <div className="flex items-center gap-2.5 flex-1 max-w-md">
            <div className="relative flex-1">
              <Search className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
              <input
                type="text"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder="Search by filename, UUIDv7, caption, or OCR text..."
                className="w-full pl-8 pr-3 py-1.5 bg-slate-50 border border-slate-200 rounded-xl text-xs text-slate-800 focus:outline-none focus:border-indigo-500"
              />
            </div>

            <label
              className={`inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-xl text-xs font-semibold cursor-pointer transition shadow-2xs ${
                isUploading
                  ? 'bg-slate-100 text-slate-400 cursor-not-allowed'
                  : 'bg-indigo-600 hover:bg-indigo-700 text-white'
              }`}
            >
              <Upload className="w-3.5 h-3.5" />
              <span>{isUploading ? 'Uploading...' : 'Upload Files'}</span>
              <input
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
              />
            </label>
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
          <div className="w-full lg:w-7/12 border-r border-slate-200 overflow-y-auto p-4 space-y-2 bg-slate-50/40 relative">
            {isDragging && (
              <div className="absolute inset-3 z-20 bg-indigo-50/90 border-2 border-dashed border-indigo-500 rounded-2xl flex flex-col items-center justify-center text-indigo-700 font-semibold text-sm">
                <Upload className="w-8 h-8 mb-2 animate-bounce" />
                Drop any files here to upload &amp; extract (max 50MB)
              </div>
            )}

            <div className="flex items-center justify-between px-2 pb-1 text-[11px] text-slate-500">
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={() => {
                    const allIds = filteredFiles.map((f) => f.id);
                    const allSelected = allIds.every((id) => selectedFileIds.includes(id));
                    if (allSelected) {
                      onSetSelectedFileIds(selectedFileIds.filter((id) => !allIds.includes(id)));
                    } else {
                      onSetSelectedFileIds(Array.from(new Set([...selectedFileIds, ...allIds])));
                    }
                  }}
                  className="text-indigo-600 hover:underline font-medium cursor-pointer"
                >
                  Select / Deselect Visible
                </button>
                {selectedFileIds.length > 0 && (
                  <button
                    type="button"
                    onClick={() => onSetSelectedFileIds([])}
                    className="text-slate-400 hover:text-slate-600 cursor-pointer"
                  >
                    • Clear ({selectedFileIds.length})
                  </button>
                )}
              </div>
              <span className="font-mono text-[10px]">Showing {filteredFiles.length} file(s)</span>
            </div>

            {filteredFiles.length === 0 ? (
              <div className="flex flex-col items-center justify-center py-16 text-center text-slate-400 space-y-2">
                <HardDrive className="w-10 h-10 stroke-[1.2] text-slate-300" />
                <p className="text-sm font-medium text-slate-600">No files in this view</p>
                <p className="text-xs max-w-xs">
                  Drag &amp; drop PDFs, Word, Excel, CSV, PowerPoint, Code, or Images here to extract and index them.
                </p>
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
                          ? 'bg-white border-indigo-500 ring-2 ring-indigo-500/15 shadow-sm'
                          : isSelected
                            ? 'bg-indigo-50/40 border-indigo-200'
                            : 'bg-white border-slate-200/80 hover:border-indigo-200 hover:shadow-xs'
                      }`}
                    >
                      <div className="flex items-start gap-3">
                        {/* Checkbox for chat scoping */}
                        <button
                          type="button"
                          onClick={(e) => {
                            e.stopPropagation();
                            onToggleSelectFile(file.id);
                          }}
                          className="mt-0.5 text-slate-400 hover:text-indigo-600 cursor-pointer"
                          title="Select file for Chat interaction (by UUIDv7)"
                        >
                          {isSelected ? (
                            <CheckSquare className="w-4 h-4 text-indigo-600" />
                          ) : (
                            <Square className="w-4 h-4" />
                          )}
                        </button>

                        {/* Thumbnail or File Type Icon */}
                        {isImage ? (
                          <div className="w-12 h-12 rounded-lg bg-slate-100 border border-slate-200 overflow-hidden shrink-0 flex items-center justify-center">
                            <img
                              src={`${apiBase}/api/files/${file.id}/thumbnail`}
                              alt={file.filename}
                              className="w-full h-full object-cover"
                              onError={(e) => {
                                (e.target as HTMLImageElement).src = `${apiBase}/api/files/${file.id}/content`;
                              }}
                            />
                          </div>
                        ) : (
                          <div className="w-10 h-10 rounded-lg bg-slate-50 border border-slate-200/80 flex items-center justify-center shrink-0">
                            {getFileTypeIcon(file.file_type, 'w-5 h-5')}
                          </div>
                        )}

                        <div className="min-w-0 flex-1">
                          <div className="flex items-center justify-between gap-1">
                            <p className="text-xs font-semibold text-slate-800 truncate" title={file.filename}>
                              {file.filename}
                            </p>
                            <span
                              className={`px-1.5 py-0.5 rounded text-[9px] font-mono font-semibold shrink-0 ${
                                file.status === 'indexed'
                                  ? 'bg-emerald-50 text-emerald-700 border border-emerald-200'
                                  : file.status === 'processing' || file.status === 'pending'
                                    ? 'bg-indigo-50 text-indigo-700 border border-indigo-200 animate-pulse'
                                    : 'bg-rose-50 text-rose-700 border border-rose-200'
                              }`}
                            >
                              {file.status.toUpperCase()}
                            </span>
                          </div>

                          <div className="flex items-center gap-1.5 mt-1 text-[10px] text-slate-400 font-mono">
                            <span className="truncate max-w-[115px]" title={`UUIDv7: ${file.id}`}>
                              ID: {file.id.slice(0, 8)}…{file.id.slice(-4)}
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
                            <p className="text-[11px] text-slate-500 line-clamp-1 mt-1 italic">
                              "{file.caption}"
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
          <div className="hidden lg:flex lg:w-5/12 flex-col bg-white overflow-y-auto p-6 space-y-5">
            {!inspectedFile ? (
              <div className="flex-1 flex flex-col items-center justify-center text-center text-slate-400 space-y-2">
                <Eye className="w-8 h-8 stroke-[1.5]" />
                <p className="text-xs">Select a file on the left to inspect all extracted data &amp; metadata</p>
              </div>
            ) : (
              <>
                <div className="flex items-start justify-between gap-3 border-b border-slate-100 pb-4">
                  <div className="min-w-0">
                    <div className="flex items-center gap-2">
                      {getFileTypeIcon(inspectedFile.file_type, 'w-4 h-4')}
                      <span className="text-[10px] font-mono uppercase tracking-wider px-2 py-0.5 rounded bg-slate-100 text-slate-600 font-semibold">
                        {inspectedFile.file_type}
                      </span>
                      <span className="text-[10px] font-mono text-slate-400">
                        {formatBytes(inspectedFile.file_size)}
                      </span>
                    </div>
                    <h3 className="text-sm font-bold text-slate-900 mt-1.5 break-all">
                      {inspectedFile.filename}
                    </h3>

                    {/* UUIDv7 Badge with Copy */}
                    <div className="flex items-center gap-1.5 mt-2">
                      <code className="text-[11px] font-mono bg-slate-100 text-indigo-700 px-2 py-0.5 rounded border border-slate-200">
                        file_id: {inspectedFile.id}
                      </code>
                      <button
                        type="button"
                        onClick={(e) => handleCopyUuid(inspectedFile.id, e)}
                        className="p-1 text-slate-400 hover:text-indigo-600 rounded hover:bg-slate-100 cursor-pointer"
                        title="Copy UUIDv7 file_id"
                      >
                        {copiedId === inspectedFile.id ? (
                          <Check className="w-3.5 h-3.5 text-emerald-600" />
                        ) : (
                          <Copy className="w-3.5 h-3.5" />
                        )}
                      </button>
                    </div>
                  </div>

                  <div className="flex items-center gap-1.5 shrink-0">
                    <a
                      href={`${apiBase}/api/files/${inspectedFile.id}/content`}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="p-2 text-slate-500 hover:text-indigo-600 hover:bg-slate-100 rounded-xl transition"
                      title="Open raw file"
                    >
                      <ExternalLink className="w-4 h-4" />
                    </a>
                    <button
                      type="button"
                      onClick={() => onDeleteFile(inspectedFile.id)}
                      className="p-2 text-slate-400 hover:text-rose-600 hover:bg-rose-50 rounded-xl transition cursor-pointer"
                      title="Delete file"
                    >
                      <Trash2 className="w-4 h-4" />
                    </button>
                  </div>
                </div>

                {/* Action Button: Scope this file in Chat */}
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    onClick={() => onToggleSelectFile(inspectedFile.id)}
                    className={`flex-1 flex items-center justify-center gap-2 py-2 px-3 rounded-xl text-xs font-semibold border transition cursor-pointer ${
                      selectedFileIds.includes(inspectedFile.id)
                        ? 'bg-indigo-600 text-white border-indigo-600'
                        : 'bg-indigo-50/60 hover:bg-indigo-100/70 text-indigo-700 border-indigo-200'
                    }`}
                  >
                    <CheckSquare className="w-3.5 h-3.5" />
                    {selectedFileIds.includes(inspectedFile.id)
                      ? 'Selected for Chat Interaction (UUIDv7)'
                      : 'Select File for Chat Interaction'}
                  </button>
                </div>

                {/* Image Preview if Image */}
                {inspectedFile.file_type === 'image' && (
                  <div className="space-y-2">
                    <h4 className="text-[11px] font-bold text-slate-400 uppercase tracking-wider font-mono">
                      Image Preview ({inspectedFile.width || '?'}×{inspectedFile.height || '?'} px)
                    </h4>
                    <div className="rounded-xl border border-slate-200 bg-slate-50 p-2 flex items-center justify-center max-h-64 overflow-hidden">
                      <img
                        src={`${apiBase}/api/files/${inspectedFile.id}/content`}
                        alt={inspectedFile.filename}
                        className="max-h-60 object-contain rounded-lg"
                      />
                    </div>
                  </div>
                )}

                {/* AI Vision Auto-Caption */}
                {inspectedFile.caption && (
                  <div className="space-y-1.5">
                    <h4 className="text-[11px] font-bold text-slate-400 uppercase tracking-wider font-mono">
                      AI Vision Auto-Caption
                    </h4>
                    <div className="p-3 rounded-xl bg-indigo-50/40 border border-indigo-100 text-xs text-slate-700 leading-relaxed whitespace-pre-wrap">
                      {inspectedFile.caption}
                    </div>
                  </div>
                )}

                {/* Extracted OCR Text */}
                {inspectedFile.ocr_text && (
                  <div className="space-y-1.5">
                    <h4 className="text-[11px] font-bold text-slate-400 uppercase tracking-wider font-mono">
                      Extracted OCR Text
                    </h4>
                    <div className="p-3 rounded-xl bg-slate-50 border border-slate-200 text-xs text-slate-700 font-mono leading-relaxed whitespace-pre-wrap max-h-48 overflow-y-auto">
                      {inspectedFile.ocr_text}
                    </div>
                  </div>
                )}

                {/* Extracted Content Preview & Metadata */}
                {inspectedFile.extracted_metadata &&
                  Object.keys(inspectedFile.extracted_metadata).length > 0 && (
                    <div className="space-y-2">
                      {inspectedFile.extracted_metadata.content_preview && (
                        <div className="space-y-1.5">
                          <h4 className="text-[11px] font-bold text-slate-400 uppercase tracking-wider font-mono">
                            Extracted Content Preview
                          </h4>
                          <div className="p-3 rounded-xl bg-slate-50 border border-slate-200 text-xs text-slate-700 font-mono leading-relaxed whitespace-pre-wrap max-h-48 overflow-y-auto">
                            {inspectedFile.extracted_metadata.content_preview}
                          </div>
                        </div>
                      )}

                      <h4 className="text-[11px] font-bold text-slate-400 uppercase tracking-wider font-mono pt-1">
                        Extracted File Metadata
                      </h4>
                      <pre className="p-3 rounded-xl bg-slate-900 text-slate-100 text-[11px] font-mono overflow-x-auto max-h-56">
                        {JSON.stringify(inspectedFile.extracted_metadata, null, 2)}
                      </pre>
                    </div>
                  )}
              </>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}

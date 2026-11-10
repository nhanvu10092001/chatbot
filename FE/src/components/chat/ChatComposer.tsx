/**
 * @license
 * SPDX-License-Identifier: Apache-2.0
 */

import React, { useState, useRef, useEffect } from 'react';
import {
  ArrowUp,
  Loader2,
  Sparkles,
  Check,
  FolderOpen,
  ChevronDown,
  Plus,
  X,
  Search,
  CheckSquare,
  Square as SquareIcon,
  HardDrive,
  Eye,
  Brain,
  Zap,
  SlidersHorizontal,
  PenTool,
  Wand2,
  Mic,
  MicOff,
  FolderKanban,
  Server,
} from 'lucide-react';
import {
  StorageFileItem,
  ChatAttachment,
  UpstreamModelItem,
  ToolCatalogItem,
  SkillItem,
  ResponseStyleItem,
  ProjectItem,
} from '../../types';
import {
  ALLOWED_UPLOAD_ACCEPT,
  formatBytes,
  getFileFormatBadge,
  getFileTypeIcon,
} from '../FileStorageModal';
import { withAuthUrl } from '../../authClient';
import { isAttachmentImage, resolveAttachmentImageUrl } from './attachmentUtils';

export interface ChatComposerProps {
  isEmptyStateView: boolean;
  input: string;
  onChangeInput: (val: string) => void;
  attachments: ChatAttachment[];
  isUploadingAttachment: boolean;
  onAttachImageChange: (e: React.ChangeEvent<HTMLInputElement>) => void;
  onPaste: (e: React.ClipboardEvent<HTMLTextAreaElement>) => void;
  onRemoveAttachment: (idx: number) => void;
  onSend: () => void;
  isStreaming: boolean;
  onStopGeneration?: () => void;
  files: StorageFileItem[];
  selectedFileIds: string[];
  onToggleSelectFile: (id: string) => void;
  onSetSelectedFileIds: (ids: string[]) => void;
  onOpenStorageModal: (inspectFileId?: string) => void;
  apiBase: string;
  models: UpstreamModelItem[];
  selectedModelId: string;
  onSelectModel: (modelId: string) => void;
  thinkingMode: boolean;
  onToggleThinkingMode: () => void;
  toolsCatalog: ToolCatalogItem[];
  enabledTools: string[];
  onSetEnabledTools: (tools: string[]) => void;
  skills: SkillItem[];
  activeSkillIds: string[];
  onToggleSkill: (skillId: string) => void;
  onOpenSkillsModal: () => void;
  styles: ResponseStyleItem[];
  selectedStyle: string;
  onSelectStyle: (styleId: string) => void;
  activeProject?: ProjectItem | null;
  onOpenProjectsModal?: () => void;
  onOpenSettings?: (initialTab?: any) => void;
  estimatedTokens: number;
}

export default function ChatComposer({
  isEmptyStateView,
  input,
  onChangeInput,
  attachments,
  isUploadingAttachment,
  onAttachImageChange,
  onPaste,
  onRemoveAttachment,
  onSend,
  isStreaming,
  onStopGeneration,
  files,
  selectedFileIds,
  onToggleSelectFile,
  onSetSelectedFileIds,
  onOpenStorageModal,
  apiBase,
  models,
  selectedModelId,
  onSelectModel,
  thinkingMode,
  onToggleThinkingMode,
  toolsCatalog,
  enabledTools,
  onSetEnabledTools,
  skills,
  activeSkillIds,
  onToggleSkill,
  onOpenSkillsModal,
  styles,
  selectedStyle,
  onSelectStyle,
  activeProject,
  onOpenProjectsModal,
  onOpenSettings,
  estimatedTokens,
}: ChatComposerProps) {
  const [isModelDropdownOpen, setIsModelDropdownOpen] = useState(false);
  const [isFileDropdownOpen, setIsFileDropdownOpen] = useState(false);
  const [isToolsDropdownOpen, setIsToolsDropdownOpen] = useState(false);
  const [isStyleDropdownOpen, setIsStyleDropdownOpen] = useState(false);
  const [showSlashMenu, setShowSlashMenu] = useState(false);
  const [isEnhancingPrompt, setIsEnhancingPrompt] = useState(false);
  const [isListening, setIsListening] = useState(false);
  const [fileSearchQuery, setFileSearchQuery] = useState('');

  const modelDropdownRef = useRef<HTMLDivElement>(null);
  const dropdownRef = useRef<HTMLDivElement>(null);
  const toolsDropdownRef = useRef<HTMLDivElement>(null);
  const styleDropdownRef = useRef<HTMLDivElement>(null);
  const chatImageInputRef = useRef<HTMLInputElement>(null);
  const recognitionRef = useRef<any>(null);
  const streamingStartedAtRef = useRef<number>(0);

  useEffect(() => {
    if (isStreaming) {
      streamingStartedAtRef.current = Date.now();
    }
  }, [isStreaming]);

  const handleSafeStopGeneration = () => {
    // Prevent accidental double-click / rapid tap on send button from immediately triggering cancel
    if (Date.now() - streamingStartedAtRef.current < 450) {
      return;
    }
    onStopGeneration?.();
  };

  useEffect(() => {
    const handleClickOutside = (e: MouseEvent) => {
      if (dropdownRef.current && !dropdownRef.current.contains(e.target as Node)) {
        setIsFileDropdownOpen(false);
      }
      if (modelDropdownRef.current && !modelDropdownRef.current.contains(e.target as Node)) {
        setIsModelDropdownOpen(false);
      }
      if (toolsDropdownRef.current && !toolsDropdownRef.current.contains(e.target as Node)) {
        setIsToolsDropdownOpen(false);
      }
      if (styleDropdownRef.current && !styleDropdownRef.current.contains(e.target as Node)) {
        setIsStyleDropdownOpen(false);
      }
    };
    document.addEventListener('mousedown', handleClickOutside);
    return () => document.removeEventListener('mousedown', handleClickOutside);
  }, []);

  useEffect(() => {
    if (input.startsWith('/') && !input.includes(' ')) {
      setShowSlashMenu(true);
    } else {
      setShowSlashMenu(false);
    }
  }, [input]);

  const filteredDropdownFiles = files.filter((f) => {
    if (!fileSearchQuery.trim()) return true;
    const q = fileSearchQuery.toLowerCase();
    return (
      f.filename.toLowerCase().includes(q) ||
      f.id.toLowerCase().includes(q) ||
      f.file_type.toLowerCase().includes(q)
    );
  });

  const getFileById = (id: string) => files.find((f) => f.id === id);

  const activeModelObj =
    models.find((m) => m.id === selectedModelId) ||
    models[0] || {
      id: selectedModelId || '',
      display_name: selectedModelId || (models.length > 0 ? models[0].display_name : 'Chưa có model'),
      description: 'Chưa có model khả dụng. Vui lòng cấu hình trong Cài đặt -> Nhà cung cấp AI.',
      supports_thinking: false,
      supports_vision: false,
      supports_tools: false,
    };

  const activeStyleObj =
    styles.find((st) => st.id === selectedStyle) ||
    styles[0] || { id: 'normal', name: 'Normal', description: 'Default Claude style' };

  const slashFilter = input.startsWith('/') ? input.slice(1).toLowerCase() : '';
  const matchingSlashSkills = skills.filter(
    (sk) =>
      !slashFilter ||
      sk.slug.toLowerCase().includes(slashFilter) ||
      sk.name.toLowerCase().includes(slashFilter)
  );

  const toggleToolName = (toolName: string) => {
    if (enabledTools.includes(toolName)) {
      onSetEnabledTools(enabledTools.filter((t) => t !== toolName));
    } else {
      onSetEnabledTools([...enabledTools, toolName]);
    }
  };

  const toggleToolCategory = (category: string) => {
    const catTools = toolsCatalog.filter((t) => t.category === category).map((t) => t.name);
    const allEnabled = catTools.every((name) => enabledTools.includes(name));
    if (allEnabled) {
      onSetEnabledTools(enabledTools.filter((name) => !catTools.includes(name)));
    } else {
      const merged = Array.from(new Set([...enabledTools, ...catTools]));
      onSetEnabledTools(merged);
    }
  };

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.nativeEvent.isComposing) return;
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      onSend();
    }
  };

  const handleEnhancePrompt = async () => {
    if (!input.trim() || isEnhancingPrompt) return;
    setIsEnhancingPrompt(true);
    try {
      const res = await fetch(`${apiBase}/api/chat/enhance-prompt`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        credentials: 'include',
        body: JSON.stringify({
          prompt: input.trim(),
          model_id: selectedModelId,
        }),
      });
      if (res.ok) {
        const data = await res.json();
        if (data.enhanced_prompt) {
          onChangeInput(data.enhanced_prompt);
        }
      }
    } catch {
      // ignore error
    } finally {
      setIsEnhancingPrompt(false);
    }
  };

  const handleToggleVoiceDictation = () => {
    const SpeechRecognition =
      (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition;
    if (!SpeechRecognition) {
      alert('Speech recognition is not supported in this browser.');
      return;
    }

    if (isListening && recognitionRef.current) {
      recognitionRef.current.stop();
      setIsListening(false);
      return;
    }

    const recognition = new SpeechRecognition();
    recognition.lang = typeof navigator !== 'undefined' ? (navigator.language || 'vi-VN') : 'vi-VN';
    recognition.interimResults = false;
    recognition.maxAlternatives = 1;

    recognition.onresult = (event: any) => {
      const transcript = event.results[0][0].transcript;
      onChangeInput(input ? `${input} ${transcript}` : transcript);
    };
    recognition.onend = () => {
      setIsListening(false);
    };
    recognition.onerror = () => {
      setIsListening(false);
    };

    recognitionRef.current = recognition;
    recognition.start();
    setIsListening(true);
  };

  return (
    <div className="relative flex w-full flex-col gap-2 rounded-2xl border border-[var(--border-main)] bg-[var(--bg-card)] px-3.5 pt-3 pb-2.5 shadow-[0_2px_12px_rgba(20,20,19,0.05)] focus-within:border-[#c96442]/60 transition-all">
      {/* Slash Command Autocomplete Menu */}
      {showSlashMenu && matchingSlashSkills.length > 0 && (
        <div className="absolute bottom-full left-0 mb-2 w-80 sm:w-96 rounded-2xl border border-[var(--border-main)] bg-[var(--bg-card)] shadow-2xl z-40 overflow-hidden">
          <div className="px-3 py-2 border-b border-[var(--border-main)] bg-[var(--bg-sidebar)]/60 flex items-center justify-between text-[11px] font-medium text-[var(--text-secondary)]">
            <span>Claude Slash Skills (`/slug`)</span>
            <button
              type="button"
              onClick={() => {
                setShowSlashMenu(false);
                onOpenSkillsModal();
              }}
              className="text-[#c96442] hover:underline"
            >
              Manage Skills
            </button>
          </div>
          <div className="max-h-56 overflow-y-auto divide-y divide-[var(--border-main)]">
            {matchingSlashSkills.map((sk) => {
              const isSkillActive = activeSkillIds.includes(sk.id);
              return (
                <button
                  key={sk.id}
                  type="button"
                  onClick={() => {
                    if (!isSkillActive) onToggleSkill(sk.id);
                    onChangeInput('');
                    setShowSlashMenu(false);
                  }}
                  className="w-full px-3.5 py-2.5 text-left hover:bg-[var(--bg-hover)]/60 flex items-start justify-between gap-2 transition-colors"
                >
                  <div>
                    <div className="flex items-center gap-2">
                      <span className="text-xs font-medium text-[var(--text-primary)]">
                        {sk.name}
                      </span>
                      <span className="text-[10px] font-mono px-1.5 py-0.5 rounded bg-[var(--bg-sidebar)] text-[#c96442]">
                        /{sk.slug}
                      </span>
                    </div>
                    <p className="text-[11px] text-[var(--text-secondary)] line-clamp-1 mt-0.5">
                      {sk.description}
                    </p>
                  </div>
                  {isSkillActive && (
                    <span className="text-[10px] px-1.5 py-0.5 rounded bg-[#c96442] text-white shrink-0">
                      Active
                    </span>
                  )}
                </button>
              );
            })}
          </div>
        </div>
      )}

      {/* Active Skills & Project Badges inside Composer */}
      {(activeSkillIds.length > 0 || activeProject) && (
        <div className="flex flex-wrap items-center gap-1.5 pb-0.5">
          {activeProject && (
            <span
              onClick={onOpenProjectsModal}
              className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-lg bg-[#c96442]/12 border border-[#c96442]/30 text-[#c96442] text-[11px] font-medium cursor-pointer"
            >
              <FolderKanban className="w-3 h-3" />
              <span>Project: {activeProject.name}</span>
            </span>
          )}
          {activeSkillIds.map((sid) => {
            const sk = skills.find((s) => s.id === sid || s.slug === sid);
            if (!sk) return null;
            return (
              <span
                key={sid}
                className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-lg bg-[#c96442]/15 text-[#c96442] text-[11px] font-medium"
              >
                <Sparkles className="w-3 h-3" />
                <span>/{sk.slug}</span>
                <button
                  type="button"
                  onClick={() => onToggleSkill(sk.id)}
                  className="hover:text-[#141413] p-0.5 cursor-pointer"
                >
                  <X className="w-2.5 h-2.5" />
                </button>
              </span>
            );
          })}
        </div>
      )}

      {/* Textarea Input */}
      <textarea
        value={input}
        onChange={(e) => onChangeInput(e.target.value)}
        onKeyDown={handleKeyDown}
        onPaste={onPaste}
        placeholder={
          attachments.length > 0
            ? 'Ask about the attached file(s) or image(s)...'
            : selectedFileIds.length > 0
              ? `Reply to Claude (${selectedFileIds.length} UUIDv7 file${selectedFileIds.length > 1 ? 's' : ''} scoped)...`
              : isEmptyStateView
                ? 'How can I help you today? (Attach files, paste, or type / for Skills)'
                : 'Reply to Claude... (Attach files, paste, or type / for Skills)'
        }
        rows={1}
        className="block max-h-64 min-h-7 w-full resize-none bg-transparent font-sans text-[15px] leading-relaxed text-[var(--text-primary)] outline-none placeholder:text-[#9a9893]"
        id="chat-input-textarea"
      />

      {/* Quick Action prompt chips when a file or image is attached */}
      {attachments.length > 0 && !input.trim() && (
        <div className="flex flex-wrap items-center gap-1.5 pt-0.5">
          {attachments.some((a) => isAttachmentImage(a)) ? (
            <>
              <button
                type="button"
                onClick={() =>
                  onChangeInput(
                    'Inspect this image in detail, extract any visible text/OCR, and explain what it shows.'
                  )
                }
                className="px-2.5 py-1 bg-[var(--bg-primary)] hover:bg-[var(--bg-hover)] text-[var(--text-primary)] border border-[var(--border-main)] rounded-lg text-[11px] font-medium cursor-pointer transition"
              >
                Inspect image with Vision
              </button>
              <button
                type="button"
                onClick={() =>
                  onChangeInput(
                    'Find visually similar images in my storage and compare them with this uploaded image.'
                  )
                }
                className="px-2.5 py-1 bg-[var(--bg-primary)] hover:bg-[var(--bg-hover)] text-[var(--text-primary)] border border-[var(--border-main)] rounded-lg text-[11px] font-medium cursor-pointer transition"
              >
                Find similar images (CLIP)
              </button>
            </>
          ) : (
            <>
              <button
                type="button"
                onClick={() =>
                  onChangeInput(
                    'Hãy đọc và tóm tắt chi tiết nội dung chính của tài liệu đính kèm này.'
                  )
                }
                className="px-2.5 py-1 bg-[var(--bg-primary)] hover:bg-[var(--bg-hover)] text-[var(--text-primary)] border border-[var(--border-main)] rounded-lg text-[11px] font-medium cursor-pointer transition"
              >
                Summarize attached file
              </button>
              <button
                type="button"
                onClick={() =>
                  onChangeInput(
                    'Trích xuất các số liệu, điểm quan trọng và kết luận từ tài liệu đính kèm này.'
                  )
                }
                className="px-2.5 py-1 bg-[var(--bg-primary)] hover:bg-[var(--bg-hover)] text-[var(--text-primary)] border border-[var(--border-main)] rounded-lg text-[11px] font-medium cursor-pointer transition"
              >
                Extract key insights &amp; data
              </button>
            </>
          )}
        </div>
      )}

      {/* Attachments & Scoped UUIDv7 File Cards Strip */}
      {(attachments.length > 0 || selectedFileIds.length > 0) && (
        <div className="flex flex-wrap items-center gap-2 pt-1">
          {attachments.map((att, idx) => {
            const isImg = isAttachmentImage(att);
            const imgUrl = isImg ? resolveAttachmentImageUrl(att, apiBase) : '';
            const badge = getFileFormatBadge(att.filename, att.extension, att.file_type);
            const sizeStr = att.file_size ? formatBytes(att.file_size) : '';
            return (
              <div
                key={`att-${idx}`}
                onClick={() => {
                  if (att.file_id) onOpenStorageModal(att.file_id);
                }}
                className="group/thumbnail relative flex items-center gap-2.5 rounded-xl border border-[var(--border-main)] bg-[var(--bg-primary)] p-2 pr-7 shadow-2xs hover:border-[#c96442]/50 transition cursor-pointer max-w-[240px]"
                title={`${att.filename} (${badge}${sizeStr ? ` • ${sizeStr}` : ''})`}
              >
                {isImg && imgUrl ? (
                  <div className="relative w-11 h-11 rounded-lg overflow-hidden border border-[var(--border-main)] bg-[var(--bg-card)] shrink-0">
                    <img
                      src={imgUrl}
                      alt={att.filename}
                      className="h-full w-full object-cover"
                      onError={(e) => {
                        const el = e.target as HTMLImageElement;
                        if (att.file_id) {
                          const fb = withAuthUrl(`${apiBase}/api/files/${att.file_id}/content`);
                          if (el.src !== fb) el.src = fb;
                        }
                      }}
                    />
                    <span className="absolute bottom-0 right-0 px-1 py-px bg-[#141413]/80 text-white text-[8px] font-mono font-bold uppercase rounded-tl">
                      {badge}
                    </span>
                  </div>
                ) : (
                  <div className="w-11 h-11 rounded-lg border border-[var(--border-main)] bg-[var(--bg-card)] flex flex-col items-center justify-center shrink-0 gap-0.5">
                    {getFileTypeIcon(att.file_type || 'document', 'w-4 h-4')}
                    <span className="px-1 py-px bg-[#c96442]/15 text-[#c96442] text-[8.5px] font-mono font-bold uppercase rounded">
                      {badge}
                    </span>
                  </div>
                )}

                <div className="min-w-0 flex-1">
                  <div className="text-xs font-medium text-[var(--text-primary)] truncate">
                    {att.filename}
                  </div>
                  <div className="flex items-center gap-1 text-[10px] font-mono text-[#8a8780] mt-0.5">
                    <span className="px-1 py-px rounded bg-[#EAE4D3] dark:bg-zinc-800 text-[#3d3a35] dark:text-zinc-300 font-bold uppercase">
                      {badge}
                    </span>
                    {sizeStr && (
                      <>
                        <span>•</span>
                        <span>{sizeStr}</span>
                      </>
                    )}
                  </div>
                </div>

                <button
                  type="button"
                  onClick={(e) => {
                    e.stopPropagation();
                    onRemoveAttachment(idx);
                  }}
                  className="absolute top-1.5 right-1.5 flex size-5 items-center justify-center rounded-full bg-[#1a1a18]/80 text-white opacity-80 group-hover/thumbnail:opacity-100 hover:bg-[#b53333] cursor-pointer transition"
                  aria-label="Remove attachment"
                >
                  <X className="size-3" />
                </button>
              </div>
            );
          })}

          {selectedFileIds
            .filter((fid) => !attachments.some((a) => a.file_id === fid))
            .map((fid) => {
              const fileObj = getFileById(fid);
              const isImg = fileObj?.file_type === 'image';
              const badge = getFileFormatBadge(
                fileObj?.filename,
                fileObj?.extension,
                fileObj?.file_type
              );
              const sizeStr = fileObj?.file_size ? formatBytes(fileObj.file_size) : '';
              const thumbUrl = isImg
                ? withAuthUrl(
                    fileObj?.thumbnail_url
                      ? `${apiBase}${fileObj.thumbnail_url}`
                      : `${apiBase}/api/files/${fid}/thumbnail`
                  )
                : '';

              return (
                <div
                  key={fid}
                  onClick={() => onOpenStorageModal(fid)}
                  className="group/scoped relative flex items-center gap-2 rounded-xl border border-[var(--border-main)] bg-[var(--bg-primary)] p-1.5 pr-6 shadow-2xs hover:border-[#c96442]/50 transition cursor-pointer max-w-[230px]"
                  title={`Scoped UUIDv7: ${fid} (${fileObj?.filename || 'File'})`}
                >
                  {isImg && thumbUrl ? (
                    <div className="relative w-9 h-9 rounded-lg overflow-hidden border border-[var(--border-main)] bg-[var(--bg-card)] shrink-0">
                      <img
                        src={thumbUrl}
                        alt={fileObj?.filename || 'Image'}
                        className="w-full h-full object-cover"
                        onError={(e) => {
                          const el = e.target as HTMLImageElement;
                          const fb = withAuthUrl(`${apiBase}/api/files/${fid}/content`);
                          if (el.src !== fb) el.src = fb;
                        }}
                      />
                      <span className="absolute bottom-0 right-0 px-1 py-px bg-[#141413]/80 text-white text-[7.5px] font-mono font-bold uppercase rounded-tl">
                        {badge}
                      </span>
                    </div>
                  ) : (
                    <div className="w-9 h-9 rounded-lg border border-[var(--border-main)] bg-[var(--bg-card)] flex flex-col items-center justify-center shrink-0 gap-0.5">
                      {getFileTypeIcon(fileObj?.file_type || 'document', 'w-3.5 h-3.5')}
                      <span className="px-1 py-px bg-[#c96442]/15 text-[#c96442] text-[8px] font-mono font-bold uppercase rounded">
                        {badge}
                      </span>
                    </div>
                  )}

                  <div className="min-w-0 flex-1">
                    <div className="text-xs font-medium text-[var(--text-primary)] truncate">
                      {fileObj ? fileObj.filename : `File ${fid.slice(0, 6)}`}
                    </div>
                    <div className="flex items-center gap-1 text-[9.5px] font-mono text-[#8a8780]">
                      <span className="uppercase font-bold text-[#c96442]">{badge}</span>
                      {sizeStr && (
                        <>
                          <span>•</span>
                          <span>{sizeStr}</span>
                        </>
                      )}
                    </div>
                  </div>

                  <button
                    type="button"
                    onClick={(e) => {
                      e.stopPropagation();
                      onToggleSelectFile(fid);
                    }}
                    className="absolute top-1 right-1 flex size-4 items-center justify-center rounded-full text-[#8a8780] hover:bg-[#1a1a18]/10 hover:text-[var(--text-primary)] cursor-pointer"
                    title="Remove from scope"
                  >
                    <X className="w-3 h-3" />
                  </button>
                </div>
              );
            })}
        </div>
      )}

      {/* Composer Bottom Toolbar */}
      <div className="flex w-full items-center gap-1 pt-0.5 overflow-x-auto no-scrollbar sm:overflow-visible">
        <input
          ref={chatImageInputRef}
          type="file"
          multiple
          accept={ALLOWED_UPLOAD_ACCEPT}
          onChange={onAttachImageChange}
          className="hidden"
          id="chat-image-upload-input"
        />

        {/* + Add Attachment Button */}
        <button
          type="button"
          onClick={() => chatImageInputRef.current?.click()}
          disabled={isUploadingAttachment || isStreaming}
          aria-label="Add file or image attachment"
          title="Attach files (PDF, DOCX, XLSX, CSV, PPTX, Code) or images (PNG, JPG, WEBP)"
          className="flex size-8 shrink-0 items-center justify-center rounded-lg border border-transparent hover:border-[var(--border-main)] text-[var(--text-secondary)] transition-colors hover:bg-[#1a1a18]/5 hover:text-[var(--text-primary)] disabled:opacity-40 cursor-pointer"
          id="attach-chat-image-btn"
        >
          {isUploadingAttachment ? (
            <Loader2 className="size-4 animate-spin text-[#c96442]" />
          ) : (
            <Plus className="size-4" />
          )}
        </button>

        {/* Extended Thinking Mode Toggle (2 Chế độ: Thinking ↔ Không thinking) */}
        <button
          type="button"
          onClick={onToggleThinkingMode}
          title={
            thinkingMode
              ? 'Chế độ Thinking: Đang BẬT suy nghĩ từng bước. Bấm để chuyển sang Không thinking.'
              : 'Chế độ Không thinking: Đang vô hiệu hóa suy nghĩ (phản hồi trực tiếp, nhanh hơn). Bấm để BẬT Thinking.'
          }
          aria-label={thinkingMode ? 'Chế độ Thinking đang bật' : 'Chế độ Không thinking đang bật'}
          className={`flex h-8 items-center gap-1.5 rounded-lg px-2.5 text-xs font-medium transition-colors cursor-pointer border ${
            thinkingMode
              ? 'bg-[#c96442]/15 text-[#c96442] border-[#c96442]/35 shadow-2xs'
              : 'border-[var(--border-main)]/50 text-[var(--text-secondary)] hover:bg-[#1a1a18]/5 hover:text-[var(--text-primary)] hover:border-[var(--border-main)]'
          }`}
          id="thinking-mode-toggle-btn"
        >
          {thinkingMode ? (
            <>
              <Brain className="size-3.5 text-[#c96442] shrink-0" />
              <span>Thinking</span>
              <span className="text-[10px] font-semibold px-1 py-0.2 rounded bg-[#c96442]/20 text-[#c96442] font-mono leading-none">
                Bật
              </span>
            </>
          ) : (
            <>
              <Zap className="size-3.5 text-[var(--text-secondary)] shrink-0" />
              <span>Không thinking</span>
              <span className="text-[10px] font-medium px-1 py-0.2 rounded bg-[#1a1a18]/5 dark:bg-white/10 text-[var(--text-secondary)] font-mono leading-none">
                Tắt
              </span>
            </>
          )}
        </button>

        {/* Search & Tools Popover (`SlidersHorizontal`) */}
        <div className="relative" ref={toolsDropdownRef}>
          <button
            type="button"
            onClick={() => setIsToolsDropdownOpen((v) => !v)}
            title="Search & Tools Selection (17 Agent Tools)"
            className={`flex h-8 items-center gap-1.5 rounded-lg px-2.5 text-xs font-medium transition-colors cursor-pointer border ${
              enabledTools.length < toolsCatalog.length
                ? 'bg-[#c96442]/12 text-[#c96442] border-[#c96442]/30'
                : 'border-transparent text-[var(--text-secondary)] hover:bg-[#1a1a18]/5 hover:text-[var(--text-primary)]'
            }`}
            id="tools-popover-btn"
          >
            <SlidersHorizontal className="size-3.5" />
            <span className="hidden md:inline">Tools</span>
            <span className="text-[10.5px] font-mono opacity-80">
              {enabledTools.length}/{toolsCatalog.length || 17}
            </span>
          </button>

          {isToolsDropdownOpen && (
            <div
              className={`absolute ${
                isEmptyStateView ? 'top-full mt-2' : 'bottom-full mb-2'
              } left-0 w-80 sm:w-96 max-w-[calc(100vw-2rem)] bg-[var(--bg-card)] border border-[var(--border-main)] rounded-2xl shadow-2xl z-40 overflow-hidden flex flex-col`}
            >
              <div className="px-3.5 py-2.5 bg-[var(--bg-sidebar)]/60 border-b border-[var(--border-main)] flex items-center justify-between">
                <span className="text-xs font-medium text-[var(--text-primary)]">
                  Search &amp; Agent Tools ({enabledTools.length}/{toolsCatalog.length})
                </span>
                <div className="flex items-center gap-2 text-[11px]">
                  <button
                    type="button"
                    onClick={() => onSetEnabledTools(toolsCatalog.map((t) => t.name))}
                    className="text-[#c96442] hover:underline font-medium cursor-pointer"
                  >
                    Enable all
                  </button>
                  <span>•</span>
                  <button
                    type="button"
                    onClick={() => onSetEnabledTools([])}
                    className="text-[var(--text-secondary)] hover:underline cursor-pointer"
                  >
                    None
                  </button>
                </div>
              </div>

              <div className="max-h-64 overflow-y-auto p-2.5 space-y-3">
                {Array.from(new Set(toolsCatalog.map((t) => t.category))).map((cat) => {
                  const catItems = toolsCatalog.filter((t) => t.category === cat);
                  if (catItems.length === 0) return null;
                  const catLabels: Record<string, string> = {
                    rag_storage: 'Workspace Files & Vision RAG',
                    web_research: 'Web Search & Media',
                    memory_tasks: 'Personal Memory & Daily Tasks',
                    utilities: 'Analysis & Utilities',
                    rag: 'Storage & Multimodal RAG',
                    web: 'Live Web Search & Scraping',
                    memory: 'Personal Memory & Daily Tasks',
                    utility: 'Time, Weather & Briefing',
                  };
                  const allOn = catItems.every((i) => enabledTools.includes(i.name));

                  return (
                    <div key={cat} className="space-y-1">
                      <div className="flex items-center justify-between px-1.5">
                        <span className="text-[10.5px] font-semibold uppercase tracking-wider text-[var(--text-secondary)]">
                          {(catItems[0] as any)?.category_label || catLabels[cat] || cat}
                        </span>
                        <button
                          type="button"
                          onClick={() => toggleToolCategory(cat)}
                          className="text-[10px] text-[#c96442] hover:underline"
                        >
                          {allOn ? 'Disable group' : 'Enable group'}
                        </button>
                      </div>
                      <div className="space-y-0.5">
                        {catItems.map((tool) => {
                          const checked = enabledTools.includes(tool.name);
                          return (
                            <div
                              key={tool.name}
                              onClick={() => toggleToolName(tool.name)}
                              className="flex items-center justify-between px-2 py-1.5 rounded-lg hover:bg-[var(--bg-hover)]/60 cursor-pointer text-xs"
                            >
                              <div className="min-w-0 pr-2">
                                <div className="font-mono text-[11px] text-[var(--text-primary)] truncate">
                                  {tool.name}
                                </div>
                                <div className="text-[10px] text-[var(--text-secondary)] truncate">
                                  {tool.description}
                                </div>
                              </div>
                              <div
                                className={`w-4 h-4 rounded flex items-center justify-center shrink-0 ${
                                  checked
                                    ? 'bg-[#c96442] text-white'
                                    : 'border border-[var(--border-main)]'
                                }`}
                              >
                                {checked && <Check className="w-2.5 h-2.5" />}
                              </div>
                            </div>
                          );
                        })}
                      </div>
                    </div>
                  );
                })}
              </div>

              {/* MCP Servers Shortcut Footer */}
              <div className="p-2 bg-[var(--bg-sidebar)]/80 border-t border-[var(--border-main)] flex items-center justify-between">
                <button
                  type="button"
                  onClick={() => {
                    setIsToolsDropdownOpen(false);
                    if (onOpenSettings) onOpenSettings('mcp');
                  }}
                  className="w-full py-1.5 px-2.5 rounded-xl text-xs font-medium text-[#c96442] hover:bg-[#c96442]/10 transition flex items-center justify-center gap-1.5 cursor-pointer"
                >
                  <Server className="size-3.5" />
                  <span>Quản lý Máy chủ MCP...</span>
                </button>
              </div>
            </div>
          )}
        </div>

        {/* Writing Style Selector (`PenTool`) */}
        <div className="relative" ref={styleDropdownRef}>
          <button
            type="button"
            onClick={() => setIsStyleDropdownOpen((v) => !v)}
            title="Claude Writing Style (Normal, Concise, Explanatory, Formal)"
            className={`flex h-8 items-center gap-1.5 rounded-lg px-2.5 text-xs font-medium transition-colors cursor-pointer border ${
              selectedStyle !== 'normal'
                ? 'bg-[#c96442]/12 text-[#c96442] border-[#c96442]/30'
                : 'border-transparent text-[var(--text-secondary)] hover:bg-[#1a1a18]/5 hover:text-[var(--text-primary)]'
            }`}
          >
            <PenTool className="size-3.5" />
            <span className="hidden md:inline">{activeStyleObj.name}</span>
          </button>

          {isStyleDropdownOpen && (
            <div
              className={`absolute ${
                isEmptyStateView ? 'top-full mt-2' : 'bottom-full mb-2'
              } left-0 w-64 max-w-[calc(100vw-2rem)] bg-[var(--bg-card)] border border-[var(--border-main)] rounded-2xl shadow-xl z-40 p-1.5`}
            >
              <div className="px-2.5 py-1.5 text-[10.5px] font-semibold uppercase tracking-wider text-[var(--text-secondary)]">
                Writing Style
              </div>
              {styles.map((st) => (
                <button
                  key={st.id}
                  type="button"
                  onClick={() => {
                    onSelectStyle(st.id);
                    setIsStyleDropdownOpen(false);
                  }}
                  className="w-full flex items-start gap-2 px-2.5 py-2 rounded-xl text-left hover:bg-[var(--bg-hover)]/60 transition-colors cursor-pointer"
                >
                  <span className="mt-0.5 w-4 h-4 flex items-center justify-center text-[#c96442] shrink-0">
                    {st.id === selectedStyle && <Check className="w-3.5 h-3.5" />}
                  </span>
                  <div>
                    <div className="text-xs font-medium text-[var(--text-primary)]">{st.name}</div>
                    <div className="text-[10.5px] text-[var(--text-secondary)]">
                      {st.description}
                    </div>
                  </div>
                </button>
              ))}
            </div>
          )}
        </div>

        {/* Skills Modal Trigger (`Sparkles`) */}
        <button
          type="button"
          onClick={onOpenSkillsModal}
          title="Claude Skills & Slash Commands"
          className={`flex h-8 items-center gap-1.5 rounded-lg px-2.5 text-xs font-medium transition-colors cursor-pointer border ${
            activeSkillIds.length > 0
              ? 'bg-[#c96442]/12 text-[#c96442] border-[#c96442]/30'
              : 'border-transparent text-[var(--text-secondary)] hover:bg-[#1a1a18]/5 hover:text-[var(--text-primary)]'
          }`}
        >
          <Sparkles className="size-3.5" />
          <span className="hidden lg:inline">
            {activeSkillIds.length > 0 ? `Skills (${activeSkillIds.length})` : 'Skills'}
          </span>
        </button>

        {/* UUIDv7 File Scope Picker Dropdown */}
        <div className="relative" ref={dropdownRef}>
          <button
            type="button"
            onClick={() => setIsFileDropdownOpen((v) => !v)}
            className={`flex h-8 items-center gap-1.5 rounded-lg px-2.5 text-xs font-medium transition-colors cursor-pointer border ${
              selectedFileIds.length > 0
                ? 'bg-[#c96442]/12 text-[#c96442] border-[#c96442]/30'
                : 'border-transparent text-[var(--text-secondary)] hover:bg-[#1a1a18]/5 hover:text-[var(--text-primary)]'
            }`}
            id="file-scope-dropdown-btn"
            title="Scope conversation to specific UUIDv7 files in storage"
          >
            <FolderOpen className="size-3.5" />
            <span className="hidden sm:inline">
              {selectedFileIds.length === 0
                ? files.length > 0
                  ? `Files (${files.length})`
                  : 'Files'
                : `${selectedFileIds.length} scoped`}
            </span>
          </button>

          {isFileDropdownOpen && (
            <div
              className={`absolute ${
                isEmptyStateView ? 'top-full mt-2' : 'bottom-full mb-2'
              } left-0 w-80 sm:w-96 max-w-[calc(100vw-2rem)] bg-[var(--bg-card)] border border-[var(--border-main)] rounded-2xl shadow-2xl z-40 overflow-hidden flex flex-col`}
            >
              <div className="px-3.5 py-2.5 bg-[var(--bg-sidebar)]/60 border-b border-[var(--border-main)] flex items-center justify-between">
                <span className="text-xs font-medium text-[var(--text-primary)]">
                  Project Knowledge (UUIDv7)
                </span>
                <div className="flex items-center gap-2 text-[11px]">
                  <button
                    type="button"
                    onClick={() => onSetSelectedFileIds(files.map((f) => f.id))}
                    className="text-[#c96442] hover:underline font-medium cursor-pointer"
                  >
                    Select all
                  </button>
                  <span>•</span>
                  <button
                    type="button"
                    onClick={() => onSetSelectedFileIds([])}
                    className="text-[var(--text-secondary)] hover:underline cursor-pointer"
                  >
                    Clear
                  </button>
                </div>
              </div>

              <div className="p-2 border-b border-[var(--border-main)]">
                <div className="flex items-center gap-2 px-2.5 py-1.5 bg-[var(--bg-primary)] border border-[var(--border-main)] rounded-lg">
                  <Search className="w-3.5 h-3.5 text-[#8a8780]" />
                  <input
                    type="text"
                    value={fileSearchQuery}
                    onChange={(e) => setFileSearchQuery(e.target.value)}
                    placeholder="Filter files by name or UUIDv7..."
                    className="w-full text-xs bg-transparent border-0 focus:outline-none text-[var(--text-primary)] placeholder:text-[#8a8780]"
                  />
                </div>
              </div>

              <div className="max-h-56 overflow-y-auto divide-y divide-[var(--border-main)]">
                {filteredDropdownFiles.length === 0 ? (
                  <div className="p-6 text-center text-xs text-[#8a8780]">
                    No matching files in storage.
                  </div>
                ) : (
                  filteredDropdownFiles.map((f) => {
                    const isSelected = selectedFileIds.includes(f.id);
                    const isImg = f.file_type === 'image';
                    const badge = getFileFormatBadge(f.filename, f.extension, f.file_type);
                    const thumb = f.thumbnail_url
                      ? withAuthUrl(`${apiBase}${f.thumbnail_url}`)
                      : isImg
                        ? withAuthUrl(`${apiBase}/api/files/${f.id}/thumbnail`)
                        : null;

                    return (
                      <div
                        key={f.id}
                        onClick={() => onToggleSelectFile(f.id)}
                        className={`flex items-center justify-between px-3 py-2 text-xs cursor-pointer transition-colors ${
                          isSelected ? 'bg-[var(--bg-primary)]' : 'hover:bg-[var(--bg-hover)]/50'
                        }`}
                      >
                        <div className="flex items-center gap-2.5 min-w-0 flex-1">
                          {isSelected ? (
                            <CheckSquare className="w-4 h-4 text-[#c96442] shrink-0" />
                          ) : (
                            <SquareIcon className="w-4 h-4 text-[#DCD4C2] shrink-0" />
                          )}

                          {isImg && thumb ? (
                            <img
                              src={thumb}
                              alt={f.filename}
                              className="w-7 h-7 rounded object-cover shrink-0 border border-[var(--border-main)]"
                              onError={(e) => {
                                const el = e.target as HTMLImageElement;
                                const fb = withAuthUrl(`${apiBase}/api/files/${f.id}/content`);
                                if (el.src !== fb) el.src = fb;
                              }}
                            />
                          ) : (
                            <span className="shrink-0">
                              {getFileTypeIcon(f.file_type, 'w-4 h-4')}
                            </span>
                          )}

                          <div className="min-w-0 flex-1">
                            <div className="font-medium text-[var(--text-primary)] truncate">
                              {f.filename}
                            </div>
                            <div className="flex items-center gap-1.5 text-[10px] text-[#8a8780] font-mono">
                              <span className="px-1 py-px rounded bg-[#c96442]/15 text-[#c96442] font-bold uppercase">
                                {badge}
                              </span>
                              <span>•</span>
                              <span>{formatBytes(f.file_size)}</span>
                              <span>•</span>
                              <span>{f.id.slice(0, 8)}…</span>
                            </div>
                          </div>
                        </div>

                        <div className="flex items-center gap-1.5 shrink-0">
                          <span
                            className={`px-1.5 py-0.5 rounded text-[9px] font-mono ${
                              f.status === 'indexed'
                                ? 'bg-[#e8f2ec] text-[#2c6e49]'
                                : 'bg-[var(--bg-primary)] text-[#8a8780]'
                            }`}
                          >
                            {f.status}
                          </span>
                          <button
                            type="button"
                            onClick={(e) => {
                              e.stopPropagation();
                              setIsFileDropdownOpen(false);
                              onOpenStorageModal(f.id);
                            }}
                            className="p-1 text-[#8a8780] hover:text-[var(--text-primary)] rounded cursor-pointer"
                            title="Inspect extracted content & metadata"
                          >
                            <Eye className="w-3.5 h-3.5" />
                          </button>
                        </div>
                      </div>
                    );
                  })
                )}
              </div>

              <div className="px-3 py-2 bg-[var(--bg-sidebar)]/60 border-t border-[var(--border-main)] flex items-center justify-between">
                <span className="text-[11px] text-[var(--text-secondary)]">
                  {selectedFileIds.length === 0
                    ? 'Searching all indexed files'
                    : `${selectedFileIds.length} file(s) scoped`}
                </span>
                <button
                  type="button"
                  onClick={() => {
                    setIsFileDropdownOpen(false);
                    onOpenStorageModal();
                  }}
                  className="text-[11px] font-medium text-[#c96442] hover:underline flex items-center gap-1 cursor-pointer"
                >
                  <HardDrive className="w-3 h-3" />
                  Manage files
                </button>
              </div>
            </div>
          )}
        </div>

        {/* Prompt Improver Magic Wand (`Wand2`) */}
        <button
          type="button"
          onClick={handleEnhancePrompt}
          disabled={!input.trim() || isEnhancingPrompt || isStreaming}
          title="Enhance Prompt with AI (Anthropic Prompt Improver)"
          className="flex size-8 items-center justify-center rounded-lg text-[var(--text-secondary)] hover:text-[#c96442] hover:bg-[#c96442]/10 disabled:opacity-35 transition-colors cursor-pointer"
        >
          {isEnhancingPrompt ? (
            <Loader2 className="size-3.5 animate-spin text-[#c96442]" />
          ) : (
            <Wand2 className="size-3.5" />
          )}
        </button>

        {/* Voice Dictation (`Mic`) */}
        <button
          type="button"
          onClick={handleToggleVoiceDictation}
          title={isListening ? 'Stop voice dictation' : 'Voice dictation'}
          className={`flex size-8 items-center justify-center rounded-lg transition-colors cursor-pointer ${
            isListening
              ? 'bg-red-500/15 text-red-500 animate-pulse'
              : 'text-[var(--text-secondary)] hover:text-[var(--text-primary)] hover:bg-[#1a1a18]/5'
          }`}
        >
          {isListening ? <MicOff className="size-3.5" /> : <Mic className="size-3.5" />}
        </button>

        {/* Right Side: Context Meter + Dynamic Model Picker + Terracotta Send/Stop Button */}
        <div className="ml-auto flex items-center gap-1.5 shrink-0">
          {/* Context Token Meter */}
          <span
            className="hidden xl:inline-block text-[10px] font-mono text-[var(--text-secondary)] px-1.5 py-0.5 rounded bg-[var(--bg-primary)]"
            title="Estimated conversation tokens vs 200K context window"
          >
            ~{estimatedTokens.toLocaleString()} / 200k tok
          </span>

          {/* Dynamic Authorized Claude Model Picker */}
          <div className="relative" ref={modelDropdownRef}>
            <button
              type="button"
              onClick={() => setIsModelDropdownOpen((v) => !v)}
              className="flex h-8 items-center gap-1 rounded-lg px-2.5 text-[13px] whitespace-nowrap text-[var(--text-primary)] transition hover:bg-[#1a1a18]/5 cursor-pointer"
              id="model-selector-btn"
            >
              <span className="font-serif font-medium truncate max-w-[160px]">
                {activeModelObj.display_name}
              </span>
              <ChevronDown className="size-3.5 opacity-60 shrink-0" />
            </button>

            {isModelDropdownOpen && (
              <div
                className={`absolute ${
                  isEmptyStateView ? 'top-full mt-1.5' : 'bottom-full mb-1.5'
                } right-0 w-72 sm:w-80 max-w-[calc(100vw-2rem)] max-h-80 overflow-y-auto rounded-2xl border border-[var(--border-main)] bg-[var(--bg-card)] p-1.5 shadow-2xl z-40`}
              >
                <div className="px-2.5 py-1.5 text-[10px] font-semibold uppercase tracking-wider text-[var(--text-secondary)] flex items-center justify-between">
                  <span>Authorized Models</span>
                  <span className="font-mono text-[#c96442]">{models.length} available</span>
                </div>
                {models.length === 0 ? (
                  <div className="px-3 py-4 text-center text-xs text-[var(--text-secondary)]">
                    Chưa có model khả dụng. Vui lòng cấu hình trong Cài đặt -&gt; Nhà cung cấp AI.
                  </div>
                ) : (
                  models.map((m) => (
                    <button
                      key={m.id}
                      type="button"
                      onClick={() => {
                        onSelectModel(m.id);
                        setIsModelDropdownOpen(false);
                      }}
                      className="flex w-full items-start gap-2.5 rounded-xl px-2.5 py-2 text-left hover:bg-[var(--bg-hover)]/60 transition-colors cursor-pointer"
                    >
                      <span className="mt-0.5 flex size-4 items-center justify-center text-[#c96442] shrink-0">
                        {m.id === selectedModelId ? <Check className="size-3.5" /> : null}
                      </span>
                      <span className="flex flex-1 flex-col min-w-0">
                        <span className="font-serif text-sm text-[var(--text-primary)] truncate">
                          {m.display_name}
                        </span>
                        <span className="text-[10.5px] font-mono text-[var(--text-secondary)] truncate">
                          {m.id}
                        </span>
                      </span>
                    </button>
                  ))
                )}
              </div>
            )}
          </div>

          {/* Primary Action Button (Send / Queue / Stop) */}
          {isStreaming ? (
            <div className="flex items-center gap-1">
              {(input.trim().length > 0 || attachments.length > 0) && (
                <button
                  type="button"
                  onClick={onSend}
                  className="flex size-8 items-center justify-center rounded-lg bg-[#c96442] text-white transition-colors hover:bg-[#b1573a] cursor-pointer"
                  id="queue-msg-btn"
                  title="Xếp hàng tin nhắn (tự động gửi khi tool chạy xong)"
                >
                  <ArrowUp className="size-4 stroke-[2.2]" />
                </button>
              )}
              <button
                type="button"
                onClick={handleSafeStopGeneration}
                className="flex size-8 items-center justify-center rounded-lg bg-[#1a1a18]/80 text-white transition-colors hover:bg-[#1a1a18] cursor-pointer"
                id="stop-msg-btn"
                title="Stop generation"
              >
                <div className="size-2.5 rounded-[2px] bg-current" />
              </button>
            </div>
          ) : (
            <button
              type="button"
              onClick={onSend}
              disabled={!input.trim() && attachments.length === 0}
              className="flex size-8 items-center justify-center rounded-lg bg-[#c96442] text-white transition-colors hover:bg-[#b1573a] disabled:pointer-events-none disabled:opacity-35 cursor-pointer"
              id="send-msg-btn"
              title="Send message"
            >
              <ArrowUp className="size-4 stroke-[2.2]" />
            </button>
          )}
        </div>
      </div>
    </div>
  );
}

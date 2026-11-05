/**
 * @license
 * SPDX-License-Identifier: Apache-2.0
 */

import React, { useState, useRef, useEffect } from 'react';
import {
  ArrowUp,
  Loader2,
  Sparkle,
  Menu,
  ArrowDown,
  Check,
  Bookmark,
  FolderOpen,
  ChevronDown,
  Plus,
  X,
  Search,
  CheckSquare,
  Square as SquareIcon,
  HardDrive,
  Eye,
  RotateCcw,
  Trash2,
  AlertCircle,
  Clipboard,
  Pencil,
  ThumbsUp,
  ThumbsDown,
  RefreshCw,
  PenLine,
  GraduationCap,
  Code as CodeIcon,
  Calendar as CalendarIcon,
} from 'lucide-react';
import { ChatSession, Citation, StorageFileItem, ChatAttachment } from '../types';
import MarkdownRenderer from './MarkdownRenderer';
import { ToolCallGroup } from './ToolCallGroup';
import ThinkingPanel from './ThinkingPanel';
import CitationInspectorModal from './CitationInspectorModal';
import { getFileTypeIcon } from './FileStorageModal';

interface ChatAreaProps {
  session: ChatSession | null;
  onSendMessage: (
    text: string,
    attachments?: ChatAttachment[],
    selectedFileIds?: string[]
  ) => void;
  onRetryMessage?: (messageId: string) => void;
  onDeleteMessage?: (messageId: string) => void;
  onEditMessage?: (messageId: string, newContent: string) => void;
  isStreaming: boolean;
  onToggleMobile: () => void;
  isSidebarCollapsed?: boolean;
  onToggleSidebarCollapse?: () => void;
  onNewSession?: () => void;
  onStopGeneration?: () => void;
  files: StorageFileItem[];
  selectedFileIds: string[];
  onToggleSelectFile: (id: string) => void;
  onSetSelectedFileIds: (ids: string[]) => void;
  onUploadChatImage: (file: File) => Promise<ChatAttachment | null>;
  onOpenStorageModal: (inspectFileId?: string) => void;
  apiBase: string;
}

const CLAUDE_MODE_TABS = [
  {
    label: 'Morning Briefing',
    Icon: CalendarIcon,
    prompt:
      'Tạo cho tôi bản tin Daily Briefing hôm nay tại TP.HCM (thời gian, thời tiết 3 ngày tới, danh sách công việc đang chờ và các ghi nhớ cá nhân).',
  },
  {
    label: 'Write & Tasks',
    Icon: PenLine,
    prompt:
      'Nhớ giúp tôi là tôi thích lập trình Python/FastAPI và đang xây dựng dự án Daily AI Agent. Đồng thời liệt kê các công việc hiện tại của tôi.',
  },
  {
    label: 'Research Web',
    Icon: GraduationCap,
    prompt:
      'Tìm kiếm trên web các xu hướng mới nhất về AI Agent và Model Context Protocol (MCP), sau đó tóm tắt ngắn gọn cho tôi.',
  },
  {
    label: 'Code & RAG',
    Icon: CodeIcon,
    prompt:
      'List all indexed files in my storage along with their UUIDv7 file IDs, types, and summaries.',
  },
  {
    label: 'From Storage',
    Icon: FolderOpen,
    prompt:
      'Hãy tóm tắt nội dung chính từ các tài liệu và hình ảnh đã được lập chỉ mục trong kho lưu trữ của tôi.',
  },
];

const CLAUDE_MODELS = [
  {
    id: 'sonnet-4.5',
    name: 'Claude Sonnet 4.5',
    description: 'Smart, fast, everyday multimodal & RAG tasks',
  },
  {
    id: 'opus-4.5',
    name: 'Claude Opus 4.5',
    description: 'Deep reasoning & complex document synthesis',
  },
  {
    id: 'haiku-4.5',
    name: 'Claude Haiku 4.5',
    description: 'Fastest responses for daily quick tasks',
  },
];

const messageActionButtonClassName =
  'flex size-7 items-center justify-center rounded-md text-[#5b5950] transition-colors hover:bg-[#1a1a18]/6 hover:text-[#1a1a18] cursor-pointer';

export default function ChatArea({
  session,
  onSendMessage,
  onRetryMessage,
  onDeleteMessage,
  onEditMessage,
  isStreaming,
  onToggleMobile,
  onStopGeneration,
  files,
  selectedFileIds,
  onToggleSelectFile,
  onSetSelectedFileIds,
  onUploadChatImage,
  onOpenStorageModal,
  apiBase,
}: ChatAreaProps) {
  const [input, setInput] = useState('');
  const [showScrollBtn, setShowScrollBtn] = useState(false);
  const [selectedCitation, setSelectedCitation] = useState<Citation | null>(null);
  const [isCitationModalOpen, setIsCitationModalOpen] = useState(false);

  // Copy & Edit state for messages
  const [copiedMessageId, setCopiedMessageId] = useState<string | null>(null);
  const [editingMessageId, setEditingMessageId] = useState<string | null>(null);
  const [editingText, setEditingText] = useState('');
  const [feedbackMap, setFeedbackMap] = useState<Record<string, 'up' | 'down' | undefined>>({});

  // Model selector state
  const [selectedModelId, setSelectedModelId] = useState(CLAUDE_MODELS[0].id);
  const [isModelDropdownOpen, setIsModelDropdownOpen] = useState(false);
  const modelDropdownRef = useRef<HTMLDivElement>(null);

  // File selector dropdown state
  const [isFileDropdownOpen, setIsFileDropdownOpen] = useState(false);
  const [fileSearchQuery, setFileSearchQuery] = useState('');
  const dropdownRef = useRef<HTMLDivElement>(null);

  // Chat image attachments state
  const [attachments, setAttachments] = useState<ChatAttachment[]>([]);
  const [isUploadingAttachment, setIsUploadingAttachment] = useState(false);
  const chatImageInputRef = useRef<HTMLInputElement>(null);

  const messagesEndRef = useRef<HTMLDivElement>(null);
  const scrollContainerRef = useRef<HTMLDivElement>(null);

  const filteredDropdownFiles = files.filter((f) => {
    if (!fileSearchQuery.trim()) return true;
    const q = fileSearchQuery.toLowerCase();
    return (
      f.filename.toLowerCase().includes(q) ||
      f.id.toLowerCase().includes(q) ||
      f.file_type.toLowerCase().includes(q)
    );
  });

  useEffect(() => {
    const handleClickOutside = (e: MouseEvent) => {
      if (dropdownRef.current && !dropdownRef.current.contains(e.target as Node)) {
        setIsFileDropdownOpen(false);
      }
      if (modelDropdownRef.current && !modelDropdownRef.current.contains(e.target as Node)) {
        setIsModelDropdownOpen(false);
      }
    };
    document.addEventListener('mousedown', handleClickOutside);
    return () => document.removeEventListener('mousedown', handleClickOutside);
  }, []);

  const handleCitationClick = (citation: Citation) => {
    setSelectedCitation(citation);
    setIsCitationModalOpen(true);
  };

  const scrollToBottom = (behavior: ScrollBehavior = 'smooth') => {
    messagesEndRef.current?.scrollIntoView({ behavior });
  };

  useEffect(() => {
    if (session && session.messages.length > 0) {
      scrollToBottom('smooth');
    }
  }, [session?.messages, isStreaming]);

  const handleScroll = () => {
    const container = scrollContainerRef.current;
    if (!container) return;
    const isNearBottom =
      container.scrollHeight - container.scrollTop - container.clientHeight < 250;
    setShowScrollBtn(!isNearBottom);
  };

  const handleAttachImageChange = async (e: React.ChangeEvent<HTMLInputElement>) => {
    if (!e.target.files || e.target.files.length === 0) return;
    const file = e.target.files[0];
    e.target.value = '';
    setIsUploadingAttachment(true);
    try {
      const uploaded = await onUploadChatImage(file);
      if (uploaded) {
        setAttachments((prev) => [...prev, uploaded]);
      }
    } finally {
      setIsUploadingAttachment(false);
    }
  };

  const handlePaste = async (e: React.ClipboardEvent<HTMLTextAreaElement>) => {
    const items = e.clipboardData?.items;
    if (!items) return;
    for (let i = 0; i < items.length; i++) {
      const item = items[i];
      if (item.type.startsWith('image/')) {
        e.preventDefault();
        const file = item.getAsFile();
        if (file) {
          setIsUploadingAttachment(true);
          try {
            const uploaded = await onUploadChatImage(file);
            if (uploaded) {
              setAttachments((prev) => [...prev, uploaded]);
            }
          } finally {
            setIsUploadingAttachment(false);
          }
        }
        break;
      }
    }
  };

  const removeAttachment = (idx: number) => {
    setAttachments((prev) => prev.filter((_, i) => i !== idx));
  };

  const handleSend = () => {
    if ((!input.trim() && attachments.length === 0) || isStreaming) return;
    const textToSend =
      input.trim() ||
      (attachments.length > 0
        ? 'Please inspect this uploaded image and search for visually similar images in storage.'
        : '');
    onSendMessage(
      textToSend,
      attachments.length > 0 ? attachments : undefined,
      selectedFileIds.length > 0 ? selectedFileIds : undefined
    );
    setInput('');
    setAttachments([]);
  };

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      handleSend();
    }
  };

  const handleCopyMessage = (id: string, text: string) => {
    navigator.clipboard.writeText(text);
    setCopiedMessageId(id);
    setTimeout(() => setCopiedMessageId(null), 1800);
  };

  const getFileById = (id: string) => files.find((f) => f.id === id);
  const isEmptyThread = !session || session.messages.length === 0;
  const activeModelObj = CLAUDE_MODELS.find((m) => m.id === selectedModelId) || CLAUDE_MODELS[0];

  /**
   * Claude Web Composer Component (shared between Centered Empty State and Sticky Footer)
   */
  const renderComposer = (isEmptyStateView: boolean) => (
    <div className="flex w-full flex-col gap-2 rounded-2xl border border-[#E5E0D6] bg-white px-3.5 pt-3 pb-2.5 shadow-[0_2px_12px_rgba(20,20,19,0.04)] focus-within:border-[#c2c0b6] transition-all">
      {/* Textarea Input */}
      <textarea
        value={input}
        onChange={(e) => setInput(e.target.value)}
        onKeyDown={handleKeyDown}
        onPaste={handlePaste}
        placeholder={
          attachments.length > 0
            ? 'Ask about the attached image or find similar images in storage...'
            : selectedFileIds.length > 0
              ? `Reply to Claude (${selectedFileIds.length} UUIDv7 file${selectedFileIds.length > 1 ? 's' : ''} scoped)...`
              : isEmptyStateView
                ? 'How can I help you today?'
                : 'Reply to Claude...'
        }
        rows={1}
        className="block max-h-64 min-h-7 w-full resize-none bg-transparent font-sans text-[15px] leading-relaxed text-[#1a1a18] outline-none placeholder:text-[#9a9893]"
        id="chat-input-textarea"
      />

      {/* Quick Vision/CLIP prompt chips when an image is attached */}
      {attachments.length > 0 && !input.trim() && (
        <div className="flex flex-wrap items-center gap-1.5 pt-0.5">
          <button
            type="button"
            onClick={() =>
              setInput(
                'Find visually similar images in my storage and compare them with this uploaded image.'
              )
            }
            className="px-2.5 py-1 bg-[#F5F4ED] hover:bg-[#EAE4D3] text-[#3d3a35] border border-[#E5E0D6] rounded-lg text-[11px] font-medium cursor-pointer transition"
          >
            Find similar images (CLIP)
          </button>
          <button
            type="button"
            onClick={() =>
              setInput(
                'Inspect this image in detail, extract any visible text/OCR, and explain what it shows.'
              )
            }
            className="px-2.5 py-1 bg-[#F5F4ED] hover:bg-[#EAE4D3] text-[#3d3a35] border border-[#E5E0D6] rounded-lg text-[11px] font-medium cursor-pointer transition"
          >
            Inspect image with Vision
          </button>
        </div>
      )}

      {/* Attachments & Scoped UUIDv7 File Pills Strip */}
      {(attachments.length > 0 || selectedFileIds.length > 0) && (
        <div className="flex flex-wrap items-center gap-2 pt-1">
          {/* Claude 80x80 Image Thumbnails */}
          {attachments.map((att, idx) => {
            const imgUrl = (att.preview_url || (att as any).url || '').startsWith('http')
              ? att.preview_url || (att as any).url
              : `${apiBase}${att.preview_url || (att as any).url}`;
            return (
              <div key={`att-${idx}`} className="group/thumbnail relative">
                <div
                  className="overflow-hidden rounded-lg border border-[#E5E0D6] bg-[#F5F4ED]"
                  style={{ width: '68px', height: '68px' }}
                >
                  <img
                    src={imgUrl}
                    alt={att.filename}
                    className="h-full w-full object-cover"
                  />
                </div>
                <button
                  type="button"
                  onClick={() => removeAttachment(idx)}
                  className="absolute -top-1.5 -right-1.5 flex size-5 items-center justify-center rounded-full bg-[#1a1a18] text-white opacity-0 transition-opacity group-hover/thumbnail:opacity-100 hover:bg-[#3d3a35] cursor-pointer"
                  aria-label="Remove attachment"
                >
                  <X className="size-3" />
                </button>
              </div>
            );
          })}

          {/* Scoped UUIDv7 File Chips */}
          {selectedFileIds.map((fid) => {
            const fileObj = getFileById(fid);
            return (
              <span
                key={fid}
                className="inline-flex items-center gap-1.5 px-2.5 py-1 bg-[#F5F4ED] border border-[#E5E0D6] text-[#1a1a18] rounded-lg text-xs font-sans"
                title={`Scoped UUIDv7: ${fid}`}
              >
                {getFileTypeIcon(fileObj?.file_type || 'document', 'w-3.5 h-3.5')}
                <span className="truncate max-w-[140px] font-medium">
                  {fileObj ? fileObj.filename : 'File'}
                </span>
                <span className="font-mono text-[10px] text-[#8a8780]">
                  {fid.slice(0, 6)}
                </span>
                <button
                  type="button"
                  onClick={() => onToggleSelectFile(fid)}
                  className="text-[#8a8780] hover:text-[#1a1a18] p-0.5 rounded cursor-pointer"
                  title="Remove from scope"
                >
                  <X className="w-3 h-3" />
                </button>
              </span>
            );
          })}
        </div>
      )}

      {/* Composer Bottom Toolbar */}
      <div className="flex w-full items-center gap-1.5 pt-0.5">
        {/* Hidden Image Upload Input */}
        <input
          ref={chatImageInputRef}
          type="file"
          accept="image/*"
          onChange={handleAttachImageChange}
          className="hidden"
          id="chat-image-upload-input"
        />

        {/* + Add Attachment Button (Claude Web style) */}
        <button
          type="button"
          onClick={() => chatImageInputRef.current?.click()}
          disabled={isUploadingAttachment || isStreaming}
          aria-label="Add attachment"
          title="Attach image for Vision or CLIP visual similarity search"
          className="flex size-8 shrink-0 items-center justify-center rounded-lg border border-transparent hover:border-[#E5E0D6] text-[#5b5950] transition-colors hover:bg-[#1a1a18]/5 hover:text-[#1a1a18] disabled:opacity-40 cursor-pointer"
          id="attach-chat-image-btn"
        >
          {isUploadingAttachment ? (
            <Loader2 className="size-4 animate-spin text-[#c96442]" />
          ) : (
            <Plus className="size-4" />
          )}
        </button>

        {/* UUIDv7 File Scope Picker Dropdown */}
        <div className="relative" ref={dropdownRef}>
          <button
            type="button"
            onClick={() => setIsFileDropdownOpen((v) => !v)}
            className={`flex h-8 items-center gap-1.5 rounded-lg px-2.5 text-xs font-medium transition-colors cursor-pointer border ${
              selectedFileIds.length > 0
                ? 'bg-[#c96442]/12 text-[#c96442] border-[#c96442]/30'
                : 'border-transparent text-[#5b5950] hover:bg-[#1a1a18]/5 hover:text-[#1a1a18]'
            }`}
            id="file-scope-dropdown-btn"
            title="Scope conversation to specific UUIDv7 files in storage"
          >
            <FolderOpen className="size-3.5" />
            <span>
              {selectedFileIds.length === 0
                ? files.length > 0
                  ? `Files (${files.length})`
                  : 'Files'
                : `${selectedFileIds.length} scoped`}
            </span>
          </button>

          {/* Popover Dropdown */}
          {isFileDropdownOpen && (
            <div
              className={`absolute ${
                isEmptyStateView ? 'top-full mt-2' : 'bottom-full mb-2'
              } left-0 w-80 sm:w-96 bg-white border border-[#E5E0D6] rounded-2xl shadow-[0_8px_30px_rgba(20,20,19,0.12)] z-30 overflow-hidden flex flex-col`}
            >
              <div className="px-3.5 py-2.5 bg-[#F5F4ED] border-b border-[#E5E0D6] flex items-center justify-between">
                <span className="text-xs font-medium text-[#141413]">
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
                  <span className="text-[#DCD4C2]">•</span>
                  <button
                    type="button"
                    onClick={() => onSetSelectedFileIds([])}
                    className="text-[#5b5950] hover:text-[#141413] hover:underline cursor-pointer"
                  >
                    Clear
                  </button>
                </div>
              </div>

              {/* Search inside dropdown */}
              <div className="p-2 border-b border-[#F0EEE6]">
                <div className="flex items-center gap-2 px-2.5 py-1.5 bg-[#F5F4ED] border border-[#E5E0D6] rounded-lg">
                  <Search className="w-3.5 h-3.5 text-[#8a8780]" />
                  <input
                    type="text"
                    value={fileSearchQuery}
                    onChange={(e) => setFileSearchQuery(e.target.value)}
                    placeholder="Filter files by name or UUIDv7..."
                    className="w-full text-xs bg-transparent border-0 focus:outline-none text-[#141413] placeholder:text-[#8a8780]"
                  />
                </div>
              </div>

              {/* File items */}
              <div className="max-h-56 overflow-y-auto divide-y divide-[#F0EEE6]">
                {filteredDropdownFiles.length === 0 ? (
                  <div className="p-6 text-center text-xs text-[#8a8780]">
                    No matching files in storage.
                  </div>
                ) : (
                  filteredDropdownFiles.map((f) => {
                    const isSelected = selectedFileIds.includes(f.id);
                    const isImg = f.file_type === 'image';
                    const thumb = f.thumbnail_url
                      ? `${apiBase}${f.thumbnail_url}`
                      : isImg && f.content_url
                        ? `${apiBase}${f.content_url}`
                        : null;

                    return (
                      <div
                        key={f.id}
                        onClick={() => onToggleSelectFile(f.id)}
                        className={`flex items-center justify-between px-3 py-2 text-xs cursor-pointer transition-colors ${
                          isSelected ? 'bg-[#F5F4ED]' : 'hover:bg-[#FAF9F5]'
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
                              className="w-6 h-6 rounded object-cover shrink-0 border border-[#E5E0D6]"
                            />
                          ) : (
                            <span className="shrink-0">
                              {getFileTypeIcon(f.file_type, 'w-4 h-4')}
                            </span>
                          )}

                          <div className="min-w-0 flex-1">
                            <div className="font-medium text-[#141413] truncate">
                              {f.filename}
                            </div>
                            <div className="flex items-center gap-1.5 text-[10px] text-[#8a8780] font-mono">
                              <span>{f.id.slice(0, 8)}…</span>
                              <span>•</span>
                              <span className="uppercase">{f.file_type}</span>
                            </div>
                          </div>
                        </div>

                        <div className="flex items-center gap-1.5 shrink-0">
                          <span
                            className={`px-1.5 py-0.5 rounded text-[9px] font-mono ${
                              f.status === 'indexed'
                                ? 'bg-[#e8f2ec] text-[#2c6e49]'
                                : 'bg-[#F5F4ED] text-[#8a8780]'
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
                            className="p-1 text-[#8a8780] hover:text-[#141413] rounded hover:bg-[#E5E0D6]/50 cursor-pointer"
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

              <div className="px-3 py-2 bg-[#F5F4ED] border-t border-[#E5E0D6] flex items-center justify-between">
                <span className="text-[11px] text-[#5b5950]">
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

        {/* Right Side: Claude Model Picker + Terracotta Send/Stop Button */}
        <div className="ml-auto flex items-center gap-1.5">
          {/* Claude Model Picker */}
          <div className="relative" ref={modelDropdownRef}>
            <button
              type="button"
              onClick={() => setIsModelDropdownOpen((v) => !v)}
              className="flex h-8 items-center gap-1 rounded-lg px-2.5 text-[13.5px] whitespace-nowrap text-[#1a1a18] transition hover:bg-[#1a1a18]/5 cursor-pointer"
            >
              <span className="font-serif">{activeModelObj.name}</span>
              <ChevronDown className="size-3.5 opacity-60" />
            </button>

            {isModelDropdownOpen && (
              <div
                className={`absolute ${
                  isEmptyStateView ? 'top-full mt-1.5' : 'bottom-full mb-1.5'
                } right-0 min-w-64 rounded-xl border border-[#E5E0D6] bg-white p-1.5 shadow-[0_8px_30px_rgba(20,20,19,0.12)] z-30`}
              >
                {CLAUDE_MODELS.map((m) => (
                  <button
                    key={m.id}
                    type="button"
                    onClick={() => {
                      setSelectedModelId(m.id);
                      setIsModelDropdownOpen(false);
                    }}
                    className="flex w-full items-start gap-2.5 rounded-lg px-2.5 py-2 text-left hover:bg-[#F5F4ED] transition-colors cursor-pointer"
                  >
                    <span className="mt-0.5 flex size-4 items-center justify-center text-[#c96442] shrink-0">
                      {m.id === selectedModelId ? <Check className="size-3.5" /> : null}
                    </span>
                    <span className="flex flex-1 flex-col">
                      <span className="font-serif text-sm text-[#141413]">
                        {m.name}
                      </span>
                      <span className="text-[11px] text-[#8a8780]">
                        {m.description}
                      </span>
                    </span>
                  </button>
                ))}
              </div>
            )}
          </div>

          {/* Primary Action Button (Send / Stop) */}
          {isStreaming ? (
            <button
              type="button"
              onClick={onStopGeneration}
              className="flex size-8 items-center justify-center rounded-lg bg-[#c96442] text-white transition-colors hover:bg-[#b1573a] cursor-pointer"
              id="stop-msg-btn"
              title="Stop generation"
            >
              <div className="size-2.5 rounded-[2px] bg-current" />
            </button>
          ) : (
            <button
              type="button"
              onClick={handleSend}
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

  return (
    <section
      className="flex-1 flex flex-col bg-[#F5F4ED] text-[#1a1a18] h-full relative overflow-hidden"
      id="chat-area"
    >
      {/* Minimalist Top Bar (Claude Web style) */}
      <header className="flex h-12 shrink-0 items-center justify-between px-4 bg-[#F5F4ED]/85 backdrop-blur-xs z-10">
        <div className="flex items-center gap-2 min-w-0">
          <button
            type="button"
            onClick={onToggleMobile}
            className="flex size-8 items-center justify-center text-[#5b5950] hover:text-[#141413] hover:bg-[#1a1a18]/5 rounded-lg lg:hidden transition cursor-pointer"
            id="mobile-sidebar-toggle"
          >
            <Menu className="size-4" />
          </button>

          {!isEmptyThread && session && (
            <div className="flex items-center gap-1.5 min-w-0">
              <h2 className="text-[13.5px] font-medium text-[#141413] truncate max-w-[220px] sm:max-w-md">
                {session.title}
              </h2>
              <ChevronDown className="size-3.5 text-[#8a8780] shrink-0" />
            </div>
          )}
        </div>

        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => onOpenStorageModal()}
            className="flex items-center gap-1.5 px-2.5 py-1 bg-transparent hover:bg-[#EAE4D3]/80 text-[#3d3a35] border border-[#E5E0D6] rounded-lg text-xs font-medium transition-colors cursor-pointer"
            title="Open Project Knowledge & UUIDv7 File Storage"
          >
            <FolderOpen className="w-3.5 h-3.5 text-[#5b5950]" />
            <span className="hidden sm:inline">Project files</span>
            <span className="text-[11px] text-[#8a8780]">{files.length}</span>
          </button>
        </div>
      </header>

      {/* Main Content: Either Empty State (Centered Composer) OR Active Conversation Thread */}
      {isEmptyThread ? (
        <div className="flex grow flex-col items-center justify-center px-4 pb-14 overflow-y-auto">
          <div className="mx-auto flex w-full max-w-2xl flex-col items-stretch gap-5">
            {/* Signature Claude Greeting */}
            <p className="flex items-center justify-center gap-3 font-serif text-3xl text-[#1a1a18] sm:text-4xl tracking-[-0.015em] text-center">
              <Sparkle className="size-7 fill-[#c96442] text-[#c96442] shrink-0" />
              <span>How can I help you today?</span>
            </p>

            {/* Centered Claude Composer */}
            {renderComposer(true)}

            {/* Claude Mode / Starter Pills */}
            <div className="flex flex-wrap items-center justify-center gap-2 pt-0.5">
              {CLAUDE_MODE_TABS.map(({ label, Icon, prompt }) => (
                <button
                  key={label}
                  type="button"
                  onClick={() =>
                    onSendMessage(
                      prompt,
                      undefined,
                      selectedFileIds.length > 0 ? selectedFileIds : undefined
                    )
                  }
                  className="flex h-8 items-center gap-1.5 rounded-lg border border-[#E5E0D6] bg-transparent px-3 text-sm whitespace-nowrap text-[#3d3a35] transition-colors hover:bg-white/70 cursor-pointer"
                >
                  <Icon className="size-3.5 text-[#8a8780]" />
                  <span className="font-serif">{label}</span>
                </button>
              ))}
            </div>
          </div>
        </div>
      ) : (
        <div
          ref={scrollContainerRef}
          onScroll={handleScroll}
          className="flex grow flex-col overflow-y-auto px-4 pt-4"
          id="messages-container"
        >
          <div className="mx-auto w-full max-w-3xl space-y-4 pb-6">
            {session.messages.map((message, mIdx) => {
              const isUser = message.role === 'user';
              const isLastMessage = mIdx === session.messages.length - 1;
              const isEditingThis = editingMessageId === message.id;

              return (
                <div
                  key={message.id}
                  className="group/message relative mx-auto flex w-full max-w-3xl flex-col py-2"
                  id={`msg-block-${message.id}`}
                >
                  {isUser ? (
                    <div className="flex flex-col items-end gap-1">
                      {/* User Attachments & Scoped File Pills */}
                      {((message.attachments && message.attachments.length > 0) ||
                        (message.selectedFileIds && message.selectedFileIds.length > 0)) && (
                        <div className="flex flex-wrap gap-1.5 justify-end mb-1">
                          {message.attachments?.map((att, idx) => {
                            const imgSrc = (att.preview_url || (att as any).url || '').startsWith('http')
                              ? att.preview_url || (att as any).url
                              : `${apiBase}${att.preview_url || (att as any).url}`;
                            return (
                              <div
                                key={idx}
                                className="overflow-hidden rounded-lg border border-[#E5E0D6] bg-white shadow-2xs"
                                style={{ width: '76px', height: '76px' }}
                              >
                                <img
                                  src={imgSrc}
                                  alt={att.filename}
                                  className="w-full h-full object-cover"
                                />
                              </div>
                            );
                          })}
                          {message.selectedFileIds?.map((fid) => {
                            const fObj = getFileById(fid);
                            return (
                              <span
                                key={fid}
                                onClick={() => onOpenStorageModal(fid)}
                                className="inline-flex items-center gap-1 px-2 py-0.5 rounded-md text-[11px] bg-[#EAE4D3] text-[#3d3a35] border border-[#DCD4C2] cursor-pointer hover:bg-[#DCD4C2]"
                                title={`UUIDv7: ${fid}`}
                              >
                                {getFileTypeIcon(fObj?.file_type || 'document', 'w-3 h-3')}
                                <span className="max-w-[120px] truncate font-sans font-medium">
                                  {fObj ? fObj.filename : `${fid.slice(0, 8)}…`}
                                </span>
                              </span>
                            );
                          })}
                        </div>
                      )}

                      {isEditingThis ? (
                        <div className="w-full max-w-[85%] rounded-2xl border border-[#c96442] bg-white p-3 shadow-xs space-y-2">
                          <textarea
                            value={editingText}
                            onChange={(e) => setEditingText(e.target.value)}
                            className="w-full resize-none bg-transparent font-sans text-[15px] text-[#1a1a18] focus:outline-none leading-relaxed"
                            rows={2}
                            autoFocus
                          />
                          <div className="flex justify-end gap-2">
                            <button
                              type="button"
                              onClick={() => setEditingMessageId(null)}
                              className="px-3 py-1 rounded-lg text-xs font-medium text-[#5b5950] hover:bg-[#F5F4ED] cursor-pointer"
                            >
                              Cancel
                            </button>
                            <button
                              type="button"
                              onClick={() => {
                                if (onEditMessage && editingText.trim()) {
                                  onEditMessage(message.id, editingText);
                                }
                                setEditingMessageId(null);
                              }}
                              className="px-3 py-1 rounded-lg text-xs font-medium bg-[#c96442] text-white hover:bg-[#b1573a] cursor-pointer"
                            >
                              Save &amp; submit
                            </button>
                          </div>
                        </div>
                      ) : (
                        <>
                          {/* User Warm-Sand Bubble (#E5E0D6) */}
                          <div className="max-w-[80%] rounded-2xl bg-[#E5E0D6] px-4 py-2.5 font-sans text-[15px] leading-relaxed wrap-break-word whitespace-pre-wrap text-[#1a1a18]">
                            {message.content}
                          </div>

                          {/* Hover Action Bar (Edit & Copy) */}
                          <div className="-mt-px flex items-center gap-0.5 opacity-0 transition-opacity group-focus-within/message:opacity-100 group-hover/message:opacity-100">
                            {onEditMessage && (
                              <button
                                type="button"
                                onClick={() => {
                                  setEditingMessageId(message.id);
                                  setEditingText(message.content);
                                }}
                                className={messageActionButtonClassName}
                                title="Edit message"
                              >
                                <Pencil className="size-3.5" />
                              </button>
                            )}
                            <button
                              type="button"
                              onClick={() => handleCopyMessage(message.id, message.content)}
                              className={messageActionButtonClassName}
                              title="Copy message"
                            >
                              {copiedMessageId === message.id ? (
                                <Check className="size-3.5 text-[#2c6e49]" />
                              ) : (
                                <Clipboard className="size-3.5" />
                              )}
                            </button>
                          </div>
                        </>
                      )}
                    </div>
                  ) : (
                    /* Assistant Message (Unboxed on Parchment Canvas) */
                    <div className="flex flex-col">
                      {/* Tool Calls Accordion */}
                      {message.toolCalls &&
                        typeof message.toolCalls === 'object' &&
                        Object.keys(message.toolCalls).length > 0 && (
                          <div className="mb-2">
                            <ToolCallGroup
                              toolCalls={
                                message.toolCalls as Record<
                                  number,
                                  import('../types').ToolCallState
                                >
                              }
                              isStreaming={isStreaming && isLastMessage}
                            />
                          </div>
                        )}

                      {/* Thinking Accordion */}
                      {message.thinking && <ThinkingPanel thinking={message.thinking} />}

                      {/* Streaming Initial Sparkle Indicator when empty */}
                      {isStreaming &&
                        isLastMessage &&
                        !message.content &&
                        !message.thinking &&
                        (!message.toolCalls || Object.keys(message.toolCalls).length === 0) && (
                          <div className="flex items-center gap-2 py-2 text-sm text-[#5b5950] font-serif italic">
                            <Sparkle className="size-4 fill-[#c96442] text-[#c96442] animate-spin" />
                            <span>Thinking…</span>
                          </div>
                        )}

                      {/* Assistant Prose */}
                      {message.content &&
                        (!message.error ||
                          !message.content.includes(message.errorMessage || 'lỗi')) && (
                          <div className="prose-claude font-serif leading-[1.68] wrap-break-word text-[#1a1a18]">
                            <MarkdownRenderer
                              content={message.content}
                              citations={message.citations}
                              onCitationClick={handleCitationClick}
                              apiBase={apiBase}
                            />
                          </div>
                        )}

                      {/* Inline Error Card */}
                      {message.error && (
                        <div className="mt-2 rounded-xl border border-[#b53333]/25 bg-[#b53333]/6 px-4 py-3 font-sans text-xs text-[#b53333] flex flex-col sm:flex-row sm:items-center justify-between gap-3">
                          <div className="flex items-start sm:items-center gap-2 font-medium">
                            <AlertCircle className="size-4 shrink-0 mt-0.5 sm:mt-0" />
                            <span>
                              {message.errorMessage ||
                                message.content ||
                                'Đã có lỗi xảy ra trong quá trình xử lý.'}
                            </span>
                          </div>
                          <div className="flex items-center gap-2 shrink-0">
                            {onRetryMessage && (
                              <button
                                type="button"
                                onClick={() => onRetryMessage(message.id)}
                                disabled={isStreaming}
                                className="inline-flex items-center gap-1.5 px-3 py-1.5 bg-[#c96442] hover:bg-[#b1573a] text-white rounded-lg text-xs font-medium cursor-pointer transition"
                              >
                                <RotateCcw className="size-3.5" />
                                <span>Retry</span>
                              </button>
                            )}
                            {onDeleteMessage && (
                              <button
                                type="button"
                                onClick={() => onDeleteMessage(message.id)}
                                disabled={isStreaming}
                                className="inline-flex items-center gap-1 px-2.5 py-1.5 bg-white hover:bg-[#F5F4ED] text-[#5b5950] border border-[#E5E0D6] rounded-lg text-xs font-medium cursor-pointer transition"
                              >
                                <Trash2 className="size-3.5" />
                                <span>Dismiss</span>
                              </button>
                            )}
                          </div>
                        </div>
                      )}

                      {/* Grounded Citations Footer */}
                      {message.citations && message.citations.length > 0 && (
                        <div className="mt-3 pt-2.5 border-t border-[#E5E0D6]/80 flex flex-wrap items-center gap-1.5 font-sans">
                          <span className="text-[11px] font-medium text-[#8a8780] flex items-center gap-1 mr-1">
                            <Bookmark className="w-3 h-3 text-[#c96442]" />
                            Sources ({message.citations.length}):
                          </span>
                          {message.citations.map((c) => (
                            <button
                              key={`src-pill-${c.id}-${c.chunk_id}`}
                              type="button"
                              onClick={() => handleCitationClick(c)}
                              className="inline-flex items-center gap-1 px-2 py-0.5 rounded-md text-xs bg-white/80 hover:bg-white text-[#3d3a35] hover:text-[#c96442] border border-[#E5E0D6] hover:border-[#c96442]/40 transition cursor-pointer"
                              title={`Inspect passage from ${c.filename}`}
                            >
                              <span className="font-mono font-semibold text-[10px] text-[#c96442]">
                                [{c.id}]
                              </span>
                              <span className="max-w-[140px] truncate">{c.filename}</span>
                            </button>
                          ))}
                        </div>
                      )}

                      {/* Claude Assistant Hover Action Bar */}
                      {(!isStreaming || !isLastMessage) && (
                        <div className="mt-1.5 flex items-center gap-0.5 opacity-0 transition-opacity group-focus-within/message:opacity-100 group-hover/message:opacity-100 font-sans">
                          <button
                            type="button"
                            onClick={() => handleCopyMessage(message.id, message.content)}
                            className={messageActionButtonClassName}
                            title="Copy response"
                          >
                            {copiedMessageId === message.id ? (
                              <Check className="size-3.5 text-[#2c6e49]" />
                            ) : (
                              <Clipboard className="size-3.5" />
                            )}
                          </button>
                          <button
                            type="button"
                            onClick={() =>
                              setFeedbackMap((p) => ({
                                ...p,
                                [message.id]: p[message.id] === 'up' ? undefined : 'up',
                              }))
                            }
                            className={`${messageActionButtonClassName} ${
                              feedbackMap[message.id] === 'up' ? 'text-[#c96442]' : ''
                            }`}
                            title="Good response"
                          >
                            <ThumbsUp className="size-3.5" />
                          </button>
                          <button
                            type="button"
                            onClick={() =>
                              setFeedbackMap((p) => ({
                                ...p,
                                [message.id]: p[message.id] === 'down' ? undefined : 'down',
                              }))
                            }
                            className={`${messageActionButtonClassName} ${
                              feedbackMap[message.id] === 'down' ? 'text-[#c96442]' : ''
                            }`}
                            title="Bad response"
                          >
                            <ThumbsDown className="size-3.5" />
                          </button>
                          {onRetryMessage && (
                            <button
                              type="button"
                              onClick={() => onRetryMessage(message.id)}
                              className={messageActionButtonClassName}
                              title="Retry response"
                            >
                              <RefreshCw className="size-3.5" />
                            </button>
                          )}
                          {onDeleteMessage && (
                            <button
                              type="button"
                              onClick={() => onDeleteMessage(message.id)}
                              className={messageActionButtonClassName}
                              title="Delete message"
                            >
                              <Trash2 className="size-3.5" />
                            </button>
                          )}
                        </div>
                      )}
                    </div>
                  )}
                </div>
              );
            })}
            <div ref={messagesEndRef} />
          </div>

          {/* Sticky Bottom Composer Footer (Claude Web style) */}
          <footer className="sticky bottom-0 mx-auto mt-auto w-full max-w-3xl bg-linear-to-b from-transparent via-[#F5F4ED]/90 to-[#F5F4ED] pt-3 pb-2.5">
            {renderComposer(false)}
            <p className="pt-2 text-center text-[11.5px] text-[#8a8780] font-sans">
              Claude can make mistakes. Please double-check responses.
            </p>
          </footer>
        </div>
      )}

      {/* Floating Scroll To Bottom Button */}
      {!isEmptyThread && showScrollBtn && (
        <button
          type="button"
          onClick={() => scrollToBottom('smooth')}
          className="absolute bottom-28 left-1/2 -translate-x-1/2 p-2 bg-white hover:bg-[#FAF9F5] border border-[#E5E0D6] text-[#5b5950] hover:text-[#141413] rounded-full shadow-md transition cursor-pointer z-20"
          title="Scroll to bottom"
          id="scroll-to-bottom-btn"
        >
          <ArrowDown className="w-4 h-4" />
        </button>
      )}

      <CitationInspectorModal
        citation={selectedCitation}
        isOpen={isCitationModalOpen}
        onClose={() => setIsCitationModalOpen(false)}
      />
    </section>
  );
}

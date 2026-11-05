/**
 * @license
 * SPDX-License-Identifier: Apache-2.0
 */

import React, { useState, useRef, useEffect } from 'react';
import {
  Send, Bot, User, Loader2, Sparkles,
  Menu, Terminal, HelpCircle, FileText, ArrowDown,
  Check, CheckCheck, Clock, Square, Bookmark,
  FolderOpen, ChevronDown, ImagePlus, X, Search,
  CheckSquare, Square as SquareIcon, HardDrive, Eye,
  RotateCcw, Trash2, AlertCircle
} from 'lucide-react';
import { ChatSession, Message, Citation, StorageFileItem, ChatAttachment } from '../types';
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
  isStreaming: boolean;
  onToggleMobile: () => void;
  onStopGeneration?: () => void;
  files: StorageFileItem[];
  selectedFileIds: string[];
  onToggleSelectFile: (id: string) => void;
  onSetSelectedFileIds: (ids: string[]) => void;
  onUploadChatImage: (file: File) => Promise<ChatAttachment | null>;
  onOpenStorageModal: (inspectFileId?: string) => void;
  apiBase: string;
}

const STARTER_PROMPTS = [
  {
    icon: <Sparkles className="w-4 h-4 text-violet-500" />,
    label: "Morning Daily Briefing",
    detail: "Get current time, live weather forecast, pending tasks, and saved personal memories.",
    prompt: "Tạo cho tôi bản tin Daily Briefing hôm nay tại TP.HCM (thời gian, thời tiết 3 ngày tới, danh sách công việc đang chờ và các ghi nhớ cá nhân)."
  },
  {
    icon: <Bookmark className="w-4 h-4 text-emerald-500" />,
    label: "Memory & Task Assistant",
    detail: "Save long-term preferences to PostgreSQL and manage your daily to-do list.",
    prompt: "Nhớ giúp tôi là tôi thích lập trình Python/FastAPI và đang xây dựng dự án Daily AI Agent. Đồng thời liệt kê các công việc hiện tại của tôi."
  },
  {
    icon: <Search className="w-4 h-4 text-sky-500" />,
    label: "Live Web & URL Research",
    detail: "Search the live web, read full articles by URL, or summarize YouTube videos.",
    prompt: "Tìm kiếm trên web các xu hướng mới nhất về AI Agent và Model Context Protocol (MCP), sau đó tóm tắt ngắn gọn cho tôi."
  },
  {
    icon: <HardDrive className="w-4 h-4 text-indigo-500" />,
    label: "Explore UUIDv7 Storage",
    detail: "List all indexed files, images, and code in storage or search with Multimodal RAG.",
    prompt: "List all indexed files in my storage along with their UUIDv7 file IDs, types, and summaries."
  }
];

export default function ChatArea({
  session,
  onSendMessage,
  onRetryMessage,
  onDeleteMessage,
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

  const indexedFiles = files.filter((f) => f.status === 'indexed');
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
    scrollToBottom('smooth');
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

  const getFileById = (id: string) => files.find((f) => f.id === id);

  return (
    <section className="flex-1 flex flex-col bg-white text-slate-900 h-full relative overflow-hidden" id="chat-area">
      {/* Header */}
      <header className="flex items-center justify-between px-6 py-3.5 bg-white border-b border-slate-200 z-10">
        <div className="flex items-center gap-3 min-w-0">
          <button
            onClick={onToggleMobile}
            className="p-2 -ml-2 text-slate-500 hover:text-slate-800 hover:bg-slate-100 rounded-lg lg:hidden transition cursor-pointer"
            id="mobile-sidebar-toggle"
          >
            <Menu className="w-5 h-5" />
          </button>

          <div className="min-w-0">
            {session ? (
              <>
                <div className="flex items-center gap-2">
                  <h2 className="text-sm font-semibold text-slate-800 truncate max-w-[200px] sm:max-w-xs md:max-w-md lg:max-w-lg">{session.title}</h2>
                </div>
                <div className="flex items-center gap-1.5 mt-0.5">
                  <span className="w-1.5 h-1.5 rounded-full bg-emerald-500 animate-pulse"></span>
                  <span className="text-[10px] text-slate-400 font-medium">
                    {selectedFileIds.length > 0
                      ? `Scoped to ${selectedFileIds.length} UUIDv7 file(s)`
                      : `Ready • ${indexedFiles.length} indexed file(s) in storage`}
                  </span>
                </div>
              </>
            ) : (
              <>
                <div className="flex items-center gap-2">
                  <h2 className="text-sm font-semibold text-slate-800">Daily Personal AI Agent &amp; Multimodal Storage</h2>
                </div>
                <p className="text-[10px] text-slate-400 font-medium">Chat about anything, manage tasks &amp; memories, search the web, or query UUIDv7 files</p>
              </>
            )}
          </div>
        </div>

        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => onOpenStorageModal()}
            className="flex items-center gap-1.5 px-3 py-1.5 bg-slate-100 hover:bg-indigo-50 text-slate-700 hover:text-indigo-700 border border-slate-200 hover:border-indigo-200 rounded-xl text-xs font-semibold transition cursor-pointer"
            title="Open Unified File Storage Manager"
          >
            <HardDrive className="w-3.5 h-3.5 text-indigo-600" />
            <span className="hidden sm:inline">File Storage</span>
            <span className="px-1.5 py-0.2 bg-white text-slate-600 rounded-md text-[10px] font-mono border border-slate-200">
              {files.length}
            </span>
          </button>

          {isStreaming && (
            <div className="flex items-center gap-1.5 px-3 py-1 bg-indigo-50 border border-indigo-100 text-indigo-600 rounded-full text-[10px] font-semibold">
              <Loader2 className="w-3 h-3 animate-spin" />
              Processing
            </div>
          )}
        </div>
      </header>

      {/* Message List */}
      <div
        ref={scrollContainerRef}
        onScroll={handleScroll}
        className="flex-1 overflow-y-auto px-4 py-6 md:p-8 space-y-6 scrollbar-thin scrollbar-thumb-slate-200 scrollbar-track-transparent bg-slate-50/30"
        id="messages-container"
      >
        {!session || session.messages.length === 0 ? (
          <div className="max-w-2xl mx-auto flex flex-col items-center justify-center py-10 space-y-8">
            <div className="flex flex-col items-center text-center space-y-3">
              <div className="p-4 bg-gradient-to-br from-indigo-50 to-indigo-100/60 border border-indigo-100 rounded-2xl shadow-sm">
                <Bot className="w-10 h-10 text-indigo-600" />
              </div>
              <h1 className="text-2xl font-bold tracking-tight text-slate-800 mt-2">
                Daily Personal AI Agent &amp; Multimodal RAG
              </h1>
              <p className="text-slate-500 text-sm max-w-md leading-relaxed">
                Chat naturally about any topic, save persistent memories, manage daily tasks, search the live web &amp; weather, or scope queries to{' '}
                <code className="text-xs bg-slate-100 px-1.5 py-0.5 rounded font-mono text-indigo-600">UUIDv7</code>{' '}
                files and images.
              </p>
            </div>

            <div className="w-full space-y-3">
              <h3 className="text-[10px] font-bold text-slate-400 tracking-wider font-mono text-center mb-1">EXPERT SUGGESTIONS</h3>
              <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                {STARTER_PROMPTS.map((starter, idx) => (
                  <button
                    key={idx}
                    onClick={() => {
                      if (!session) {
                        onSendMessage(
                          starter.prompt,
                          undefined,
                          selectedFileIds.length > 0 ? selectedFileIds : undefined
                        );
                      } else {
                        setInput(starter.prompt);
                      }
                    }}
                    className="flex flex-col text-left p-4 bg-white hover:bg-indigo-50/30 border border-slate-200 hover:border-indigo-200 rounded-xl transition-all duration-200 group cursor-pointer hover:shadow-sm"
                  >
                    <div className="flex items-center gap-2 mb-1.5 font-semibold text-slate-700 text-xs">
                      {starter.icon}
                      <span>{starter.label}</span>
                    </div>
                    <p className="text-xs text-slate-500 group-hover:text-slate-600 line-clamp-2 leading-relaxed">{starter.detail}</p>
                  </button>
                ))}
              </div>
            </div>
          </div>
        ) : (
          <div className="max-w-3xl mx-auto space-y-6">
            {session.messages.map((message) => {
              const isUser = message.role === 'user';
              return (
                <div
                  key={message.id}
                  className={`flex gap-3.5 ${isUser ? 'justify-end' : 'justify-start'}`}
                  id={`msg-block-${message.id}`}
                >
                  {!isUser && (
                    <div className="w-8 h-8 rounded-xl bg-gradient-to-br from-indigo-50 to-indigo-100/60 border border-indigo-100 flex items-center justify-center shrink-0 shadow-sm">
                      <Bot className="w-4 h-4 text-indigo-600" />
                    </div>
                  )}

                  <div className={`flex flex-col max-w-[85%] min-w-0 space-y-1.5 ${isUser ? 'items-end' : 'items-start'}`}>
                    <div className="flex items-center gap-2 text-[10px] text-slate-400 font-mono flex-wrap overflow-hidden">
                      <span>{isUser ? 'You' : (message.modelUsed || 'RAG Assistant')}</span>
                      <span>•</span>
                      <span>{new Date(message.timestamp).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}</span>
                      {isUser && (
                        <>
                          <span>•</span>
                          <span className="flex items-center gap-1">
                            {(!message.status || message.status === 'sending') && (
                              <>
                                <Clock className="w-3 h-3 text-slate-400 animate-pulse" />
                                <span>Sending</span>
                              </>
                            )}
                            {message.status === 'sent' && (
                              <>
                                <Check className="w-3 h-3 text-slate-400" />
                                <span>Sent</span>
                              </>
                            )}
                            {message.status === 'delivered' && (
                              <>
                                <CheckCheck className="w-3 h-3 text-slate-400" />
                                <span>Delivered</span>
                              </>
                            )}
                            {message.status === 'read' && (
                              <>
                                <CheckCheck className="w-3 h-3 text-indigo-600" />
                                <span className="text-indigo-600 font-semibold">Read</span>
                              </>
                            )}
                          </span>
                        </>
                      )}
                    </div>

                    {/* User message attachments & scoped file pills */}
                    {isUser && ((message.attachments && message.attachments.length > 0) || (message.selectedFileIds && message.selectedFileIds.length > 0)) && (
                      <div className="flex flex-wrap gap-1.5 justify-end mb-1">
                        {message.attachments?.map((att, idx) => (
                          <div
                            key={idx}
                            className="relative rounded-xl overflow-hidden border border-slate-200 bg-white shadow-xs p-1 flex items-center gap-2"
                          >
                            <img
                              src={att.preview_url.startsWith('http') ? att.preview_url : `${apiBase}${att.preview_url}`}
                              alt={att.filename}
                              className="w-14 h-14 object-cover rounded-lg"
                            />
                            <div className="pr-2 text-[10px] text-slate-600 max-w-[120px]">
                              <div className="font-semibold truncate">{att.filename}</div>
                              <div className="text-slate-400 font-mono">Chat Image</div>
                            </div>
                          </div>
                        ))}
                        {message.selectedFileIds?.map((fid) => {
                          const fObj = getFileById(fid);
                          return (
                            <span
                              key={fid}
                              onClick={() => onOpenStorageModal(fid)}
                              className="inline-flex items-center gap-1 px-2 py-0.5 rounded-lg text-[10px] font-mono bg-indigo-50 text-indigo-700 border border-indigo-200 cursor-pointer hover:bg-indigo-100"
                              title={`UUIDv7: ${fid}`}
                            >
                              {getFileTypeIcon(fObj?.file_type || 'document', 'w-3 h-3')}
                              <span className="max-w-[110px] truncate font-sans font-medium">
                                {fObj ? fObj.filename : `${fid.slice(0, 8)}…`}
                              </span>
                              <span className="text-indigo-400">({fid.slice(0, 6)})</span>
                            </span>
                          );
                        })}
                      </div>
                    )}

                    <div className={`p-4 rounded-2xl shadow-sm border ${
                      isUser
                        ? 'bg-slate-100 text-slate-800 rounded-tr-none border-slate-200/60'
                        : message.error
                          ? 'bg-rose-50/70 border-rose-200 text-slate-800 rounded-tl-none'
                          : 'bg-white border-slate-200 rounded-tl-none text-slate-800'
                    }`}>
                      {isUser ? (
                        <p className="whitespace-pre-wrap text-sm break-words leading-relaxed">{message.content}</p>
                      ) : message.error ? (
                        <div className="space-y-3">
                          {message.toolCalls && typeof message.toolCalls === 'object' && Object.keys(message.toolCalls).length > 0 && (
                            <div className="mb-2">
                              <ToolCallGroup
                                toolCalls={message.toolCalls as Record<number, import('../types').ToolCallState>}
                                isStreaming={false}
                              />
                            </div>
                          )}
                          {message.thinking && <ThinkingPanel thinking={message.thinking} />}
                          {message.content && !message.content.includes(message.errorMessage || 'lỗi') && (
                            <div className="text-sm text-slate-700 leading-relaxed mb-2 opacity-80">
                              <MarkdownRenderer
                                content={message.content}
                                citations={message.citations}
                                onCitationClick={handleCitationClick}
                                apiBase={apiBase}
                              />
                            </div>
                          )}

                          {/* Error Banner & Action Bar */}
                          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 pt-2.5 mt-1 border-t border-rose-200/70 text-xs">
                            <div className="flex items-start sm:items-center gap-2 text-rose-700 font-medium">
                              <AlertCircle className="w-4 h-4 shrink-0 text-rose-600 mt-0.5 sm:mt-0" />
                              <span className="leading-snug">{message.errorMessage || message.content || 'Đã có lỗi xảy ra trong quá trình xử lý.'}</span>
                            </div>
                            <div className="flex items-center gap-2 shrink-0 self-end sm:self-auto">
                              {onRetryMessage && (
                                <button
                                  type="button"
                                  onClick={() => onRetryMessage(message.id)}
                                  disabled={isStreaming}
                                  className="inline-flex items-center gap-1.5 px-3 py-1.5 bg-rose-600 hover:bg-rose-700 disabled:opacity-50 text-white rounded-lg text-xs font-semibold cursor-pointer shadow-xs transition"
                                  title="Thử lại câu hỏi này"
                                >
                                  <RotateCcw className="w-3.5 h-3.5" />
                                  <span>Thử lại</span>
                                </button>
                              )}
                              {onDeleteMessage && (
                                <button
                                  type="button"
                                  onClick={() => onDeleteMessage(message.id)}
                                  disabled={isStreaming}
                                  className="inline-flex items-center gap-1 px-2.5 py-1.5 bg-white hover:bg-rose-100 disabled:opacity-50 text-rose-700 border border-rose-200 rounded-lg text-xs font-medium cursor-pointer transition"
                                  title="Xóa tin nhắn lỗi này"
                                >
                                  <Trash2 className="w-3.5 h-3.5" />
                                  <span>Xóa</span>
                                </button>
                              )}
                            </div>
                          </div>
                        </div>
                      ) : (
                        <>
                          {message.toolCalls && typeof message.toolCalls === 'object' && Object.keys(message.toolCalls).length > 0 && (
                            <div className="mb-3">
                              <ToolCallGroup
                                toolCalls={message.toolCalls as Record<number, import('../types').ToolCallState>}
                                isStreaming={isStreaming && message.id === session?.messages[session.messages.length - 1]?.id}
                              />
                            </div>
                          )}
                          {message.thinking && <ThinkingPanel thinking={message.thinking} />}
                          {message.content && (
                            <MarkdownRenderer
                              content={message.content}
                              citations={message.citations}
                              onCitationClick={handleCitationClick}
                              apiBase={apiBase}
                            />
                          )}

                          {message.citations && message.citations.length > 0 && (
                            <div className="mt-3 pt-3 border-t border-slate-100 flex flex-wrap items-center gap-1.5">
                              <span className="text-[11px] font-medium text-slate-400 flex items-center gap-1 mr-1">
                                <Bookmark className="w-3 h-3 text-indigo-500" />
                                Sources ({message.citations.length}):
                              </span>
                              {message.citations.map((c) => (
                                <button
                                  key={`src-pill-${c.id}-${c.chunk_id}`}
                                  type="button"
                                  onClick={() => handleCitationClick(c)}
                                  className="inline-flex items-center gap-1 px-2 py-0.5 rounded-lg text-xs bg-slate-50 hover:bg-indigo-50 text-slate-600 hover:text-indigo-700 border border-slate-200/80 hover:border-indigo-200 transition cursor-pointer"
                                  title={`Click to inspect passage from ${c.filename}${c.file_id ? ` (UUIDv7: ${c.file_id})` : ''}`}
                                >
                                  <span className="font-mono font-bold text-[10px] text-indigo-600">[{c.id}]</span>
                                  <span className="max-w-[130px] truncate">{c.filename}</span>
                                  {c.file_id && (
                                    <span className="text-[9px] font-mono text-slate-400">
                                      #{c.file_id.slice(0, 6)}
                                    </span>
                                  )}
                                </button>
                              ))}
                            </div>
                          )}
                        </>
                      )}
                    </div>
                  </div>

                  {isUser && (
                    <div className="w-8 h-8 rounded-xl bg-slate-200 flex items-center justify-center shrink-0 shadow-sm">
                      <User className="w-4 h-4 text-slate-600" />
                    </div>
                  )}
                </div>
              );
            })}

            {isStreaming && (
              <div className="flex gap-3.5 justify-start">
                <div className="w-8 h-8 rounded-xl bg-gradient-to-br from-indigo-50 to-indigo-100/60 border border-indigo-100 flex items-center justify-center shrink-0 shadow-sm animate-pulse">
                  <Bot className="w-4 h-4 text-indigo-600" />
                </div>
                <div className="flex flex-col items-start space-y-1">
                  <div className="text-[10px] text-slate-400 font-mono">
                    <span>Thinking...</span>
                  </div>
                  <div className="flex items-center justify-center px-4 py-3 bg-white border border-slate-200 rounded-2xl rounded-tl-none shadow-sm">
                    <Loader2 className="w-4 h-4 text-indigo-600 animate-spin" />
                  </div>
                </div>
              </div>
            )}
          </div>
        )}
        <div ref={messagesEndRef} />
      </div>

      {/* Floating Scroll To Bottom Button */}
      {showScrollBtn && (
        <button
          onClick={() => scrollToBottom('smooth')}
          className="absolute bottom-28 right-6 md:right-10 p-2.5 bg-white hover:bg-slate-50 border border-slate-200 text-slate-500 hover:text-slate-800 rounded-xl shadow-md transition hover:scale-105 cursor-pointer z-10"
          title="Scroll to bottom"
          id="scroll-to-bottom-btn"
        >
          <ArrowDown className="w-4 h-4" />
        </button>
      )}

      {/* Input Tray */}
      <footer className="p-4 md:p-6 bg-gradient-to-t from-white via-white/95 to-transparent border-t border-slate-200/60">
        <div className="max-w-3xl mx-auto relative space-y-2">
          {/* Active Scoped Files & Attached Chat Images Bar */}
          {(selectedFileIds.length > 0 || attachments.length > 0) && (
            <div className="flex flex-wrap items-center gap-1.5 px-1">
              {/* Attached Chat Images */}
              {attachments.map((att, idx) => (
                <div
                  key={`att-${idx}`}
                  className="flex items-center gap-2 pl-1.5 pr-2 py-1 bg-pink-50/70 border border-pink-200 rounded-xl text-xs text-pink-900 shadow-2xs"
                >
                  <img
                    src={att.preview_url.startsWith('http') ? att.preview_url : `${apiBase}${att.preview_url}`}
                    alt={att.filename}
                    className="w-8 h-8 rounded-lg object-cover border border-pink-200"
                  />
                  <div className="min-w-0">
                    <div className="font-semibold text-[11px] truncate max-w-[120px]">{att.filename}</div>
                    <div className="text-[9px] text-pink-600 font-mono">Ready for Vision / CLIP Search</div>
                  </div>
                  <button
                    type="button"
                    onClick={() => removeAttachment(idx)}
                    className="p-0.5 text-pink-400 hover:text-pink-700 rounded-md bg-transparent border-0 cursor-pointer"
                    title="Remove image"
                  >
                    <X className="w-3.5 h-3.5" />
                  </button>
                </div>
              ))}

              {/* Quick action chips when an image is attached */}
              {attachments.length > 0 && !input.trim() && (
                <div className="flex items-center gap-1">
                  <button
                    type="button"
                    onClick={() => setInput('Find visually similar images in my storage and compare them with this uploaded image.')}
                    className="px-2.5 py-1 bg-white hover:bg-indigo-50 text-indigo-600 border border-indigo-200 rounded-lg text-[10px] font-semibold cursor-pointer transition"
                  >
                    🔍 Find Similar Images
                  </button>
                  <button
                    type="button"
                    onClick={() => setInput('Inspect this image in detail, extract any visible text/OCR, and explain what it shows.')}
                    className="px-2.5 py-1 bg-white hover:bg-indigo-50 text-indigo-600 border border-indigo-200 rounded-lg text-[10px] font-semibold cursor-pointer transition"
                  >
                    👁️ Inspect Image (Vision)
                  </button>
                </div>
              )}

              {/* Selected UUIDv7 Storage File Chips */}
              {selectedFileIds.map((fid) => {
                const fileObj = getFileById(fid);
                return (
                  <span
                    key={fid}
                    className="inline-flex items-center gap-1.5 px-2.5 py-1 bg-indigo-50/80 border border-indigo-200 text-indigo-800 rounded-xl text-[11px] font-medium shadow-2xs"
                    title={`Scoped UUIDv7: ${fid}`}
                  >
                    {getFileTypeIcon(fileObj?.file_type || 'document', 'w-3.5 h-3.5')}
                    <span className="truncate max-w-[130px] font-semibold">
                      {fileObj ? fileObj.filename : 'File'}
                    </span>
                    <span className="font-mono text-[9px] text-indigo-500 bg-white px-1 py-0.2 rounded border border-indigo-100">
                      {fid.slice(0, 8)}
                    </span>
                    <button
                      type="button"
                      onClick={() => onToggleSelectFile(fid)}
                      className="text-indigo-400 hover:text-indigo-700 p-0 bg-transparent border-0 cursor-pointer"
                      title="Remove from scope"
                    >
                      <X className="w-3 h-3" />
                    </button>
                  </span>
                );
              })}

              {selectedFileIds.length > 1 && (
                <button
                  type="button"
                  onClick={() => onSetSelectedFileIds([])}
                  className="text-[10px] text-slate-400 hover:text-rose-600 font-mono underline px-1 bg-transparent border-0 cursor-pointer"
                >
                  Clear scope
                </button>
              )}
            </div>
          )}

          {/* Main Input Box with Toolbar */}
          <div className="bg-slate-50 border border-slate-200 focus-within:border-indigo-500/80 focus-within:bg-white rounded-2xl shadow-sm transition-all p-2 flex flex-col gap-1.5">
            {/* Top Toolbar inside Input Box: File Dropdown Selector + Attach Image */}
            <div className="flex items-center justify-between px-1.5 pt-0.5 border-b border-slate-200/50 pb-1.5">
              <div className="flex items-center gap-2">
                {/* Dropdown File Selector */}
                <div className="relative" ref={dropdownRef}>
                  <button
                    type="button"
                    onClick={() => setIsFileDropdownOpen((v) => !v)}
                    className={`flex items-center gap-1.5 px-2.5 py-1 rounded-xl text-xs font-semibold transition cursor-pointer border ${
                      selectedFileIds.length > 0
                        ? 'bg-indigo-600 text-white border-indigo-600 shadow-xs'
                        : 'bg-white hover:bg-slate-100 text-slate-700 border-slate-200'
                    }`}
                    id="file-scope-dropdown-btn"
                    title="Select specific files (by UUIDv7) from your storage to interact with in chat"
                  >
                    <FolderOpen className="w-3.5 h-3.5" />
                    <span>
                      {selectedFileIds.length === 0
                        ? `All Storage Files (${files.length})`
                        : `${selectedFileIds.length} File${selectedFileIds.length > 1 ? 's' : ''} Selected (UUIDv7)`}
                    </span>
                    <ChevronDown className="w-3.5 h-3.5 opacity-80" />
                  </button>

                  {/* Popover Dropdown */}
                  {isFileDropdownOpen && (
                    <div className="absolute bottom-full left-0 mb-2 w-80 sm:w-96 bg-white border border-slate-200 rounded-2xl shadow-xl z-30 overflow-hidden flex flex-col animate-in fade-in zoom-in-95 duration-150">
                      <div className="p-2.5 bg-slate-50 border-b border-slate-200 flex items-center justify-between">
                        <span className="text-[11px] font-bold text-slate-700 font-mono uppercase tracking-wider">
                          Scope Chat by File ID (UUIDv7)
                        </span>
                        <div className="flex items-center gap-2">
                          <button
                            type="button"
                            onClick={() => onSetSelectedFileIds(files.map((f) => f.id))}
                            className="text-[10px] text-indigo-600 hover:underline font-semibold bg-transparent border-0 cursor-pointer p-0"
                          >
                            Select All
                          </button>
                          <span className="text-slate-300">•</span>
                          <button
                            type="button"
                            onClick={() => onSetSelectedFileIds([])}
                            className="text-[10px] text-slate-500 hover:text-rose-600 hover:underline font-semibold bg-transparent border-0 cursor-pointer p-0"
                          >
                            Clear
                          </button>
                        </div>
                      </div>

                      {/* Search inside dropdown */}
                      <div className="p-2 border-b border-slate-100">
                        <div className="flex items-center gap-2 px-2.5 py-1.5 bg-slate-50 border border-slate-200 rounded-xl">
                          <Search className="w-3.5 h-3.5 text-slate-400" />
                          <input
                            type="text"
                            value={fileSearchQuery}
                            onChange={(e) => setFileSearchQuery(e.target.value)}
                            placeholder="Filter by filename, UUIDv7, or type..."
                            className="w-full text-xs bg-transparent border-0 focus:outline-none text-slate-800"
                          />
                        </div>
                      </div>

                      {/* File items */}
                      <div className="max-h-60 overflow-y-auto divide-y divide-slate-100">
                        {filteredDropdownFiles.length === 0 ? (
                          <div className="p-6 text-center text-xs text-slate-400">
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
                                className={`flex items-center justify-between px-3 py-2 text-xs cursor-pointer transition ${
                                  isSelected ? 'bg-indigo-50/70' : 'hover:bg-slate-50'
                                }`}
                              >
                                <div className="flex items-center gap-2.5 min-w-0 flex-1">
                                  {isSelected ? (
                                    <CheckSquare className="w-4 h-4 text-indigo-600 shrink-0" />
                                  ) : (
                                    <SquareIcon className="w-4 h-4 text-slate-300 shrink-0" />
                                  )}

                                  {isImg && thumb ? (
                                    <img
                                      src={thumb}
                                      alt={f.filename}
                                      className="w-7 h-7 rounded-md object-cover shrink-0 border border-slate-200"
                                    />
                                  ) : (
                                    <span className="shrink-0">{getFileTypeIcon(f.file_type, 'w-4 h-4')}</span>
                                  )}

                                  <div className="min-w-0 flex-1">
                                    <div className="font-semibold text-slate-800 truncate">{f.filename}</div>
                                    <div className="flex items-center gap-1.5 text-[10px] text-slate-400 font-mono">
                                      <span>UUIDv7: {f.id.slice(0, 8)}…</span>
                                      <span>•</span>
                                      <span className="uppercase">{f.file_type}</span>
                                    </div>
                                  </div>
                                </div>

                                <div className="flex items-center gap-1.5 shrink-0">
                                  <span
                                    className={`px-1.5 py-0.5 rounded text-[9px] font-mono font-semibold ${
                                      f.status === 'indexed'
                                        ? 'bg-emerald-50 text-emerald-600'
                                        : 'bg-amber-50 text-amber-600'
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
                                    className="p-1 text-slate-400 hover:text-indigo-600 rounded hover:bg-slate-200/60 bg-transparent border-0 cursor-pointer"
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

                      <div className="p-2 bg-slate-50 border-t border-slate-200 flex items-center justify-between">
                        <span className="text-[10px] text-slate-500 font-mono">
                          {selectedFileIds.length === 0
                            ? 'Searching all storage files'
                            : `${selectedFileIds.length} UUIDv7 file(s) scoped`}
                        </span>
                        <button
                          type="button"
                          onClick={() => {
                            setIsFileDropdownOpen(false);
                            onOpenStorageModal();
                          }}
                          className="text-[11px] font-semibold text-indigo-600 hover:text-indigo-700 flex items-center gap-1 bg-transparent border-0 cursor-pointer"
                        >
                          <HardDrive className="w-3 h-3" />
                          Open Storage Manager
                        </button>
                      </div>
                    </div>
                  )}
                </div>

                {/* Upload Chat Image for Visual Search / Vision Inspection */}
                <input
                  ref={chatImageInputRef}
                  type="file"
                  accept="image/*"
                  onChange={handleAttachImageChange}
                  className="hidden"
                  id="chat-image-upload-input"
                />
                <button
                  type="button"
                  onClick={() => chatImageInputRef.current?.click()}
                  disabled={isUploadingAttachment || isStreaming}
                  className="flex items-center gap-1.5 px-2.5 py-1 bg-white hover:bg-pink-50 text-slate-700 hover:text-pink-700 border border-slate-200 hover:border-pink-200 rounded-xl text-xs font-semibold transition cursor-pointer disabled:opacity-50"
                  title="Attach an image to search visually similar images (CLIP) or inspect directly with Vision LLM"
                  id="attach-chat-image-btn"
                >
                  {isUploadingAttachment ? (
                    <Loader2 className="w-3.5 h-3.5 animate-spin text-pink-600" />
                  ) : (
                    <ImagePlus className="w-3.5 h-3.5 text-pink-500" />
                  )}
                  <span>{isUploadingAttachment ? 'Uploading...' : 'Attach Image'}</span>
                </button>
              </div>

              <span className="text-[10px] text-slate-400 font-mono hidden sm:inline">
                UUIDv7 Mode • CLIP ViT-L-14
              </span>
            </div>

            {/* Textarea & Send Button Row */}
            <div className="flex items-end gap-2">
              <textarea
                value={input}
                onChange={(e) => setInput(e.target.value)}
                onKeyDown={handleKeyDown}
                onPaste={handlePaste}
                placeholder={
                  attachments.length > 0
                    ? "Ask about the attached image or find similar images in storage..."
                    : selectedFileIds.length > 0
                      ? `Ask about your ${selectedFileIds.length} selected UUIDv7 file(s)...`
                      : "Type a message or paste an image... (Shift+Enter for new line)"
                }
                rows={1}
                className="flex-1 max-h-36 min-h-[36px] bg-transparent resize-none border-0 text-slate-800 placeholder:text-slate-400 focus:outline-none focus-visible:outline-none px-3 py-2 text-sm leading-relaxed"
                id="chat-input-textarea"
              />

              <div className="flex items-center gap-2 pr-1 pb-1">
                {input.length > 0 && (
                  <span className="text-[10px] text-slate-400 font-mono font-medium hidden sm:inline-block">
                    {input.length} chars
                  </span>
                )}

                <button
                  type="button"
                  onClick={isStreaming ? onStopGeneration : handleSend}
                  disabled={!isStreaming && !input.trim() && attachments.length === 0}
                  className={`p-2 font-medium rounded-xl transition cursor-pointer active:scale-[0.97] shadow-sm ${
                    isStreaming
                      ? 'bg-red-500 hover:bg-red-600 text-white'
                      : 'bg-indigo-600 hover:bg-indigo-700 disabled:opacity-30 text-white'
                  }`}
                  id={isStreaming ? "stop-msg-btn" : "send-msg-btn"}
                  title={isStreaming ? "Stop generation" : "Send message"}
                >
                  {isStreaming ? (
                    <Square className="w-4 h-4 fill-current" />
                  ) : (
                    <Send className="w-4 h-4" />
                  )}
                </button>
              </div>
            </div>
          </div>

          <div className="flex justify-between items-center mt-1 px-1 text-[10px] text-slate-400 leading-relaxed font-mono">
            <span>Enter to send • Paste image to attach • Scope files via dropdown</span>
            <span>Multimodal Storage &amp; RAG Assistant</span>
          </div>
        </div>
      </footer>

      <CitationInspectorModal
        citation={selectedCitation}
        isOpen={isCitationModalOpen}
        onClose={() => setIsCitationModalOpen(false)}
      />
    </section>
  );
}

/**
 * @license
 * SPDX-License-Identifier: Apache-2.0
 */

import React, { useState, useRef, useEffect } from 'react';
import {
  ArrowUp,
  Loader2,
  Sparkle,
  Sparkles,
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
  Brain,
  SlidersHorizontal,
  PenTool,
  Wand2,
  Mic,
  MicOff,
  Star,
  GitFork,
  Download,
  Layers,
  FolderKanban,
} from 'lucide-react';
import {
  ChatSession,
  Citation,
  StorageFileItem,
  ChatAttachment,
  UpstreamModelItem,
  ToolCatalogItem,
  SkillItem,
  ResponseStyleItem,
  ArtifactItem,
  ProjectItem,
} from '../types';
import MarkdownRenderer, { extractArtifactsFromContent } from './MarkdownRenderer';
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
  onForkSession?: (upToMessageId?: string) => void;
  onRegenerateTitle?: () => void;
  onToggleStarSession?: (sessionId: string) => void;
  onRenameSession?: (sessionId: string, newTitle: string) => void;
  onDeleteSession?: (sessionId: string) => void;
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
  apiKey?: string;
  // Claude Ecosystem Props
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
  onOpenArtifact: (artifact: ArtifactItem) => void;
  sessionArtifactsCount?: number;
  onToggleArtifactDrawer?: () => void;
}

const CLAUDE_MODE_TABS = [
  {
    label: 'Morning Briefing',
    Icon: CalendarIcon,
    prompt:
      'Tạo cho tôi bản tin Daily Briefing hôm nay tại TP.HCM (thời gian, thời tiết 3 ngày tới, danh sách công việc đang chờ và các ghi nhớ cá nhân).',
  },
  {
    label: 'Interactive Artifact',
    Icon: Layers,
    prompt:
      'Create an interactive HTML/CSS/JS Pomodoro Timer & Daily Task Tracker dashboard as a Claude Artifact so I can preview it live.',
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
    label: 'Write & Tasks',
    Icon: PenLine,
    prompt:
      'Nhớ giúp tôi là tôi thích lập trình Python/FastAPI và đang xây dựng dự án Daily AI Agent. Đồng thời liệt kê các công việc hiện tại của tôi.',
  },
];

const messageActionButtonClassName =
  'flex size-7 items-center justify-center rounded-md text-[var(--text-secondary)] transition-colors hover:bg-[#1a1a18]/6 hover:text-[var(--text-primary)] cursor-pointer';

export default function ChatArea({
  session,
  onSendMessage,
  onRetryMessage,
  onDeleteMessage,
  onEditMessage,
  onForkSession,
  onRegenerateTitle,
  onToggleStarSession,
  onRenameSession,
  onDeleteSession,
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
  apiKey = '',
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
  onOpenArtifact,
  sessionArtifactsCount = 0,
  onToggleArtifactDrawer,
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

  // Popover states
  const [isModelDropdownOpen, setIsModelDropdownOpen] = useState(false);
  const [isFileDropdownOpen, setIsFileDropdownOpen] = useState(false);
  const [isToolsDropdownOpen, setIsToolsDropdownOpen] = useState(false);
  const [isStyleDropdownOpen, setIsStyleDropdownOpen] = useState(false);
  const [isHeaderMenuOpen, setIsHeaderMenuOpen] = useState(false);
  const [showSlashMenu, setShowSlashMenu] = useState(false);
  const [isEnhancingPrompt, setIsEnhancingPrompt] = useState(false);
  const [isListening, setIsListening] = useState(false);

  const [fileSearchQuery, setFileSearchQuery] = useState('');
  const modelDropdownRef = useRef<HTMLDivElement>(null);
  const dropdownRef = useRef<HTMLDivElement>(null);
  const toolsDropdownRef = useRef<HTMLDivElement>(null);
  const styleDropdownRef = useRef<HTMLDivElement>(null);
  const headerMenuRef = useRef<HTMLDivElement>(null);
  const recognitionRef = useRef<any>(null);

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
      if (toolsDropdownRef.current && !toolsDropdownRef.current.contains(e.target as Node)) {
        setIsToolsDropdownOpen(false);
      }
      if (styleDropdownRef.current && !styleDropdownRef.current.contains(e.target as Node)) {
        setIsStyleDropdownOpen(false);
      }
      if (headerMenuRef.current && !headerMenuRef.current.contains(e.target as Node)) {
        setIsHeaderMenuOpen(false);
      }
    };
    document.addEventListener('mousedown', handleClickOutside);
    return () => document.removeEventListener('mousedown', handleClickOutside);
  }, []);

  // Slash command detection when typing '/' at start of input
  useEffect(() => {
    if (input.startsWith('/') && !input.includes(' ')) {
      setShowSlashMenu(true);
    } else {
      setShowSlashMenu(false);
    }
  }, [input]);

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

  const handleEnhancePrompt = async () => {
    if (!input.trim() || isEnhancingPrompt) return;
    setIsEnhancingPrompt(true);
    try {
      const res = await fetch('/api/chat/enhance-prompt', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          ...(apiKey ? { 'X-API-Key': apiKey } : {}),
        },
        body: JSON.stringify({
          prompt: input.trim(),
          model_id: selectedModelId,
        }),
      });
      if (res.ok) {
        const data = await res.json();
        if (data.enhanced_prompt) {
          setInput(data.enhanced_prompt);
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
    recognition.lang = 'vi-VN';
    recognition.interimResults = false;
    recognition.maxAlternatives = 1;

    recognition.onresult = (event: any) => {
      const transcript = event.results[0][0].transcript;
      setInput((prev) => (prev ? `${prev} ${transcript}` : transcript));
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

  const handleExportMarkdown = () => {
    if (!session) return;
    const lines: string[] = [`# ${session.title}\n`];
    session.messages.forEach((m) => {
      const speaker = m.role === 'user' ? 'User' : 'Claude';
      lines.push(`## ${speaker}\n\n${m.content}\n`);
    });
    const blob = new Blob([lines.join('\n')], { type: 'text/markdown;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `${session.title.replace(/[^a-z0-9-_]+/gi, '_')}.md`;
    a.click();
    URL.revokeObjectURL(url);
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
    setShowSlashMenu(false);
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
  const activeModelObj =
    models.find((m) => m.id === selectedModelId) ||
    models[0] || {
      id: selectedModelId || 'claude-sonnet-4-6',
      display_name: selectedModelId || 'Claude Sonnet 4.6',
      description: 'Authorized model from localhost:8080',
      supports_thinking: true,
      supports_vision: true,
      supports_tools: true,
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

  // Context token estimation
  const totalThreadChars =
    (session?.messages.reduce((acc, m) => acc + (m.content?.length || 0), 0) || 0) +
    input.length;
  const estimatedTokens = Math.max(1, Math.round(totalThreadChars / 4));

  /**
   * Claude Web Composer Component (shared between Centered Empty State and Sticky Footer)
   */
  const renderComposer = (isEmptyStateView: boolean) => (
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
                    setInput('');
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
        onChange={(e) => setInput(e.target.value)}
        onKeyDown={handleKeyDown}
        onPaste={handlePaste}
        placeholder={
          attachments.length > 0
            ? 'Ask about the attached image or find similar images in storage...'
            : selectedFileIds.length > 0
              ? `Reply to Claude (${selectedFileIds.length} UUIDv7 file${selectedFileIds.length > 1 ? 's' : ''} scoped)...`
              : isEmptyStateView
                ? 'How can I help you today? (Type / for Skills)'
                : 'Reply to Claude... (Type / for Skills)'
        }
        rows={1}
        className="block max-h-64 min-h-7 w-full resize-none bg-transparent font-sans text-[15px] leading-relaxed text-[var(--text-primary)] outline-none placeholder:text-[#9a9893]"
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
            className="px-2.5 py-1 bg-[var(--bg-primary)] hover:bg-[var(--bg-hover)] text-[var(--text-primary)] border border-[var(--border-main)] rounded-lg text-[11px] font-medium cursor-pointer transition"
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
            className="px-2.5 py-1 bg-[var(--bg-primary)] hover:bg-[var(--bg-hover)] text-[var(--text-primary)] border border-[var(--border-main)] rounded-lg text-[11px] font-medium cursor-pointer transition"
          >
            Inspect image with Vision
          </button>
        </div>
      )}

      {/* Attachments & Scoped UUIDv7 File Pills Strip */}
      {(attachments.length > 0 || selectedFileIds.length > 0) && (
        <div className="flex flex-wrap items-center gap-2 pt-1">
          {attachments.map((att, idx) => {
            const imgUrl = (att.preview_url || (att as any).url || '').startsWith('http')
              ? att.preview_url || (att as any).url
              : `${apiBase}${att.preview_url || (att as any).url}`;
            return (
              <div key={`att-${idx}`} className="group/thumbnail relative">
                <div
                  className="overflow-hidden rounded-lg border border-[var(--border-main)] bg-[var(--bg-primary)]"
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

          {selectedFileIds.map((fid) => {
            const fileObj = getFileById(fid);
            return (
              <span
                key={fid}
                className="inline-flex items-center gap-1.5 px-2.5 py-1 bg-[var(--bg-primary)] border border-[var(--border-main)] text-[var(--text-primary)] rounded-lg text-xs font-sans"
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
                  className="text-[#8a8780] hover:text-[var(--text-primary)] p-0.5 rounded cursor-pointer"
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
      <div className="flex flex-wrap w-full items-center gap-1 pt-0.5">
        {/* Hidden Image Upload Input */}
        <input
          ref={chatImageInputRef}
          type="file"
          accept="image/*"
          onChange={handleAttachImageChange}
          className="hidden"
          id="chat-image-upload-input"
        />

        {/* + Add Attachment Button */}
        <button
          type="button"
          onClick={() => chatImageInputRef.current?.click()}
          disabled={isUploadingAttachment || isStreaming}
          aria-label="Add attachment"
          title="Attach image for Vision or CLIP visual similarity search"
          className="flex size-8 shrink-0 items-center justify-center rounded-lg border border-transparent hover:border-[var(--border-main)] text-[var(--text-secondary)] transition-colors hover:bg-[#1a1a18]/5 hover:text-[var(--text-primary)] disabled:opacity-40 cursor-pointer"
          id="attach-chat-image-btn"
        >
          {isUploadingAttachment ? (
            <Loader2 className="size-4 animate-spin text-[#c96442]" />
          ) : (
            <Plus className="size-4" />
          )}
        </button>

        {/* Extended Thinking Mode Toggle (`Brain`) */}
        <button
          type="button"
          onClick={onToggleThinkingMode}
          title="Toggle Claude Extended Thinking (Step-by-step deep reasoning)"
          className={`flex h-8 items-center gap-1.5 rounded-lg px-2.5 text-xs font-medium transition-colors cursor-pointer border ${
            thinkingMode
              ? 'bg-[#c96442]/15 text-[#c96442] border-[#c96442]/35'
              : 'border-transparent text-[var(--text-secondary)] hover:bg-[#1a1a18]/5 hover:text-[var(--text-primary)]'
          }`}
          id="thinking-mode-toggle-btn"
        >
          <Brain className="size-3.5" />
          <span className="hidden sm:inline">Thinking</span>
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
              } left-0 w-80 sm:w-96 bg-[var(--bg-card)] border border-[var(--border-main)] rounded-2xl shadow-2xl z-40 overflow-hidden flex flex-col`}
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
              } left-0 w-64 bg-[var(--bg-card)] border border-[var(--border-main)] rounded-2xl shadow-xl z-40 p-1.5`}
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
              } left-0 w-80 sm:w-96 bg-[var(--bg-card)] border border-[var(--border-main)] rounded-2xl shadow-2xl z-40 overflow-hidden flex flex-col`}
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
                              className="w-6 h-6 rounded object-cover shrink-0 border border-[var(--border-main)]"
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
        <div className="ml-auto flex items-center gap-1.5">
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
                } right-0 w-72 sm:w-80 max-h-80 overflow-y-auto rounded-2xl border border-[var(--border-main)] bg-[var(--bg-card)] p-1.5 shadow-2xl z-40`}
              >
                <div className="px-2.5 py-1.5 text-[10px] font-semibold uppercase tracking-wider text-[var(--text-secondary)] flex items-center justify-between">
                  <span>Authorized Models (`:8080`)</span>
                  <span className="font-mono text-[#c96442]">{models.length} available</span>
                </div>
                {models.map((m) => (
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
      className="flex-1 flex flex-col bg-[var(--bg-primary)] text-[var(--text-primary)] h-full relative overflow-hidden"
      id="chat-area"
    >
      {/* Minimalist Top Bar (Claude Web style with Interactive Thread Header Menu) */}
      <header className="flex h-12 shrink-0 items-center justify-between px-4 bg-[var(--bg-primary)]/85 backdrop-blur-xs z-20 border-b border-transparent">
        <div className="flex items-center gap-2 min-w-0">
          <button
            type="button"
            onClick={onToggleMobile}
            className="flex size-8 items-center justify-center text-[var(--text-secondary)] hover:text-[var(--text-primary)] hover:bg-[#1a1a18]/5 rounded-lg lg:hidden transition cursor-pointer"
            id="mobile-sidebar-toggle"
          >
            <Menu className="size-4" />
          </button>

          {!isEmptyThread && session && (
            <div className="relative" ref={headerMenuRef}>
              <button
                type="button"
                onClick={() => setIsHeaderMenuOpen((v) => !v)}
                className="flex items-center gap-1.5 px-2.5 py-1 rounded-lg hover:bg-[var(--bg-hover)]/60 transition-colors cursor-pointer min-w-0"
              >
                {session.starred && (
                  <Star className="w-3.5 h-3.5 fill-[#c96442] text-[#c96442] shrink-0" />
                )}
                <h2 className="text-[13.5px] font-medium text-[var(--text-primary)] truncate max-w-[200px] sm:max-w-md">
                  {session.title}
                </h2>
                <ChevronDown className="size-3.5 text-[#8a8780] shrink-0" />
              </button>

              {isHeaderMenuOpen && (
                <div className="absolute top-full left-0 mt-1.5 w-56 rounded-2xl border border-[var(--border-main)] bg-[var(--bg-card)] shadow-xl p-1.5 z-40 text-xs">
                  {onToggleStarSession && (
                    <button
                      type="button"
                      onClick={() => {
                        onToggleStarSession(session.id);
                        setIsHeaderMenuOpen(false);
                      }}
                      className="w-full flex items-center gap-2.5 px-3 py-2 rounded-xl text-[var(--text-primary)] hover:bg-[var(--bg-hover)]/60 text-left"
                    >
                      <Star
                        className={`w-3.5 h-3.5 ${
                          session.starred ? 'fill-[#c96442] text-[#c96442]' : ''
                        }`}
                      />
                      <span>{session.starred ? 'Unstar conversation' : 'Star conversation'}</span>
                    </button>
                  )}

                  {onRegenerateTitle && (
                    <button
                      type="button"
                      onClick={() => {
                        onRegenerateTitle();
                        setIsHeaderMenuOpen(false);
                      }}
                      className="w-full flex items-center gap-2.5 px-3 py-2 rounded-xl text-[var(--text-primary)] hover:bg-[var(--bg-hover)]/60 text-left"
                    >
                      <Sparkles className="w-3.5 h-3.5 text-[#c96442]" />
                      <span>Regenerate AI Title</span>
                    </button>
                  )}

                  {onRenameSession && (
                    <button
                      type="button"
                      onClick={() => {
                        setIsHeaderMenuOpen(false);
                        const nextTitle = window.prompt('Rename conversation:', session.title);
                        if (nextTitle && nextTitle.trim()) {
                          onRenameSession(session.id, nextTitle.trim());
                        }
                      }}
                      className="w-full flex items-center gap-2.5 px-3 py-2 rounded-xl text-[var(--text-primary)] hover:bg-[var(--bg-hover)]/60 text-left"
                    >
                      <Pencil className="w-3.5 h-3.5" />
                      <span>Rename</span>
                    </button>
                  )}

                  {onForkSession && (
                    <button
                      type="button"
                      onClick={() => {
                        onForkSession();
                        setIsHeaderMenuOpen(false);
                      }}
                      className="w-full flex items-center gap-2.5 px-3 py-2 rounded-xl text-[var(--text-primary)] hover:bg-[var(--bg-hover)]/60 text-left"
                    >
                      <GitFork className="w-3.5 h-3.5" />
                      <span>Fork conversation</span>
                    </button>
                  )}

                  <button
                    type="button"
                    onClick={() => {
                      handleExportMarkdown();
                      setIsHeaderMenuOpen(false);
                    }}
                    className="w-full flex items-center gap-2.5 px-3 py-2 rounded-xl text-[var(--text-primary)] hover:bg-[var(--bg-hover)]/60 text-left"
                  >
                    <Download className="w-3.5 h-3.5" />
                    <span>Export Markdown (.md)</span>
                  </button>

                  {onDeleteSession && (
                    <button
                      type="button"
                      onClick={() => {
                        setIsHeaderMenuOpen(false);
                        onDeleteSession(session.id);
                      }}
                      className="w-full flex items-center gap-2.5 px-3 py-2 rounded-xl text-red-500 hover:bg-red-500/10 text-left"
                    >
                      <Trash2 className="w-3.5 h-3.5" />
                      <span>Delete conversation</span>
                    </button>
                  )}
                </div>
              )}
            </div>
          )}
        </div>

        <div className="flex items-center gap-2">
          {sessionArtifactsCount > 0 && onToggleArtifactDrawer && (
            <button
              type="button"
              onClick={onToggleArtifactDrawer}
              className="flex items-center gap-1.5 px-2.5 py-1 bg-[#c96442]/12 hover:bg-[#c96442]/20 text-[#c96442] border border-[#c96442]/30 rounded-lg text-xs font-medium transition-colors cursor-pointer"
              title="Toggle Split-Screen Claude Artifacts Panel"
            >
              <Layers className="w-3.5 h-3.5" />
              <span>Artifacts ({sessionArtifactsCount})</span>
            </button>
          )}

          <button
            type="button"
            onClick={() => onOpenStorageModal()}
            className="flex items-center gap-1.5 px-2.5 py-1 bg-transparent hover:bg-[var(--bg-hover)] text-[var(--text-primary)] border border-[var(--border-main)] rounded-lg text-xs font-medium transition-colors cursor-pointer"
            title="Open Project Knowledge & UUIDv7 File Storage"
          >
            <FolderOpen className="w-3.5 h-3.5 text-[var(--text-secondary)]" />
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
            <p className="flex items-center justify-center gap-3 font-serif text-3xl text-[var(--text-primary)] sm:text-4xl tracking-[-0.015em] text-center">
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
                  className="flex h-8 items-center gap-1.5 rounded-lg border border-[var(--border-main)] bg-transparent px-3 text-sm whitespace-nowrap text-[var(--text-secondary)] hover:text-[var(--text-primary)] transition-colors hover:bg-[var(--bg-card)]/80 cursor-pointer"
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
                            const imgSrc = (
                              att.preview_url ||
                              (att as any).url ||
                              ''
                            ).startsWith('http')
                              ? att.preview_url || (att as any).url
                              : `${apiBase}${att.preview_url || (att as any).url}`;
                            return (
                              <div
                                key={idx}
                                className="overflow-hidden rounded-lg border border-[var(--border-main)] bg-[var(--bg-card)] shadow-2xs"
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
                                className="inline-flex items-center gap-1 px-2 py-0.5 rounded-md text-[11px] bg-[var(--bg-sidebar)] text-[var(--text-primary)] border border-[var(--border-main)] cursor-pointer"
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
                        <div className="w-full max-w-[85%] rounded-2xl border border-[#c96442] bg-[var(--bg-card)] p-3 shadow-xs space-y-2">
                          <textarea
                            value={editingText}
                            onChange={(e) => setEditingText(e.target.value)}
                            className="w-full resize-none bg-transparent font-sans text-[15px] text-[var(--text-primary)] focus:outline-none leading-relaxed"
                            rows={2}
                            autoFocus
                          />
                          <div className="flex justify-end gap-2">
                            <button
                              type="button"
                              onClick={() => setEditingMessageId(null)}
                              className="px-3 py-1 rounded-lg text-xs font-medium text-[var(--text-secondary)] hover:bg-[var(--bg-hover)] cursor-pointer"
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
                          <div className="max-w-[80%] rounded-2xl bg-[#E5E0D6] dark:bg-zinc-800 px-4 py-2.5 font-sans text-[15px] leading-relaxed wrap-break-word whitespace-pre-wrap text-[var(--text-primary)]">
                            {message.content}
                          </div>

                          {/* Hover Action Bar (Edit, Fork, Copy) */}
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
                            {onForkSession && (
                              <button
                                type="button"
                                onClick={() => onForkSession(message.id)}
                                className={messageActionButtonClassName}
                                title="Fork conversation from here"
                              >
                                <GitFork className="size-3.5" />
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
                          <div className="flex items-center gap-2 py-2 text-sm text-[var(--text-secondary)] font-serif italic">
                            <Sparkle className="size-4 fill-[#c96442] text-[#c96442] animate-spin" />
                            <span>Thinking…</span>
                          </div>
                        )}

                      {/* Assistant Prose */}
                      {message.content &&
                        (!message.error ||
                          !message.content.includes(message.errorMessage || 'lỗi')) && (
                          <div className="prose-claude font-serif leading-[1.68] wrap-break-word text-[var(--text-primary)]">
                            <MarkdownRenderer
                              content={message.content}
                              citations={message.citations}
                              onCitationClick={handleCitationClick}
                              onOpenArtifact={onOpenArtifact}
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
                                className="inline-flex items-center gap-1 px-2.5 py-1.5 bg-[var(--bg-card)] text-[var(--text-secondary)] border border-[var(--border-main)] rounded-lg text-xs font-medium cursor-pointer transition"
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
                        <div className="mt-3 pt-2.5 border-t border-[var(--border-main)] flex flex-wrap items-center gap-1.5 font-sans">
                          <span className="text-[11px] font-medium text-[#8a8780] flex items-center gap-1 mr-1">
                            <Bookmark className="w-3 h-3 text-[#c96442]" />
                            Sources ({message.citations.length}):
                          </span>
                          {message.citations.map((c) => (
                            <button
                              key={`src-pill-${c.id}-${c.chunk_id}`}
                              type="button"
                              onClick={() => handleCitationClick(c)}
                              className="inline-flex items-center gap-1 px-2 py-0.5 rounded-md text-xs bg-[var(--bg-card)] text-[var(--text-primary)] hover:text-[#c96442] border border-[var(--border-main)] hover:border-[#c96442]/40 transition cursor-pointer"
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
                        <div className="mt-1.5 flex items-center gap-1 opacity-0 transition-opacity group-focus-within/message:opacity-100 group-hover/message:opacity-100 font-sans">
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
                          {onForkSession && (
                            <button
                              type="button"
                              onClick={() => onForkSession(message.id)}
                              className={messageActionButtonClassName}
                              title="Fork conversation from here"
                            >
                              <GitFork className="size-3.5" />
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
                          {message.modelUsed && (
                            <span className="ml-2 text-[10.5px] font-mono text-[var(--text-secondary)]">
                              {message.modelUsed}
                            </span>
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
          <footer className="sticky bottom-0 mx-auto mt-auto w-full max-w-3xl bg-linear-to-b from-transparent via-[var(--bg-primary)]/90 to-[var(--bg-primary)] pt-3 pb-2.5">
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
          className="absolute bottom-28 left-1/2 -translate-x-1/2 p-2 bg-[var(--bg-card)] border border-[var(--border-main)] text-[var(--text-secondary)] hover:text-[var(--text-primary)] rounded-full shadow-md transition cursor-pointer z-20"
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
export { extractArtifactsFromContent };

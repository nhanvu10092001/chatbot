/**
 * @license
 * SPDX-License-Identifier: Apache-2.0
 */

import React, { useState, useRef, useEffect } from 'react';
import { ArrowDown, FolderOpen, Bot } from 'lucide-react';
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
  ThreadFileItem,
} from '../types';
import { extractArtifactsFromContent } from './MarkdownRenderer';
import CitationInspectorModal from './CitationInspectorModal';
import ThreadFilesPanel from './ThreadFilesPanel';
import { withAuthUrl } from '../authClient';
import {
  ChatHeader,
  ChatComposer,
  ChatMessageItem,
  ChatEmptyState,
  isAttachmentImage,
} from './chat';

interface ChatAreaProps {
  session: ChatSession | null;
  /** True while the URL points at a thread whose data is still loading. */
  isLoadingThread?: boolean;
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
  hasLlmConfigured?: boolean;
  onOpenSettings?: (tab?: any) => void;
  // Thread-scoped Files Props
  threadFiles?: ThreadFileItem[];
  isUploadingThreadFile?: boolean;
  onToggleThreadFile?: (fileId: string, isActive: boolean) => void;
  onRemoveThreadFile?: (fileId: string) => void;
  onUploadThreadFile?: (files: FileList | File[]) => void;
  onPinGlobalFileToThread?: (fileId: string) => void;
}

export default function ChatArea({
  session,
  isLoadingThread = false,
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
  hasLlmConfigured = true,
  onOpenSettings,
  threadFiles = [],
  isUploadingThreadFile = false,
  onToggleThreadFile,
  onRemoveThreadFile,
  onUploadThreadFile,
  onPinGlobalFileToThread,
}: ChatAreaProps) {
  const [input, setInput] = useState('');
  const [showScrollBtn, setShowScrollBtn] = useState(false);
  const [selectedCitation, setSelectedCitation] = useState<Citation | null>(null);
  const [isCitationModalOpen, setIsCitationModalOpen] = useState(false);
  const [showEmptyThreadFilesPanel, setShowEmptyThreadFilesPanel] = useState(false);

  // Chat file & image attachments state
  const [attachments, setAttachments] = useState<ChatAttachment[]>([]);
  const [isUploadingAttachment, setIsUploadingAttachment] = useState(false);
  const [isDraggingOverChat, setIsDraggingOverChat] = useState(false);
  const [queuedBySession, setQueuedBySession] = useState<
    Record<
      string,
      Array<{
        text: string;
        attachments?: ChatAttachment[];
        selectedFileIds?: string[];
      }>
    >
  >({});

  const messagesEndRef = useRef<HTMLDivElement>(null);
  const scrollContainerRef = useRef<HTMLDivElement>(null);
  const isAutoScrollActiveRef = useRef<boolean>(true);
  const lastScrollTopRef = useRef<number>(0);
  const prevSessionIdRef = useRef<string | undefined>(session?.id);
  const prevMessagesLengthRef = useRef<number>(session?.messages.length || 0);
  const touchStartYRef = useRef<number>(0);

  const handleCitationClick = (citation: Citation) => {
    setSelectedCitation(citation);
    setIsCitationModalOpen(true);
  };

  const scrollToBottom = (behavior: ScrollBehavior = 'auto') => {
    const container = scrollContainerRef.current;
    if (container) {
      if (behavior === 'smooth') {
        container.scrollTo({
          top: container.scrollHeight,
          behavior: 'smooth',
        });
      } else {
        container.scrollTop = container.scrollHeight;
      }
    } else {
      messagesEndRef.current?.scrollIntoView({ behavior });
    }
  };

  const handleScrollToBottom = () => {
    isAutoScrollActiveRef.current = true;
    setShowScrollBtn(false);
    scrollToBottom('smooth');
  };

  useEffect(() => {
    if (!session || session.messages.length === 0) return;

    const isNewSession = prevSessionIdRef.current !== session.id;
    const isNewMessage = session.messages.length > prevMessagesLengthRef.current;
    prevSessionIdRef.current = session.id;
    prevMessagesLengthRef.current = session.messages.length;

    if (isNewSession) {
      isAutoScrollActiveRef.current = true;
      setShowScrollBtn(false);
      scrollToBottom('auto');
      return;
    }

    if (isNewMessage) {
      isAutoScrollActiveRef.current = true;
      setShowScrollBtn(false);
      scrollToBottom('smooth');
      return;
    }

    // While streaming or updating existing message content:
    // Only auto-scroll if user hasn't scrolled up away from bottom
    if (isAutoScrollActiveRef.current) {
      scrollToBottom('auto');
    }
  }, [session?.id, session?.messages, isStreaming]);

  const handleScroll = () => {
    const container = scrollContainerRef.current;
    if (!container) return;

    const { scrollTop, scrollHeight, clientHeight } = container;
    const distanceFromBottom = scrollHeight - scrollTop - clientHeight;
    const isScrollingUp = scrollTop < lastScrollTopRef.current - 1;
    const isScrollingDown = scrollTop > lastScrollTopRef.current + 1;
    const isAtBottom = distanceFromBottom <= 15;

    // 1. If scrolling up (scrollTop decreasing), immediately detach auto-scroll
    if (isScrollingUp) {
      isAutoScrollActiveRef.current = false;
    } 
    // 2. Only re-attach auto-scroll if user is actively scrolling DOWN and reaches the bottom
    else if (isScrollingDown && isAtBottom) {
      isAutoScrollActiveRef.current = true;
    }

    lastScrollTopRef.current = scrollTop;
    setShowScrollBtn(distanceFromBottom > 100);
  };

  const handleWheel = (e: React.WheelEvent<HTMLDivElement>) => {
    if (e.deltaY < 0) {
      // User scrolled up with mouse wheel or trackpad
      isAutoScrollActiveRef.current = false;
    }
  };

  const handleTouchStart = (e: React.TouchEvent<HTMLDivElement>) => {
    touchStartYRef.current = e.touches[0].clientY;
  };

  const handleTouchMove = (e: React.TouchEvent<HTMLDivElement>) => {
    const currentY = e.touches[0].clientY;
    if (currentY > touchStartYRef.current + 5) {
      // Swiping finger down scrolls content up
      isAutoScrollActiveRef.current = false;
    }
    touchStartYRef.current = currentY;
  };

  const uploadFilesListToChat = async (fileList: File[]) => {
    if (fileList.length === 0) return;
    setIsUploadingAttachment(true);
    try {
      const uploadedItems: ChatAttachment[] = [];
      for (const file of fileList) {
        const localBlobUrl = file.type.startsWith('image/')
          ? URL.createObjectURL(file)
          : undefined;
        const uploaded = await onUploadChatImage(file);
        if (uploaded) {
          uploadedItems.push({
            ...uploaded,
            ...(localBlobUrl ? { local_blob_url: localBlobUrl } : {}),
          } as ChatAttachment);
        } else if (localBlobUrl) {
          URL.revokeObjectURL(localBlobUrl);
        }
      }
      if (uploadedItems.length > 0) {
        setAttachments((prev) => [...prev, ...uploadedItems]);
      }
    } finally {
      setIsUploadingAttachment(false);
    }
  };

  const handleAttachImageChange = async (e: React.ChangeEvent<HTMLInputElement>) => {
    if (!e.target.files || e.target.files.length === 0) return;
    const selectedFiles: File[] = Array.from(e.target.files);
    e.target.value = '';
    await uploadFilesListToChat(selectedFiles);
  };

  const handlePaste = async (e: React.ClipboardEvent<HTMLTextAreaElement>) => {
    const items = e.clipboardData?.items;
    if (!items) return;
    const pastedFiles: File[] = [];
    for (let i = 0; i < items.length; i++) {
      const item = items[i];
      if (item.kind === 'file') {
        const file = item.getAsFile();
        if (file) {
          pastedFiles.push(file);
        }
      }
    }
    if (pastedFiles.length > 0) {
      e.preventDefault();
      await uploadFilesListToChat(pastedFiles);
    }
  };

  const handleChatDrop = async (e: React.DragEvent) => {
    e.preventDefault();
    setIsDraggingOverChat(false);
    if (e.dataTransfer?.files && e.dataTransfer.files.length > 0) {
      const dropped: File[] = Array.from(e.dataTransfer.files);
      await uploadFilesListToChat(dropped);
    }
  };

  const removeAttachment = (idx: number) => {
    setAttachments((prev) => {
      const target = prev[idx];
      if (target?.file_id) {
        onSetSelectedFileIds(selectedFileIds.filter((id) => id !== target.file_id));
        onRemoveThreadFile?.(target.file_id);
      }
      return prev.filter((_, i) => i !== idx);
    });
  };

  const handleSend = () => {
    if (!input.trim() && attachments.length === 0) return;
    const hasImgAtt = attachments.some((a) => isAttachmentImage(a));
    const textToSend =
      input.trim() ||
      (attachments.length > 0
        ? hasImgAtt
          ? 'Hãy phân tích chi tiết hình ảnh đính kèm này và trích xuất các thông tin quan trọng.'
          : 'Hãy đọc và phân tích chi tiết nội dung của tệp tài liệu đính kèm này.'
        : '');
    const attToSend = attachments.length > 0 ? attachments : undefined;
    const scopedToSend = selectedFileIds.length > 0 ? selectedFileIds : undefined;

    setInput('');
    setAttachments([]);

    if (isStreaming && session?.id) {
      setQueuedBySession((prev) => ({
        ...prev,
        [session.id]: [
          ...(prev[session.id] || []),
          {
            text: textToSend,
            attachments: attToSend,
            selectedFileIds: scopedToSend,
          },
        ],
      }));
      return;
    }

    onSendMessage(textToSend, attToSend, scopedToSend);
  };

  // Auto-dispatch queued message as soon as current tool/stream turn finishes
  useEffect(() => {
    if (isStreaming || !session?.id) return;
    const sessionQueue = queuedBySession[session.id];
    if (!sessionQueue || sessionQueue.length === 0) return;

    const [nextMsg, ...remaining] = sessionQueue;
    setQueuedBySession((prev) => ({
      ...prev,
      [session.id]: remaining,
    }));
    onSendMessage(nextMsg.text, nextMsg.attachments, nextMsg.selectedFileIds);
  }, [isStreaming, session?.id, queuedBySession, onSendMessage]);

  const activeSessionQueue = session?.id ? queuedBySession[session.id] || [] : [];

  const isEmptyThread = !session || session.messages.length === 0;

  const activeThreadFilesCount = threadFiles.filter((f) => f.is_active).length;
  const shouldShowThreadFilesPanel =
    threadFiles.length > 0 || showEmptyThreadFilesPanel;
  const mergedScopedFileIds = Array.from(
    new Set([
      ...selectedFileIds,
      ...threadFiles.filter((f) => f.is_active).map((f) => f.file_id),
    ])
  );

  const threadFilesElement =
    shouldShowThreadFilesPanel && onToggleThreadFile && onRemoveThreadFile && onUploadThreadFile ? (
      <ThreadFilesPanel
        threadId={session?.id}
        files={threadFiles}
        globalFiles={files}
        onToggle={onToggleThreadFile}
        onRemove={onRemoveThreadFile}
        onUpload={onUploadThreadFile}
        onPinGlobalFile={onPinGlobalFileToThread}
        onInspectFile={(fid) => {
          const tf = threadFiles.find((f) => f.file_id === fid);
          if (tf && tf.scope_type === 'thread') {
            window.open(withAuthUrl(`${apiBase}/api/files/${fid}/content`), '_blank', 'noopener,noreferrer');
          } else {
            onOpenStorageModal(fid);
          }
        }}
        isUploading={isUploadingThreadFile}
        maxFiles={10}
      />
    ) : null;

  const sharedComposerProps = {
    input,
    onChangeInput: setInput,
    attachments,
    isUploadingAttachment,
    onAttachImageChange: handleAttachImageChange,
    onPaste: handlePaste,
    onRemoveAttachment: removeAttachment,
    onSend: handleSend,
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
    activeThreadFilesCount,
    totalThreadFilesCount: threadFiles.length,
    isThreadFilesPanelOpen: shouldShowThreadFilesPanel,
    onToggleThreadFilesPanel: () => setShowEmptyThreadFilesPanel((v) => !v),
  };

  return (
    <section
      className="flex-1 flex flex-col bg-[var(--bg-primary)] text-[var(--text-primary)] h-full relative overflow-hidden"
      id="chat-area"
      onDragOver={(e) => {
        e.preventDefault();
        setIsDraggingOverChat(true);
      }}
      onDragLeave={() => setIsDraggingOverChat(false)}
      onDrop={handleChatDrop}
    >
      {isDraggingOverChat && (
        <div className="absolute inset-4 z-50 rounded-2xl border-2 border-dashed border-[#c96442] bg-[var(--bg-primary)]/90 backdrop-blur-xs flex flex-col items-center justify-center gap-2 pointer-events-none">
          <FolderOpen className="w-9 h-9 text-[#c96442] animate-bounce" />
          <p className="font-serif text-base font-medium text-[var(--text-primary)]">
            Thả tệp vào đây để đính kèm vào cuộc trò chuyện
          </p>
          <p className="text-xs text-[var(--text-secondary)]">
            Hỗ trợ PDF, DOCX, XLSX, CSV, PPTX, Code (PY/TS/JS/SQL...) và Hình ảnh (PNG/JPG/WEBP)
          </p>
        </div>
      )}

      <ChatHeader
        session={session}
        isEmptyThread={isEmptyThread}
        filesCount={files.length}
        sessionArtifactsCount={sessionArtifactsCount}
        onToggleMobile={onToggleMobile}
        onToggleStarSession={onToggleStarSession}
        onRegenerateTitle={onRegenerateTitle}
        onRenameSession={onRenameSession}
        onForkSession={onForkSession}
        onDeleteSession={onDeleteSession}
        onToggleArtifactDrawer={onToggleArtifactDrawer}
        onOpenStorageModal={onOpenStorageModal}
        models={models}
        selectedModelId={selectedModelId}
        onSelectModel={onSelectModel}
      />

      {!hasLlmConfigured && (
        <div className="bg-[#FAF9F5] border-b border-[#c96442]/30 px-4 py-2.5 flex items-center justify-between text-xs text-[#141413] shrink-0">
          <div className="flex items-center gap-2">
            <Bot className="size-4 text-[#c96442] shrink-0" />
            <span>
              <strong className="text-[#c96442]">Chưa cấu hình LLM:</strong> Bạn cần chọn Nhà cung cấp AI (Provider), nhập API Key và chọn Model trước khi gửi tin nhắn.
            </span>
          </div>
          <button
            type="button"
            onClick={() => onOpenSettings?.('provider')}
            className="px-3 py-1 bg-[#c96442] hover:bg-[#b1573a] text-white rounded-lg font-medium cursor-pointer transition shrink-0 ml-3"
          >
            Cấu hình ngay
          </button>
        </div>
      )}

      {isLoadingThread ? (
        <div
          className="flex grow items-center justify-center text-sm text-[var(--text-secondary)]"
          id="thread-loading"
          role="status"
          aria-live="polite"
        >
          <div className="flex items-center gap-2.5">
            <div className="size-4 rounded-full border-2 border-[#c96442] border-t-transparent animate-spin" />
            <span>Đang tải cuộc hội thoại...</span>
          </div>
        </div>
      ) : isEmptyThread ? (
        <ChatEmptyState
          onSendMessage={onSendMessage}
          threadFilesSlot={threadFilesElement}
          {...sharedComposerProps}
        />
      ) : (
        <div
          ref={scrollContainerRef}
          onScroll={handleScroll}
          onWheel={handleWheel}
          onTouchStart={handleTouchStart}
          onTouchMove={handleTouchMove}
          className="flex grow flex-col overflow-y-auto px-4 pt-4"
          id="messages-container"
        >
          <div className="mx-auto w-full max-w-3xl space-y-4 pb-6">
            {session.messages.map((message, mIdx) => (
              <ChatMessageItem
                key={message.id}
                message={message}
                isLastMessage={mIdx === session.messages.length - 1}
                isStreaming={isStreaming}
                apiBase={apiBase}
                files={files}
                onRetryMessage={onRetryMessage}
                onDeleteMessage={onDeleteMessage}
                onEditMessage={onEditMessage}
                onForkSession={onForkSession}
                onCitationClick={handleCitationClick}
                onOpenArtifact={onOpenArtifact}
                onOpenStorageModal={onOpenStorageModal}
              />
            ))}
            <div ref={messagesEndRef} />
          </div>

          <footer className="sticky bottom-0 mx-auto mt-auto w-full max-w-3xl bg-linear-to-b from-transparent via-[var(--bg-primary)]/90 to-[var(--bg-primary)] pt-3 pb-2.5">
            {activeSessionQueue.length > 0 && (
              <div className="mb-2 flex items-center justify-between gap-2 rounded-xl border border-[#c96442]/30 bg-[#c96442]/10 px-3.5 py-2 text-xs text-[var(--text-primary)] shadow-xs">
                <div className="flex items-center gap-2 min-w-0">
                  <span className="size-2 rounded-full bg-[#c96442] animate-pulse shrink-0" />
                  <span className="font-medium text-[#c96442] shrink-0">
                    Đang chờ gửi ({activeSessionQueue.length}):
                  </span>
                  <span className="truncate text-[var(--text-secondary)]">
                    {activeSessionQueue[0].text}
                  </span>
                </div>
                <button
                  type="button"
                  onClick={() => {
                    if (session?.id) {
                      setQueuedBySession((prev) => ({
                        ...prev,
                        [session.id]: [],
                      }));
                    }
                  }}
                  className="text-[11px] font-medium text-[var(--text-secondary)] hover:text-red-500 transition-colors shrink-0 cursor-pointer"
                >
                  Hủy
                </button>
              </div>
            )}
            {threadFilesElement}
            <ChatComposer isEmptyStateView={false} {...sharedComposerProps} />
            <p className="pt-2 text-center text-[11.5px] text-[#8a8780] font-sans">
              Claude can make mistakes. Please double-check responses.
            </p>
          </footer>
        </div>
      )}

      {!isEmptyThread && showScrollBtn && (
        <button
          type="button"
          onClick={handleScrollToBottom}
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
        apiBase={apiBase}
        scopedFileIds={mergedScopedFileIds}
      />
    </section>
  );
}

export { extractArtifactsFromContent };

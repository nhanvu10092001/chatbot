/**
 * @license
 * SPDX-License-Identifier: Apache-2.0
 */

import React, { useState } from 'react';
import {
  Check,
  Bookmark,
  RotateCcw,
  Trash2,
  AlertCircle,
  Clipboard,
  Pencil,
  ThumbsUp,
  ThumbsDown,
  RefreshCw,
  GitFork,
  Sparkle,
  Volume2,
  VolumeX,
  Loader2,
} from 'lucide-react';
import {
  Message,
  Citation,
  StorageFileItem,
  ArtifactItem,
  ToolCallState,
} from '../../types';
import MarkdownRenderer from '../MarkdownRenderer';
import { ToolCallGroup } from '../ToolCallGroup';
import ThinkingPanel from '../ThinkingPanel';
import {
  formatBytes,
  getFileFormatBadge,
  getFileTypeIcon,
} from '../FileStorageModal';
import { withAuthUrl } from '../../authClient';
import { isAttachmentImage, resolveAttachmentImageUrl } from './attachmentUtils';

const messageActionButtonClassName =
  'flex size-7 items-center justify-center rounded-md text-[var(--text-secondary)] transition-colors hover:bg-[#1a1a18]/6 hover:text-[var(--text-primary)] cursor-pointer';

interface ChatMessageItemProps {
  message: Message;
  isLastMessage: boolean;
  isStreaming: boolean;
  apiBase: string;
  files: StorageFileItem[];
  onRetryMessage?: (messageId: string) => void;
  onDeleteMessage?: (messageId: string) => void;
  onEditMessage?: (messageId: string, newContent: string) => void;
  onForkSession?: (upToMessageId?: string) => void;
  onCitationClick: (citation: Citation) => void;
  onOpenArtifact: (artifact: ArtifactItem) => void;
  onOpenStorageModal: (inspectFileId?: string) => void;
}

export default function ChatMessageItem({
  message,
  isLastMessage,
  isStreaming,
  apiBase,
  files,
  onRetryMessage,
  onDeleteMessage,
  onEditMessage,
  onForkSession,
  onCitationClick,
  onOpenArtifact,
  onOpenStorageModal,
}: ChatMessageItemProps) {
  const [copiedMessageId, setCopiedMessageId] = useState<string | null>(null);
  const [isEditingThis, setIsEditingThis] = useState(false);
  const [editingText, setEditingText] = useState('');
  const [feedback, setFeedback] = useState<'up' | 'down' | undefined>(undefined);
  const [isSynthesizing, setIsSynthesizing] = useState<boolean>(false);
  const [isPlayingAudio, setIsPlayingAudio] = useState<boolean>(false);
  const audioRef = React.useRef<HTMLAudioElement | null>(null);

  React.useEffect(() => {
    return () => {
      if (audioRef.current) {
        audioRef.current.pause();
        audioRef.current.src = '';
        audioRef.current = null;
      }
    };
  }, []);

  const handleToggleSpeech = async () => {
    if (isPlayingAudio) {
      if (audioRef.current) {
        audioRef.current.pause();
        audioRef.current.currentTime = 0;
      }
      setIsPlayingAudio(false);
      return;
    }

    if (!message.content || !message.content.trim()) return;

    try {
      setIsSynthesizing(true);
      const res = await fetch(`${apiBase}/api/voice/synthesize`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        credentials: 'include',
        body: JSON.stringify({
          text: message.content,
          language: 'vi',
          speed: 1.0,
        }),
      });

      if (!res.ok) {
        throw new Error(`TTS failed with status ${res.status}`);
      }

      const blob = await res.blob();
      const audioUrl = URL.createObjectURL(blob);
      const audio = new Audio(audioUrl);
      audioRef.current = audio;

      audio.onended = () => {
        setIsPlayingAudio(false);
        URL.revokeObjectURL(audioUrl);
      };

      audio.onerror = () => {
        setIsPlayingAudio(false);
        setIsSynthesizing(false);
        URL.revokeObjectURL(audioUrl);
      };

      await audio.play();
      setIsPlayingAudio(true);
    } catch (err) {
      console.error('Lỗi khi phát âm thanh TTS:', err);
    } finally {
      setIsSynthesizing(false);
    }
  };

  const isUser = message.role === 'user';
  const getFileById = (id: string) => files.find((f) => f.id === id);

  const handleCopyMessage = (id: string, text: string) => {
    navigator.clipboard.writeText(text);
    setCopiedMessageId(id);
    setTimeout(() => setCopiedMessageId(null), 1800);
  };

  return (
    <div
      className="group/message relative mx-auto flex w-full max-w-3xl flex-col py-2"
      id={`msg-block-${message.id}`}
    >
      {isUser ? (
        <div className="flex flex-col items-end gap-1">
          {/* User Attachments & Scoped File Cards */}
          {((message.attachments && message.attachments.length > 0) ||
            (message.selectedFileIds && message.selectedFileIds.length > 0)) && (
            <div className="flex flex-wrap gap-2 justify-end mb-1.5">
              {message.attachments?.map((att, idx) => {
                const isImg = isAttachmentImage(att);
                const imgSrc = isImg ? resolveAttachmentImageUrl(att, apiBase) : '';
                const badge = getFileFormatBadge(att.filename, att.extension, att.file_type);
                const sizeStr = att.file_size ? formatBytes(att.file_size) : '';
                return (
                  <div
                    key={idx}
                    onClick={() => {
                      if (att.file_id) onOpenStorageModal(att.file_id);
                    }}
                    className="flex items-center gap-2.5 rounded-xl border border-[var(--border-main)] bg-[var(--bg-card)] p-2 shadow-2xs hover:border-[#c96442]/50 transition cursor-pointer max-w-[240px]"
                    title={`${att.filename} (${badge})`}
                  >
                    {isImg && imgSrc ? (
                      <div className="relative w-12 h-12 rounded-lg overflow-hidden border border-[var(--border-main)] bg-[var(--bg-primary)] shrink-0">
                        <img
                          src={imgSrc}
                          alt={att.filename}
                          className="w-full h-full object-cover"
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
                      <div className="w-11 h-11 rounded-lg border border-[var(--border-main)] bg-[var(--bg-primary)] flex flex-col items-center justify-center shrink-0 gap-0.5">
                        {getFileTypeIcon(att.file_type || 'document', 'w-4 h-4')}
                        <span className="px-1 py-px bg-[#c96442]/15 text-[#c96442] text-[8.5px] font-mono font-bold uppercase rounded">
                          {badge}
                        </span>
                      </div>
                    )}
                    <div className="min-w-0 flex-1 text-left">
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
                  </div>
                );
              })}
              {message.selectedFileIds
                ?.filter((fid) => !message.attachments?.some((a) => a.file_id === fid))
                .map((fid) => {
                  const fObj = getFileById(fid);
                  const isImg = fObj?.file_type === 'image';
                  const badge = getFileFormatBadge(
                    fObj?.filename,
                    fObj?.extension,
                    fObj?.file_type
                  );
                  const sizeStr = fObj?.file_size ? formatBytes(fObj.file_size) : '';
                  const thumbUrl = isImg
                    ? withAuthUrl(
                        fObj?.thumbnail_url
                          ? `${apiBase}${fObj.thumbnail_url}`
                          : `${apiBase}/api/files/${fid}/thumbnail`
                      )
                    : '';
                  return (
                    <div
                      key={fid}
                      onClick={() => onOpenStorageModal(fid)}
                      className="flex items-center gap-2 rounded-xl border border-[var(--border-main)] bg-[var(--bg-sidebar)] p-1.5 px-2.5 shadow-2xs hover:border-[#c96442]/50 transition cursor-pointer max-w-[230px]"
                      title={`UUIDv7: ${fid}`}
                    >
                      {isImg && thumbUrl ? (
                        <div className="relative w-9 h-9 rounded-lg overflow-hidden border border-[var(--border-main)] bg-[var(--bg-card)] shrink-0">
                          <img
                            src={thumbUrl}
                            alt={fObj?.filename || 'Image'}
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
                        <div className="w-8 h-8 rounded-lg border border-[var(--border-main)] bg-[var(--bg-card)] flex flex-col items-center justify-center shrink-0 gap-0.5">
                          {getFileTypeIcon(fObj?.file_type || 'document', 'w-3.5 h-3.5')}
                          <span className="px-1 py-px bg-[#c96442]/15 text-[#c96442] text-[7.5px] font-mono font-bold uppercase rounded">
                            {badge}
                          </span>
                        </div>
                      )}
                      <div className="min-w-0 flex-1 text-left">
                        <div className="text-[11.5px] font-sans font-medium text-[var(--text-primary)] truncate">
                          {fObj ? fObj.filename : `${fid.slice(0, 8)}…`}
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
                    </div>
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
                  onClick={() => setIsEditingThis(false)}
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
                    setIsEditingThis(false);
                  }}
                  className="px-3 py-1 rounded-lg text-xs font-medium bg-[#c96442] text-white hover:bg-[#b1573a] cursor-pointer"
                >
                  Save &amp; submit
                </button>
              </div>
            </div>
          ) : (
            <>
              {/* User White Bubble */}
              <div className="max-w-[80%] rounded-2xl bg-white dark:bg-white text-zinc-900 border border-zinc-200/80 dark:border-zinc-300 shadow-2xs px-4 py-2.5 font-sans text-[15px] leading-relaxed wrap-break-word whitespace-pre-wrap">
                {message.content}
              </div>

              {/* Hover Action Bar (Edit, Fork, Copy) */}
              <div className="-mt-px flex items-center gap-0.5 opacity-0 transition-opacity group-focus-within/message:opacity-100 group-hover/message:opacity-100">
                {onEditMessage && (
                  <button
                    type="button"
                    onClick={() => {
                      setIsEditingThis(true);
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
                  toolCalls={message.toolCalls as Record<number, ToolCallState>}
                  isStreaming={isStreaming && isLastMessage}
                />
              </div>
            )}

          {/* Thinking Accordion */}
          {message.thinking && (
            <ThinkingPanel
              thinking={message.thinking}
              isStreaming={isStreaming && isLastMessage}
              hasContent={Boolean(message.content && message.content.trim().length > 0)}
            />
          )}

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
            (!message.error || !message.content.includes(message.errorMessage || 'lỗi')) && (
              <div className="prose-claude font-serif leading-[1.68] wrap-break-word text-[var(--text-primary)]">
                <MarkdownRenderer
                  content={message.content}
                  citations={message.citations}
                  onCitationClick={onCitationClick}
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
                  onClick={() => onCitationClick(c)}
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
              {/* TTS Read Aloud (OmniVoice) */}
              <button
                type="button"
                onClick={handleToggleSpeech}
                disabled={isSynthesizing}
                className={`${messageActionButtonClassName} ${
                  isPlayingAudio ? 'text-[#c96442] bg-[#c96442]/10' : ''
                }`}
                title={
                  isPlayingAudio
                    ? 'Stop'
                    : isSynthesizing
                    ? 'Đang tạo giọng nói'
                    : 'Đọc bằng giọng nói'
                }
                aria-label="Read aloud with OmniVoice"
              >
                {isSynthesizing ? (
                  <Loader2 className="size-3.5 animate-spin text-[#c96442]" />
                ) : isPlayingAudio ? (
                  <VolumeX className="size-3.5 text-[#c96442] animate-pulse" />
                ) : (
                  <Volume2 className="size-3.5" />
                )}
              </button>
              <button
                type="button"
                onClick={() => setFeedback((prev) => (prev === 'up' ? undefined : 'up'))}
                className={`${messageActionButtonClassName} ${
                  feedback === 'up' ? 'text-[#c96442]' : ''
                }`}
                title="Good response"
              >
                <ThumbsUp className="size-3.5" />
              </button>
              <button
                type="button"
                onClick={() => setFeedback((prev) => (prev === 'down' ? undefined : 'down'))}
                className={`${messageActionButtonClassName} ${
                  feedback === 'down' ? 'text-[#c96442]' : ''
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
}

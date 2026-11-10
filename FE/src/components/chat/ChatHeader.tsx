/**
 * @license
 * SPDX-License-Identifier: Apache-2.0
 */

import React, { useState, useRef, useEffect } from 'react';
import {
  Menu,
  Star,
  ChevronDown,
  Sparkles,
  Pencil,
  GitFork,
  Download,
  Trash2,
  Layers,
  FolderOpen,
  Check,
  X,
} from 'lucide-react';
import { ChatSession } from '../../types';

interface ChatHeaderProps {
  session: ChatSession | null;
  isEmptyThread: boolean;
  filesCount: number;
  sessionArtifactsCount: number;
  onToggleMobile: () => void;
  onToggleStarSession?: (sessionId: string) => void;
  onRegenerateTitle?: () => void;
  onRenameSession?: (sessionId: string, newTitle: string) => void;
  onForkSession?: (upToMessageId?: string) => void;
  onDeleteSession?: (sessionId: string) => void;
  onToggleArtifactDrawer?: () => void;
  onOpenStorageModal: (inspectFileId?: string) => void;
}

export default function ChatHeader({
  session,
  isEmptyThread,
  filesCount,
  sessionArtifactsCount,
  onToggleMobile,
  onToggleStarSession,
  onRegenerateTitle,
  onRenameSession,
  onForkSession,
  onDeleteSession,
  onToggleArtifactDrawer,
  onOpenStorageModal,
}: ChatHeaderProps) {
  const [isHeaderMenuOpen, setIsHeaderMenuOpen] = useState(false);
  const [isRenaming, setIsRenaming] = useState(false);
  const [renameTitle, setRenameTitle] = useState('');
  const headerMenuRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    setIsRenaming(false);
  }, [session?.id]);

  useEffect(() => {
    const handleClickOutside = (e: MouseEvent) => {
      if (headerMenuRef.current && !headerMenuRef.current.contains(e.target as Node)) {
        setIsHeaderMenuOpen(false);
      }
    };
    document.addEventListener('mousedown', handleClickOutside);
    return () => document.removeEventListener('mousedown', handleClickOutside);
  }, []);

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
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  };

  return (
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
          isRenaming ? (
            <form
              onSubmit={(e) => {
                e.preventDefault();
                const trimmed = renameTitle.trim();
                if (trimmed && onRenameSession) {
                  onRenameSession(session.id, trimmed);
                }
                setIsRenaming(false);
              }}
              className="flex items-center gap-1.5 min-w-0"
            >
              <input
                type="text"
                autoFocus
                value={renameTitle}
                onChange={(e) => setRenameTitle(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === 'Escape') {
                    setIsRenaming(false);
                  }
                }}
                className="px-2.5 py-1 text-[13.5px] font-medium bg-[var(--bg-card)] text-[var(--text-primary)] border border-[var(--border-main)] rounded-lg outline-none focus:border-[#c96442] w-48 sm:w-64"
                placeholder="Conversation title..."
              />
              <button
                type="submit"
                className="p-1 text-[#2c6e49] hover:bg-[var(--bg-hover)] rounded-md transition cursor-pointer"
                title="Save title"
              >
                <Check className="size-4" />
              </button>
              <button
                type="button"
                onClick={() => setIsRenaming(false)}
                className="p-1 text-[var(--text-secondary)] hover:text-red-500 hover:bg-[var(--bg-hover)] rounded-md transition cursor-pointer"
                title="Cancel"
              >
                <X className="size-4" />
              </button>
            </form>
          ) : (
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
                        setRenameTitle(session.title);
                        setIsRenaming(true);
                      }}
                      className="w-full flex items-center gap-2.5 px-3 py-2 rounded-xl text-[var(--text-primary)] hover:bg-[var(--bg-hover)]/60 text-left cursor-pointer"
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
          )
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
          <span className="text-[11px] text-[#8a8780]">{filesCount}</span>
        </button>
      </div>
    </header>
  );
}

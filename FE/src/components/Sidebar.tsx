/**
 * @license
 * SPDX-License-Identifier: Apache-2.0
 */

import React, { useState, useRef } from 'react';
import { Link } from 'react-router';
import { threadPath } from '../routing/paths';
import {
  Plus,
  Trash2,
  Edit3,
  Settings,
  Check,
  X,
  Upload,
  FolderOpen,
  PanelLeft,
  Star,
  Search,
  Sparkles,
  FolderKanban,
  Brain,
  ShieldCheck,
  LogOut,
  Sun,
  Moon,
  Command,
} from 'lucide-react';
import {
  ChatSession,
  StorageFileItem,
  AuthSession,
  ProjectItem,
} from '../types';
import {
  ALLOWED_UPLOAD_ACCEPT,
  getFileTypeIcon,
  getFileFormatBadge,
} from './FileStorageModal';
import { withAuthUrl } from '../authClient';

interface SidebarProps {
  sessions: ChatSession[];
  activeSessionId: string | null;
  onNewSession: () => void;
  onDeleteSession: (id: string) => void;
  onRenameSession: (id: string, newTitle: string) => void;
  onToggleStarSession?: (id: string) => void;
  onOpenSettings: (tab?: 'preferences' | 'profile' | 'security' | 'provider' | 'mcp') => void;
  isMobileOpen: boolean;
  onToggleMobile: () => void;
  isCollapsed?: boolean;
  onToggleCollapse?: () => void;
  documents: StorageFileItem[];
  isUploading: boolean;
  onUploadFile: (files: FileList | File[]) => void;
  onRefreshDocuments: () => void;
  onOpenStorageModal: (inspectFileId?: string) => void;
  selectedFileIds: string[];
  onToggleSelectFile: (id: string) => void;
  apiBase: string;
  // Claude Ecosystem Props
  authSession?: AuthSession | null;
  onLogout?: () => void;
  onOpenAdminModal?: () => void;
  onOpenSkillsModal?: () => void;
  onOpenProjectsModal?: () => void;
  onOpenMemoryTasksModal?: () => void;
  onOpenCommandPalette?: () => void;
  activeSkillCount?: number;
  projects?: ProjectItem[];
  activeProjectId?: string | null;
  onSelectProject?: (projectId: string | null) => void;
  theme?: 'light' | 'dark';
  onToggleTheme?: () => void;
}

export default function Sidebar({
  sessions,
  activeSessionId,
  onNewSession,
  onDeleteSession,
  onRenameSession,
  onToggleStarSession,
  onOpenSettings,
  isMobileOpen,
  onToggleMobile,
  isCollapsed = false,
  onToggleCollapse,
  documents,
  isUploading,
  onUploadFile,
  onOpenStorageModal,
  selectedFileIds,
  onToggleSelectFile,
  apiBase,
  authSession,
  onLogout,
  onOpenAdminModal,
  onOpenSkillsModal,
  onOpenProjectsModal,
  onOpenMemoryTasksModal,
  onOpenCommandPalette,
  activeSkillCount = 0,
  projects = [],
  activeProjectId = null,
  onSelectProject,
  theme = 'light',
  onToggleTheme,
}: SidebarProps) {
  const [editingSessionId, setEditingSessionId] = useState<string | null>(null);
  const [editTitle, setEditTitle] = useState('');
  const [searchQuery, setSearchQuery] = useState('');
  const [showAllDocs, setShowAllDocs] = useState(false);
  const fileInputRef = useRef<HTMLInputElement>(null);

  const handleFileUpload = (e: React.ChangeEvent<HTMLInputElement>) => {
    if (e.target.files && e.target.files.length > 0) {
      onUploadFile(e.target.files);
      e.target.value = '';
    }
  };

  const startRename = (session: ChatSession, e: React.MouseEvent) => {
    e.stopPropagation();
    setEditingSessionId(session.id);
    setEditTitle(session.title);
  };

  const cancelRename = (e: React.MouseEvent) => {
    e.stopPropagation();
    setEditingSessionId(null);
  };

  const submitRename = (id: string, e: React.FormEvent | React.MouseEvent) => {
    e.stopPropagation();
    e.preventDefault();
    if (editTitle.trim()) {
      onRenameSession(id, editTitle.trim());
    }
    setEditingSessionId(null);
  };

  const filteredSessions = sessions.filter((s) => {
    if (activeProjectId && s.projectId !== activeProjectId) {
      return false;
    }
    if (!searchQuery.trim()) return true;
    return s.title.toLowerCase().includes(searchQuery.toLowerCase());
  });

  const starredSessions = filteredSessions.filter((s) => s.starred);
  const recentSessions = filteredSessions.filter((s) => !s.starred);
  const activeProject = projects.find((p) => p.id === activeProjectId);

  const renderSessionRow = (session: ChatSession) => {
    const isActive = session.id === activeSessionId;
    const isEditing = session.id === editingSessionId;

    return (
      <div
        key={session.id}
        className={`group relative flex items-center justify-between px-2.5 py-1.5 rounded-lg text-[13px] transition-colors cursor-pointer ${
          isActive
            ? 'bg-[#DCD4C2]/85 dark:bg-zinc-800 text-[var(--text-primary)] font-medium'
            : 'text-[var(--text-secondary)] hover:bg-[#DCD4C2]/45 dark:hover:bg-zinc-800/60 hover:text-[var(--text-primary)]'
        }`}
      >
        {!isEditing && (
          // Real link covering the whole row: plain click navigates client-side,
          // Cmd/Ctrl/Shift/middle-click opens a new tab, right-click can copy the URL.
          // Action buttons are siblings (not nested inside the <a>) to keep valid HTML.
          <Link
            to={threadPath(session.id)}
            aria-current={isActive ? 'page' : undefined}
            aria-label={session.title}
            title={session.title}
            className="absolute inset-0 rounded-lg focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#c96442]/60"
            onClick={(e) => {
              const isPlainLeftClick =
                e.button === 0 && !e.metaKey && !e.ctrlKey && !e.shiftKey && !e.altKey;
              if (isPlainLeftClick && isMobileOpen) onToggleMobile();
            }}
          />
        )}
        <div
          className={`relative flex items-center min-w-0 flex-1 gap-1.5 ${
            isEditing ? '' : 'pointer-events-none'
          }`}
        >
          {session.starred && (
            <Star className="w-3 h-3 fill-[#c96442] text-[#c96442] shrink-0" />
          )}
          {isEditing ? (
            <form
              onSubmit={(e) => submitRename(session.id, e)}
              className="flex items-center gap-1 flex-1 min-w-0"
              onClick={(e) => e.stopPropagation()}
            >
              <input
                type="text"
                value={editTitle}
                onChange={(e) => setEditTitle(e.target.value)}
                className="bg-white dark:bg-zinc-900 border border-[#c96442] rounded px-1.5 py-0.5 text-xs text-[var(--text-primary)] focus:outline-none w-full"
                autoFocus
                id={`rename-input-${session.id}`}
              />
              <button
                type="button"
                onClick={(e) => submitRename(session.id, e)}
                className="text-[#c96442] hover:text-[#b1573a] p-0.5 cursor-pointer"
              >
                <Check className="w-3.5 h-3.5" />
              </button>
              <button
                type="button"
                onClick={cancelRename}
                className="text-[#8a8780] hover:text-[var(--text-primary)] p-0.5 cursor-pointer"
              >
                <X className="w-3.5 h-3.5" />
              </button>
            </form>
          ) : (
            <span className="truncate pr-14">{session.title}</span>
          )}
        </div>

        {!isEditing && (
          <div
            className={`absolute right-1.5 z-10 hidden group-hover:flex group-focus-within:flex items-center gap-0.5 pl-1.5 py-0.5 rounded-md ${
              isActive ? 'bg-[#DCD4C2] dark:bg-zinc-800' : 'bg-[#E3DDD0] dark:bg-zinc-800'
            }`}
          >
            {onToggleStarSession && (
              <button
                type="button"
                onClick={(e) => {
                  e.stopPropagation();
                  onToggleStarSession(session.id);
                }}
                className="text-[#5b5950] hover:text-[#c96442] p-1 rounded hover:bg-[#1a1a18]/8 transition cursor-pointer"
                title={session.starred ? 'Unstar chat' : 'Star chat'}
              >
                <Star
                  className={`w-3.5 h-3.5 ${
                    session.starred ? 'fill-[#c96442] text-[#c96442]' : ''
                  }`}
                />
              </button>
            )}
            <button
              type="button"
              onClick={(e) => startRename(session, e)}
              className="text-[#5b5950] hover:text-[var(--text-primary)] p-1 rounded hover:bg-[#1a1a18]/8 transition cursor-pointer"
              title="Rename"
              id={`rename-btn-${session.id}`}
            >
              <Edit3 className="w-3.5 h-3.5" />
            </button>
            <button
              type="button"
              onClick={(e) => {
                e.stopPropagation();
                onDeleteSession(session.id);
              }}
              className="text-[#5b5950] hover:text-[#b53333] p-1 rounded hover:bg-[#1a1a18]/8 transition cursor-pointer"
              title="Delete"
              id={`delete-btn-${session.id}`}
            >
              <Trash2 className="w-3.5 h-3.5" />
            </button>
          </div>
        )}
      </div>
    );
  };

  return (
    <>
      {/* Mobile Backdrop */}
      {isMobileOpen && (
        <div
          onClick={onToggleMobile}
          className="fixed inset-0 z-40 bg-[#141413]/25 backdrop-blur-[1px] lg:hidden"
        />
      )}

      {/* Claude Web Sidebar Rail */}
      <aside
        className={`fixed inset-y-0 left-0 z-40 flex flex-col bg-[var(--bg-sidebar)] border-r border-[var(--border-main)] text-[var(--text-primary)] transition-all duration-200 ease-out
          lg:translate-x-0 lg:static lg:h-full lg:shrink-0
          ${isMobileOpen ? 'translate-x-0 w-72' : '-translate-x-full'}
          ${isCollapsed ? 'lg:w-14' : 'lg:w-72'}`}
        id="app-sidebar"
      >
        {/* Top Header: Sidebar Toggle + Claude Wordmark */}
        <div
          className={`flex h-13 shrink-0 items-center ${
            isCollapsed ? 'justify-center px-2' : 'justify-between px-3.5'
          }`}
        >
          {!isCollapsed && (
            <button
              type="button"
              onClick={() => onNewSession()}
              className="flex items-center gap-2 text-left focus:outline-none cursor-pointer group"
            >
              <span className="font-serif text-[21px] font-medium tracking-[-0.02em] text-[var(--text-primary)]">
                Claude
              </span>
              {authSession?.role === 'admin' && (
                <span className="text-[10px] font-mono px-1.5 py-0.5 rounded-md bg-[#c96442]/15 text-[#c96442] font-medium">
                  Enterprise
                </span>
              )}
            </button>
          )}

          <div className="flex items-center gap-1">
            {!isCollapsed && onOpenCommandPalette && (
              <button
                type="button"
                onClick={onOpenCommandPalette}
                title="Command Palette (Cmd/Ctrl + K)"
                className="flex items-center gap-1 px-1.5 py-1 rounded-md text-[10px] font-mono text-[var(--text-secondary)] hover:bg-[#1a1a18]/6 hover:text-[var(--text-primary)] transition-colors cursor-pointer"
              >
                <Command className="size-3" />
                <span>K</span>
              </button>
            )}

            {onToggleCollapse && (
              <button
                type="button"
                onClick={onToggleCollapse}
                title={isCollapsed ? 'Expand sidebar' : 'Collapse sidebar'}
                aria-label={isCollapsed ? 'Expand sidebar' : 'Collapse sidebar'}
                className="hidden lg:flex size-8 items-center justify-center rounded-lg text-[var(--text-secondary)] hover:bg-[#1a1a18]/6 hover:text-[var(--text-primary)] transition-colors cursor-pointer"
                id="sidebar-collapse-btn"
              >
                <PanelLeft className="size-4" />
              </button>
            )}

            <button
              type="button"
              onClick={onToggleMobile}
              aria-label="Close sidebar"
              className="flex lg:hidden size-8 items-center justify-center rounded-lg text-[var(--text-secondary)] hover:bg-[#1a1a18]/6 hover:text-[var(--text-primary)] transition-colors cursor-pointer"
            >
              <X className="size-4" />
            </button>
          </div>
        </div>

        {/* Primary Action: New Chat (Claude Terracotta Circle Icon + Label) */}
        <div className={`px-2.5 pb-1.5 ${isCollapsed ? 'flex justify-center' : ''}`}>
          <button
            type="button"
            onClick={() => {
              onNewSession();
              if (isMobileOpen) onToggleMobile();
            }}
            title="Start new chat"
            className={`group flex items-center gap-2.5 rounded-xl text-sm font-medium text-[#c96442] hover:bg-[#c96442]/10 transition-colors cursor-pointer ${
              isCollapsed ? 'size-9 justify-center p-0' : 'w-full px-2.5 py-2'
            }`}
            id="new-chat-btn"
          >
            <span className="flex size-6 shrink-0 items-center justify-center rounded-full bg-[#c96442] text-white shadow-2xs group-hover:bg-[#b1573a] transition-colors">
              <Plus className="size-3.5 stroke-[2.5]" />
            </span>
            {!isCollapsed && (
              <span className="truncate text-[13.5px] font-medium text-[#c96442]">
                New chat
              </span>
            )}
          </button>
        </div>

        {/* Claude Workspace Navigation Rail */}
        <div
          className={`px-2.5 pb-2 ${
            isCollapsed ? 'flex flex-col items-center gap-1' : 'space-y-0.5'
          }`}
        >
          {/* Projects Selector */}
          {onOpenProjectsModal && (
            <button
              type="button"
              onClick={onOpenProjectsModal}
              title="Claude Projects (Workspaces)"
              className={`flex items-center justify-between rounded-lg text-[13px] text-[var(--text-secondary)] hover:bg-[#1a1a18]/6 hover:text-[var(--text-primary)] transition-colors cursor-pointer ${
                isCollapsed ? 'size-9 justify-center p-0 relative' : 'w-full px-2.5 py-1.5'
              }`}
            >
              <span className="flex items-center gap-2.5 min-w-0">
                <FolderKanban className="size-4 shrink-0 text-[#c96442]" />
                {!isCollapsed && (
                  <span className="truncate">
                    {activeProject ? `Project: ${activeProject.name}` : 'Projects'}
                  </span>
                )}
              </span>
              {!isCollapsed && (
                <span className="text-[11px] text-[#8a8780]">
                  {projects.length}
                </span>
              )}
            </button>
          )}

          {/* Skills Library */}
          {onOpenSkillsModal && (
            <button
              type="button"
              onClick={onOpenSkillsModal}
              title="Claude Skills & Slash Commands"
              className={`flex items-center justify-between rounded-lg text-[13px] text-[var(--text-secondary)] hover:bg-[#1a1a18]/6 hover:text-[var(--text-primary)] transition-colors cursor-pointer ${
                isCollapsed ? 'size-9 justify-center p-0 relative' : 'w-full px-2.5 py-1.5'
              }`}
            >
              <span className="flex items-center gap-2.5 min-w-0">
                <Sparkles className="size-4 shrink-0 text-[#c96442]" />
                {!isCollapsed && <span className="truncate">Skills &amp; Commands</span>}
              </span>
              {!isCollapsed && activeSkillCount > 0 && (
                <span className="px-1.5 py-0.5 rounded-full bg-[#c96442]/15 text-[#c96442] text-[10px] font-medium">
                  {activeSkillCount} active
                </span>
              )}
            </button>
          )}

          {/* Memories & Daily Tasks */}
          {onOpenMemoryTasksModal && (
            <button
              type="button"
              onClick={onOpenMemoryTasksModal}
              title="Personal Memory & Daily Tasks Hub"
              className={`flex items-center justify-between rounded-lg text-[13px] text-[var(--text-secondary)] hover:bg-[#1a1a18]/6 hover:text-[var(--text-primary)] transition-colors cursor-pointer ${
                isCollapsed ? 'size-9 justify-center p-0 relative' : 'w-full px-2.5 py-1.5'
              }`}
            >
              <span className="flex items-center gap-2.5 min-w-0">
                <Brain className="size-4 shrink-0 text-[#5b5950]" />
                {!isCollapsed && <span className="truncate">Memories &amp; Tasks</span>}
              </span>
            </button>
          )}

          {/* Files / Knowledge Storage */}
          <button
            type="button"
            onClick={() => onOpenStorageModal()}
            title="Files & Knowledge Storage (UUIDv7)"
            className={`flex items-center justify-between rounded-lg text-[13px] text-[var(--text-secondary)] hover:bg-[#1a1a18]/6 hover:text-[var(--text-primary)] transition-colors cursor-pointer ${
              isCollapsed ? 'size-9 justify-center p-0 relative' : 'w-full px-2.5 py-1.5'
            }`}
            id="open-storage-modal-btn"
          >
            <span className="flex items-center gap-2.5 min-w-0">
              <FolderOpen className="size-4 shrink-0 text-[#5b5950]" />
              {!isCollapsed && <span className="truncate">Files &amp; Knowledge</span>}
            </span>
            {!isCollapsed && (
              <span className="flex items-center gap-1 text-[11px] text-[#8a8780]">
                {selectedFileIds.length > 0 && (
                  <span className="px-1.5 py-0.5 rounded-full bg-[#c96442]/15 text-[#c96442] font-medium">
                    {selectedFileIds.length} active
                  </span>
                )}
                <span>{documents.length}</span>
              </span>
            )}
            {isCollapsed && selectedFileIds.length > 0 && (
              <span className="absolute top-1 right-1 size-2 rounded-full bg-[#c96442]" />
            )}
          </button>

          {!isCollapsed && (
            <div className="px-1 space-y-1">
              <input
                ref={fileInputRef}
                type="file"
                multiple
                accept={ALLOWED_UPLOAD_ACCEPT}
                onChange={handleFileUpload}
                className="hidden"
                id="rag-file-upload"
                disabled={isUploading}
              />
              <button
                type="button"
                onClick={() => fileInputRef.current?.click()}
                disabled={isUploading}
                className={`flex items-center gap-2.5 px-1.5 py-1 rounded-lg text-[12px] transition-colors cursor-pointer w-full text-left ${
                  isUploading
                    ? 'text-[#8a8780] cursor-not-allowed'
                    : 'text-[var(--text-secondary)] hover:bg-[#1a1a18]/6 hover:text-[var(--text-primary)]'
                }`}
              >
                <Upload className="size-3.5 shrink-0 text-[#8a8780]" />
                <span>{isUploading ? 'Uploading files...' : 'Upload to storage'}</span>
              </button>

              {documents.length > 0 && (
                <div className="space-y-1 pt-0.5 max-h-36 overflow-y-auto pr-0.5">
                  {(showAllDocs ? documents : documents.slice(0, 5)).map((doc) => {
                    const isScoped = selectedFileIds.includes(doc.id);
                    const isImg = doc.file_type === 'image';
                    const badge = getFileFormatBadge(
                      doc.filename,
                      doc.extension,
                      doc.file_type
                    );
                    const thumbSrc = doc.thumbnail_url
                      ? withAuthUrl(`${apiBase}${doc.thumbnail_url}`)
                      : isImg
                        ? withAuthUrl(`${apiBase}/api/files/${doc.id}/thumbnail`)
                        : null;
                    return (
                      <div
                        key={doc.id}
                        onClick={() => onToggleSelectFile(doc.id)}
                        title={`${doc.filename} (${badge}) - Click to toggle scope`}
                        className={`flex items-center justify-between gap-1.5 px-1.5 py-1 rounded-lg text-[11.5px] cursor-pointer transition-colors border ${
                          isScoped
                            ? 'bg-[#c96442]/10 border-[#c96442]/35 text-[var(--text-primary)]'
                            : 'border-transparent text-[var(--text-secondary)] hover:bg-[#1a1a18]/5'
                        }`}
                      >
                        <div className="flex items-center gap-1.5 min-w-0 flex-1">
                          {isImg && thumbSrc ? (
                            <img
                              src={thumbSrc}
                              alt={doc.filename}
                              className="w-5 h-5 rounded object-cover shrink-0 border border-[var(--border-main)]"
                              onError={(e) => {
                                const el = e.target as HTMLImageElement;
                                const fb = withAuthUrl(
                                  `${apiBase}/api/files/${doc.id}/content`
                                );
                                if (el.src !== fb) el.src = fb;
                              }}
                            />
                          ) : (
                            <span className="shrink-0">
                              {getFileTypeIcon(doc.file_type, 'w-3.5 h-3.5')}
                            </span>
                          )}
                          <span className="truncate font-medium">{doc.filename}</span>
                        </div>
                        <span className="px-1 py-0.5 rounded bg-[#EAE4D3] dark:bg-zinc-800 text-[#3d3a35] dark:text-zinc-300 text-[9px] font-mono font-bold uppercase shrink-0">
                          {badge}
                        </span>
                      </div>
                    );
                  })}
                </div>
              )}

              {documents.length > 5 && (
                <button
                  type="button"
                  onClick={() => setShowAllDocs((v) => !v)}
                  className="mt-1 px-1.5 text-[11px] text-[#c96442] hover:underline cursor-pointer"
                >
                  {showAllDocs ? 'Show less' : `Show all ${documents.length} files →`}
                </button>
              )}
            </div>
          )}

          {/* Enterprise Admin Console Button */}
          {onOpenAdminModal && (
            <button
              type="button"
              onClick={onOpenAdminModal}
              title="Enterprise Admin Console (API Keys & host.docker.internal:8080 Models)"
              className={`flex items-center justify-between rounded-lg text-[13px] text-[#c96442] hover:bg-[#c96442]/10 transition-colors cursor-pointer ${
                isCollapsed ? 'size-9 justify-center p-0 relative' : 'w-full px-2.5 py-1.5'
              }`}
            >
              <span className="flex items-center gap-2.5 min-w-0 font-medium">
                <ShieldCheck className="size-4 shrink-0 text-[#c96442]" />
                {!isCollapsed && <span className="truncate">Admin Console</span>}
              </span>
              {!isCollapsed && (
                <span className="text-[10px] font-mono px-1.5 py-0.5 rounded bg-[#c96442]/15 text-[#c96442]">
                  :8080
                </span>
              )}
            </button>
          )}
        </div>

        {/* Active Project Filter Banner */}
        {!isCollapsed && activeProject && onSelectProject && (
          <div className="mx-3 mb-2 px-2.5 py-1.5 rounded-lg bg-[#c96442]/12 border border-[#c96442]/25 flex items-center justify-between text-xs">
            <span className="truncate font-medium text-[#c96442]">
              Workspace: {activeProject.name}
            </span>
            <button
              type="button"
              onClick={() => onSelectProject(null)}
              className="text-[#c96442] hover:underline text-[10px] ml-2 shrink-0"
            >
              Clear
            </button>
          </div>
        )}

        {/* Chat Search Box */}
        {!isCollapsed && (
          <div className="px-3 pb-2">
            <div className="flex items-center gap-2 px-2.5 py-1.5 rounded-lg bg-[var(--bg-primary)]/70 border border-[var(--border-main)]">
              <Search className="w-3.5 h-3.5 text-[#8a8780] shrink-0" />
              <input
                type="text"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder="Search conversations..."
                className="w-full bg-transparent text-xs text-[var(--text-primary)] placeholder:text-[#8a8780] focus:outline-none"
              />
              {searchQuery && (
                <button
                  type="button"
                  onClick={() => setSearchQuery('')}
                  className="text-[#8a8780] hover:text-[var(--text-primary)]"
                >
                  <X className="w-3 h-3" />
                </button>
              )}
            </div>
          </div>
        )}

        {/* Starred & Recents List (Hidden when collapsed) */}
        <div
          className={`flex-1 overflow-y-auto px-2.5 py-1 transition-opacity duration-150 ${
            isCollapsed ? 'opacity-0 pointer-events-none overflow-hidden' : 'opacity-100'
          }`}
        >
          {starredSessions.length > 0 && (
            <div className="mb-3">
              <div className="px-2 pb-1 pt-0.5 text-[11px] font-medium text-[#c96442] flex items-center gap-1">
                <Star className="w-3 h-3 fill-[#c96442]" />
                <span>Starred</span>
              </div>
              <div className="space-y-0.5">{starredSessions.map(renderSessionRow)}</div>
            </div>
          )}

          <div className="px-2 pb-1.5 pt-1 text-[11px] font-medium text-[#8a8780]">
            Recents
          </div>

          {recentSessions.length === 0 ? (
            <p className="px-2 py-4 text-xs text-[#8a8780]">
              {searchQuery ? 'No matching chats' : 'No recent chats'}
            </p>
          ) : (
            <div className="space-y-0.5" id="chat-sessions-list">
              {recentSessions.map(renderSessionRow)}
            </div>
          )}
        </div>

        {/* Footer User / API Key Identity + Settings */}
        <div className="p-2.5 border-t border-[var(--border-main)] shrink-0 space-y-1.5">
          {!isCollapsed && authSession && (
            <div className="px-2.5 py-2 rounded-xl bg-[var(--bg-primary)]/75 border border-[var(--border-main)] flex items-center justify-between gap-2">
              <div
                onClick={() => onOpenSettings('profile')}
                title="Chỉnh sửa Hồ sơ, Mật khẩu & Thiết bị đăng nhập"
                className="flex items-center gap-2 min-w-0 cursor-pointer hover:opacity-85 transition"
              >
                <div className="w-6 h-6 rounded-lg bg-[#c96442]/15 text-[#c96442] flex items-center justify-center shrink-0 text-xs font-serif font-medium uppercase">
                  {(authSession.full_name || authSession.username || authSession.name || 'U').slice(0, 1)}
                </div>
                <div className="min-w-0">
                  <div className="text-xs font-medium text-[var(--text-primary)] truncate flex items-center gap-1.5">
                    <span className="truncate">{authSession.full_name || authSession.name}</span>
                    {authSession.role === 'admin' && (
                      <span className="px-1 py-0.5 rounded bg-[#c96442]/15 text-[#c96442] text-[9px] font-mono uppercase shrink-0">
                        Admin
                      </span>
                    )}
                  </div>
                  <div className="text-[10px] font-mono text-[var(--text-secondary)] truncate">
                    {authSession.email || (authSession.username ? `@${authSession.username}` : '')}{authSession.models?.length ? ` • ${authSession.models.length} models` : ''}
                  </div>
                </div>
              </div>

              <div className="flex items-center gap-1 shrink-0">
                {onToggleTheme && (
                  <button
                    type="button"
                    onClick={onToggleTheme}
                    title={`Switch to ${theme === 'light' ? 'Dark' : 'Light'} Mode`}
                    aria-label={theme === 'light' ? 'Switch to dark mode' : 'Switch to light mode'}
                    className="p-1.5 rounded-lg text-[var(--text-secondary)] hover:text-[var(--text-primary)] hover:bg-[var(--bg-hover)] transition-colors cursor-pointer"
                  >
                    {theme === 'light' ? <Moon className="w-3.5 h-3.5" /> : <Sun className="w-3.5 h-3.5" />}
                  </button>
                )}
                {onLogout && (
                  <button
                    type="button"
                    onClick={onLogout}
                    title="Sign out"
                    aria-label="Sign out"
                    className="p-1.5 rounded-lg text-[var(--text-secondary)] hover:text-red-500 hover:bg-red-500/10 transition-colors cursor-pointer"
                  >
                    <LogOut className="w-3.5 h-3.5" />
                  </button>
                )}
              </div>
            </div>
          )}

          <button
            type="button"
            onClick={() => onOpenSettings('preferences')}
            title="Settings, Account & Security"
            className={`flex items-center gap-2.5 rounded-xl text-[13px] text-[var(--text-secondary)] hover:bg-[#1a1a18]/6 hover:text-[var(--text-primary)] transition-colors cursor-pointer ${
              isCollapsed ? 'size-9 justify-center mx-auto p-0' : 'w-full px-2.5 py-1.5'
            }`}
            id="open-settings-btn"
          >
            <div className="flex size-6 shrink-0 items-center justify-center rounded-full bg-[#141413] text-[#F5F4ED] text-[11px] font-medium">
              <Settings className="size-3.5" />
            </div>
            {!isCollapsed && (
              <div className="flex flex-col items-start min-w-0 flex-1">
                <span className="truncate font-medium text-[var(--text-primary)] leading-tight">
                  Settings &amp; Account
                </span>
                <span className="truncate text-[10.5px] text-[#8a8780] leading-tight">
                  AI Providers, Profile &amp; Security
                </span>
              </div>
            )}
          </button>
        </div>
      </aside>
    </>
  );
}

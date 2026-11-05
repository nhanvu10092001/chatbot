/**
 * @license
 * SPDX-License-Identifier: Apache-2.0
 */

import React, { useState } from 'react';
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
} from 'lucide-react';
import { ChatSession, StorageFileItem } from '../types';
import { ALLOWED_UPLOAD_ACCEPT } from './FileStorageModal';

interface SidebarProps {
  sessions: ChatSession[];
  activeSessionId: string | null;
  onSelectSession: (id: string) => void;
  onNewSession: () => void;
  onDeleteSession: (id: string) => void;
  onRenameSession: (id: string, newTitle: string) => void;
  onOpenSettings: () => void;
  isMobileOpen: boolean;
  onToggleMobile: () => void;
  isCollapsed?: boolean;
  onToggleCollapse?: () => void;
  documents: StorageFileItem[];
  isUploading: boolean;
  onUploadFile: (files: FileList | File[]) => void;
  onDeleteDocument: (id: string) => void;
  onRefreshDocuments: () => void;
  onOpenStorageModal: (inspectFileId?: string) => void;
  selectedFileIds: string[];
  onToggleSelectFile: (id: string) => void;
  apiBase: string;
}

export default function Sidebar({
  sessions,
  activeSessionId,
  onSelectSession,
  onNewSession,
  onDeleteSession,
  onRenameSession,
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
}: SidebarProps) {
  const [editingSessionId, setEditingSessionId] = useState<string | null>(null);
  const [editTitle, setEditTitle] = useState('');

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
        className={`fixed inset-y-0 left-0 z-40 flex flex-col bg-[#EAE4D3] border-r border-[#DCD4C2] text-[#1a1a18] transition-all duration-200 ease-out
          lg:translate-x-0 lg:static lg:h-full lg:shrink-0
          ${isMobileOpen ? 'translate-x-0 w-68' : '-translate-x-full'}
          ${isCollapsed ? 'lg:w-13' : 'lg:w-64'}`}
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
              <span className="font-serif text-[21px] font-medium tracking-[-0.02em] text-[#141413]">
                Claude
              </span>
            </button>
          )}

          <div className="flex items-center gap-1">
            {onToggleCollapse && (
              <button
                type="button"
                onClick={onToggleCollapse}
                title={isCollapsed ? 'Expand sidebar' : 'Collapse sidebar'}
                className="hidden lg:flex size-8 items-center justify-center rounded-lg text-[#5b5950] hover:bg-[#1a1a18]/6 hover:text-[#141413] transition-colors cursor-pointer"
                id="sidebar-collapse-btn"
              >
                <PanelLeft className="size-4" />
              </button>
            )}

            <button
              type="button"
              onClick={onToggleMobile}
              className="flex lg:hidden size-8 items-center justify-center rounded-lg text-[#5b5950] hover:bg-[#1a1a18]/6 hover:text-[#141413] transition-colors cursor-pointer"
            >
              <X className="size-4" />
            </button>
          </div>
        </div>

        {/* Primary Action: New Chat (Claude Terracotta Circle Icon + Label) */}
        <div className={`px-2.5 pb-2 ${isCollapsed ? 'flex justify-center' : ''}`}>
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

        {/* Navigation Item: Files / Projects Knowledge Base */}
        <div className={`px-2.5 pb-3 ${isCollapsed ? 'flex flex-col items-center gap-1' : 'space-y-0.5'}`}>
          <button
            type="button"
            onClick={() => onOpenStorageModal()}
            title="Files & Knowledge Storage (UUIDv7)"
            className={`flex items-center justify-between rounded-lg text-[13px] text-[#3d3a35] hover:bg-[#1a1a18]/6 hover:text-[#141413] transition-colors cursor-pointer ${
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
                  <span className="px-1.5 py-0.2 rounded-full bg-[#c96442]/15 text-[#c96442] font-medium">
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
            <div className="px-1">
              <input
                type="file"
                multiple
                accept={ALLOWED_UPLOAD_ACCEPT}
                onChange={handleFileUpload}
                className="hidden"
                id="rag-file-upload"
                disabled={isUploading}
              />
              <label
                htmlFor="rag-file-upload"
                className={`flex items-center gap-2.5 px-1.5 py-1.5 rounded-lg text-[12.5px] transition-colors cursor-pointer ${
                  isUploading
                    ? 'text-[#8a8780] cursor-not-allowed'
                    : 'text-[#5b5950] hover:bg-[#1a1a18]/6 hover:text-[#141413]'
                }`}
              >
                <Upload className="size-3.5 shrink-0 text-[#8a8780]" />
                <span>{isUploading ? 'Uploading files...' : 'Upload to storage'}</span>
              </label>
            </div>
          )}
        </div>

        {/* Recents List (Hidden when collapsed) */}
        <div
          className={`flex-1 overflow-y-auto px-2.5 py-1 transition-opacity duration-150 ${
            isCollapsed ? 'opacity-0 pointer-events-none overflow-hidden' : 'opacity-100'
          }`}
        >
          <div className="px-2 pb-1.5 pt-1 text-[11px] font-medium text-[#8a8780]">
            Recents
          </div>

          {sessions.length === 0 ? (
            <p className="px-2 py-4 text-xs text-[#8a8780]">
              No recent chats
            </p>
          ) : (
            <div className="space-y-0.5" id="chat-sessions-list">
              {sessions.map((session) => {
                const isActive = session.id === activeSessionId;
                const isEditing = session.id === editingSessionId;

                return (
                  <div
                    key={session.id}
                    onClick={() => {
                      onSelectSession(session.id);
                      if (isMobileOpen) onToggleMobile();
                    }}
                    className={`group relative flex items-center justify-between px-2.5 py-1.5 rounded-lg text-[13px] transition-colors cursor-pointer ${
                      isActive
                        ? 'bg-[#DCD4C2]/80 text-[#141413] font-medium'
                        : 'text-[#3d3a35] hover:bg-[#DCD4C2]/45 hover:text-[#141413]'
                    }`}
                  >
                    <div className="flex items-center min-w-0 flex-1">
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
                            className="bg-white border border-[#c96442] rounded px-1.5 py-0.5 text-xs text-[#141413] focus:outline-none w-full"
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
                            className="text-[#8a8780] hover:text-[#141413] p-0.5 cursor-pointer"
                          >
                            <X className="w-3.5 h-3.5" />
                          </button>
                        </form>
                      ) : (
                        <span className="truncate pr-10">{session.title}</span>
                      )}
                    </div>

                    {!isEditing && (
                      <div
                        className={`absolute right-1.5 hidden group-hover:flex items-center gap-0.5 pl-2 py-0.5 rounded-md ${
                          isActive ? 'bg-[#DCD4C2]' : 'bg-[#E3DDD0]'
                        }`}
                      >
                        <button
                          type="button"
                          onClick={(e) => startRename(session, e)}
                          className="text-[#5b5950] hover:text-[#141413] p-1 rounded hover:bg-[#1a1a18]/8 transition cursor-pointer"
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
              })}
            </div>
          )}
        </div>

        {/* Footer User / Settings Pill */}
        <div className="p-2.5 border-t border-[#DCD4C2]/80 shrink-0">
          <button
            type="button"
            onClick={onOpenSettings}
            title="System Settings"
            className={`flex items-center gap-2.5 rounded-xl text-[13px] text-[#3d3a35] hover:bg-[#1a1a18]/6 hover:text-[#141413] transition-colors cursor-pointer ${
              isCollapsed ? 'size-9 justify-center mx-auto p-0' : 'w-full px-2.5 py-2'
            }`}
            id="open-settings-btn"
          >
            <div className="flex size-6 shrink-0 items-center justify-center rounded-full bg-[#141413] text-[#F5F4ED] text-[11px] font-medium">
              <Settings className="size-3.5" />
            </div>
            {!isCollapsed && (
              <div className="flex flex-col items-start min-w-0 flex-1">
                <span className="truncate font-medium text-[#141413] leading-tight">
                  Settings &amp; Model
                </span>
                <span className="truncate text-[11px] text-[#8a8780] leading-tight">
                  System prompt &amp; parameters
                </span>
              </div>
            )}
          </button>
        </div>
      </aside>
    </>
  );
}

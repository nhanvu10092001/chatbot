/**
 * @license
 * SPDX-License-Identifier: Apache-2.0
 */

import React, { useState, useEffect, useRef, useCallback, useMemo } from 'react';
import { Outlet } from 'react-router';
import Sidebar from './components/Sidebar';
import ChatArea, { extractArtifactsFromContent } from './components/ChatArea';
import SettingsModal, { SettingsTabId } from './components/SettingsModal';
import FileStorageModal from './components/FileStorageModal';
import LoginScreen from './components/LoginScreen';
import AdminDashboardModal from './components/AdminDashboardModal';
import ArtifactPanel from './components/ArtifactPanel';
import { SkillsModal } from './components/SkillsModal';
import { ProjectsModal } from './components/ProjectsModal';
import MemoryTasksModal from './components/MemoryTasksModal';
import { CommandPaletteModal } from './components/CommandPaletteModal';
import {
  ChatSession,
  Message,
  ModelConfig,
  ToolCallState,
  StorageFileItem,
  ChatAttachment,
  AuthSession,
  UpstreamModelItem,
  ToolCatalogItem,
  SkillItem,
  ResponseStyleItem,
  ProjectItem,
  ArtifactItem,
  ThreadFileItem,
} from './types';
import {
  getAccessToken,
  setAccessToken,
  clearAccessToken,
  refreshAccessToken,
  installAuthFetchInterceptor,
  withAuthUrl,
} from './authClient';
import {
  fetchWorkspaceCapabilities,
  fetchStorageFiles,
  uploadStorageFile,
  uploadChatAttachmentFile,
  deleteStorageFile,
  fetchChatThreads,
  upsertChatThread,
  deleteChatThread,
  generateChatTitle,
  fetchThreadFilesApi,
  attachFileToThreadApi,
  toggleThreadFileApi,
  removeThreadFileApi,
} from './api';
import {
  listSandboxFiles,
  downloadSandboxZip,
  SandboxFileItem,
} from './api/workspaceApi';
import { useThreadRoute, type ThreadsLoadStatus } from './routing/useThreadRoute';
import { mergeServerAndLocalThreads } from './routing/mergeThreads';

const APP_TITLE = 'Superpower Assistant';
const DEFAULT_SYSTEM_INSTRUCTION =
  'You are a professional, polite, and reliable AI assistant with access to a Unified File Storage & Multimodal RAG system. ' +
  'Provide clear, accurate, well-structured answers using Markdown format ' +
  'and write in natural English unless the user requests a different language.';

const DEFAULT_CONFIG: ModelConfig = {
  systemInstruction: DEFAULT_SYSTEM_INSTRUCTION,
  temperature: 0.7,
};

const API_BASE = '';

function getWsUrl(): string {
  const loc = window.location;
  const protocol = loc.protocol === 'https:' ? 'wss:' : 'ws:';
  return `${protocol}//${loc.host}/ws/chat`;
}

/**
 * Universal cryptographically-safe UUID generator.
 * Works seamlessly in both Secure Contexts (https, localhost) and Non-Secure Contexts (http over LAN IP)
 * where window.crypto.randomUUID is undefined.
 */
function safeRandomUUID(): string {
  if (typeof crypto !== 'undefined') {
    if (typeof crypto.randomUUID === 'function') {
      return crypto.randomUUID();
    }
    if (typeof crypto.getRandomValues === 'function') {
      const bytes = new Uint8Array(16);
      crypto.getRandomValues(bytes);
      bytes[6] = (bytes[6] & 0x0f) | 0x40; // RFC 4122 version 4
      bytes[8] = (bytes[8] & 0x3f) | 0x80; // RFC 4122 variant
      const hex = Array.from(bytes, (b) => b.toString(16).padStart(2, '0')).join('');
      return `${hex.slice(0, 8)}-${hex.slice(8, 12)}-${hex.slice(12, 16)}-${hex.slice(16, 20)}-${hex.slice(20)}`;
    }
  }
  return 'xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx'.replace(/[xy]/g, (c) => {
    const r = (Math.random() * 16) | 0;
    const v = c === 'x' ? r : (r & 0x3) | 0x8;
    return v.toString(16);
  });
}

export default function App() {
  // Authentication & Zero-Trust Session State
  const [authSession, setAuthSession] = useState<AuthSession | null>(null);
  const [isAuthChecking, setIsAuthChecking] = useState<boolean>(true);

  // Theme ('light' | 'dark')
  const [theme, setTheme] = useState<'light' | 'dark'>(() => {
    try {
      return localStorage.getItem('claude_theme') === 'dark' ? 'dark' : 'light';
    } catch {
      return 'light';
    }
  });

  useEffect(() => {
    const root = document.documentElement;
    if (theme === 'dark') {
      root.classList.add('dark');
    } else {
      root.classList.remove('dark');
    }
    try {
      localStorage.setItem('claude_theme', theme);
    } catch {
      // ignore
    }
  }, [theme]);

  const handleToggleTheme = () => {
    setTheme((prev) => (prev === 'light' ? 'dark' : 'light'));
  };

  // Sessions & Config
  // NOTE: the active thread is derived from the URL (`/threads/:threadId`) via
  // `useThreadRoute` below — there is intentionally no `activeSessionId` state.
  const [sessions, setSessions] = useState<ChatSession[]>([]);
  const [threadsStatus, setThreadsStatus] = useState<ThreadsLoadStatus>('idle');
  const [config, setConfig] = useState<ModelConfig>(DEFAULT_CONFIG);

  // Modals & Layout States
  const [isSettingsOpen, setIsSettingsOpen] = useState(false);
  const [settingsTab, setSettingsTab] = useState<SettingsTabId>('preferences');
  const [isAdminModalOpen, setIsAdminModalOpen] = useState(false);
  const [isSkillsModalOpen, setIsSkillsModalOpen] = useState(false);
  const [isProjectsModalOpen, setIsProjectsModalOpen] = useState(false);
  const [isMemoryTasksModalOpen, setIsMemoryTasksModalOpen] = useState(false);
  const [isCommandPaletteOpen, setIsCommandPaletteOpen] = useState(false);
  const [isMobileSidebarOpen, setIsMobileSidebarOpen] = useState(false);
  const [isSidebarCollapsed, setIsSidebarCollapsed] = useState<boolean>(() => {
    try {
      return localStorage.getItem('claude_sidebar_collapsed') === 'true';
    } catch {
      return false;
    }
  });
  const [streamingSessionIds, setStreamingSessionIds] = useState<Record<string, boolean>>({});

  // Claude Capabilities State
  const [models, setModels] = useState<UpstreamModelItem[]>([]);
  const [selectedModelId, setSelectedModelId] = useState<string>('');
  const [thinkingMode, setThinkingMode] = useState<boolean>(false);
  const [toolsCatalog, setToolsCatalog] = useState<ToolCatalogItem[]>([]);
  const [enabledTools, setEnabledTools] = useState<string[]>([]);
  const [skills, setSkills] = useState<SkillItem[]>([]);
  const [activeSkillIds, setActiveSkillIds] = useState<string[]>([]);
  const [styles, setStyles] = useState<ResponseStyleItem[]>([]);
  const [selectedStyle, setSelectedStyle] = useState<string>('normal');
  const [projects, setProjects] = useState<ProjectItem[]>([]);
  const [activeProjectId, setActiveProjectId] = useState<string | null>(null);

  // Split-Screen Claude Artifact State
  const [activeArtifact, setActiveArtifact] = useState<ArtifactItem | null>(null);
  const [sandboxFiles, setSandboxFiles] = useState<SandboxFileItem[]>([]);

  // Storage & RAG Files
  const [documents, setDocuments] = useState<StorageFileItem[]>([]);
  const [isUploading, setIsUploading] = useState(false);
  const [selectedFileIds, setSelectedFileIds] = useState<string[]>([]);
  const [isStorageModalOpen, setIsStorageModalOpen] = useState(false);
  const [inspectFileId, setInspectFileId] = useState<string | null>(null);

  // Thread-scoped Files
  const [threadFiles, setThreadFiles] = useState<ThreadFileItem[]>([]);
  const [isUploadingThreadFile, setIsUploadingThreadFile] = useState(false);

  // Floating Toast Notifications (BUG-008)
  const [toast, setToast] = useState<{ id: string; message: string; type: 'error' | 'success' | 'info' } | null>(null);
  const showToast = useCallback((message: string, type: 'error' | 'success' | 'info' = 'error') => {
    setToast({ id: safeRandomUUID(), message, type });
  }, []);

  useEffect(() => {
    if (!toast) return;
    const timer = setTimeout(() => setToast(null), 4000);
    return () => clearTimeout(timer);
  }, [toast]);

  // URL-bound active thread. Re-derive the id list only when ids actually change
  // (sessions is replaced on every streamed token).
  const sessionIdsKey = sessions.map((s) => s.id).join('\u0000');
  const sessionIds = useMemo(
    () => (sessionIdsKey ? sessionIdsKey.split('\u0000') : []),
    [sessionIdsKey]
  );
  const handleMissingThread = useCallback(() => {
    showToast('Không tìm thấy cuộc hội thoại hoặc bạn không có quyền truy cập.', 'info');
  }, [showToast]);
  const {
    activeSessionId,
    isResolvingThread,
    goToThread,
    goHome,
    markThreadDeleted,
  } = useThreadRoute({
    sessionIds,
    status: threadsStatus,
    onMissingThread: handleMissingThread,
  });
  const isStreaming = Boolean(activeSessionId && streamingSessionIds[activeSessionId]);

  const userSessionsStorageKey = useMemo(
    () => (authSession?.id ? `claude_chat_sessions_${authSession.id}` : 'claude_chat_sessions_guest'),
    [authSession?.id]
  );

  const wsRef = useRef<WebSocket | null>(null);
  const messageHandlerRef = useRef<((data: any) => void) | null>(null);
  const sessionHandlersRef = useRef<Map<string, (data: any) => void>>(new Map());
  const reconnectAttemptRef = useRef(0);
  const reconnectTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const activeSessionIdRef = useRef<string | null>(null);
  const authSessionRef = useRef(authSession);
  const userSessionsStorageKeyRef = useRef(userSessionsStorageKey);
  const isSendingMessageRef = useRef<boolean>(false);

  useEffect(() => {
    authSessionRef.current = authSession;
  }, [authSession]);

  useEffect(() => {
    userSessionsStorageKeyRef.current = userSessionsStorageKey;
  }, [userSessionsStorageKey]);

  useEffect(() => {
    activeSessionIdRef.current = activeSessionId;
  }, [activeSessionId]);

  // Global Cmd/Ctrl + K Shortcut for Command Palette
  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        setIsCommandPaletteOpen((v) => !v);
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, []);

  const handleToggleSidebarCollapse = () => {
    setIsSidebarCollapsed((prev) => {
      const next = !prev;
      try {
        localStorage.setItem('claude_sidebar_collapsed', String(next));
      } catch {
        // ignore
      }
      return next;
    });
  };

  // Fetch capabilities authorized for the workspace
  const fetchCapabilities = useCallback(async () => {
    try {
      const data = await fetchWorkspaceCapabilities(API_BASE);
      if (data) {
        if (Array.isArray(data.models) && data.models.length > 0) {
          setModels(data.models);
          const savedLastModel = localStorage.getItem('last_selected_model_id');
          setSelectedModelId((prev) => {
            if (prev && data.models.some((m: UpstreamModelItem) => m.id === prev)) {
              return prev;
            }
            if (savedLastModel && data.models.some((m: UpstreamModelItem) => m.id === savedLastModel)) {
              return savedLastModel;
            }
            if (data.default_model_id && data.models.some((m: UpstreamModelItem) => m.id === data.default_model_id)) {
              return data.default_model_id;
            }
            return data.models[0].id;
          });
        } else {
          setModels([]);
          setSelectedModelId('');
        }
        if (Array.isArray(data.tools)) {
          setToolsCatalog(data.tools);
          setEnabledTools((prev) => {
            if (prev.length === 0) {
              return data.tools.map((t: ToolCatalogItem) => t.name);
            }
            const currentNames = new Set(data.tools.map((t: ToolCatalogItem) => t.name));
            const prevSet = new Set(prev);
            const newlyAdded = data.tools
              .filter((t: ToolCatalogItem) => !prevSet.has(t.name) && t.default_enabled !== false)
              .map((t: ToolCatalogItem) => t.name);
            return [...prev.filter((name) => currentNames.has(name)), ...newlyAdded];
          });
        }
        if (Array.isArray(data.skills)) {
          setSkills(data.skills);
        }
        if (Array.isArray(data.styles)) {
          setStyles(data.styles);
        }
        if (Array.isArray(data.projects)) {
          setProjects(data.projects);
        }
      }
    } catch (e) {
      console.error('Error fetching capabilities:', e);
    }
  }, []);

  useEffect(() => {
    if (authSession) {
      fetchCapabilities();
    }
  }, [authSession, fetchCapabilities]);

  const handleLoginSuccess = useCallback(
    (sessionData: AuthSession, openAdmin = false) => {
      if (sessionData.access_token) {
        setAccessToken(sessionData.access_token);
      }
      setAuthSession(sessionData);
      if (sessionData.models && sessionData.models.length > 0) {
        setModels(sessionData.models);
        const savedLast = localStorage.getItem('last_selected_model_id');
        const chosen =
          (savedLast && sessionData.models.some((m) => m.id === savedLast) && savedLast) ||
          (sessionData.default_model && sessionData.models.some((m) => m.id === sessionData.default_model) && sessionData.default_model) ||
          sessionData.models[0].id;
        setSelectedModelId(chosen);
      } else {
        setModels([]);
        setSelectedModelId('');
      }
      fetchCapabilities();
      if (openAdmin && sessionData.role === 'admin') {
        setIsAdminModalOpen(true);
      }
    },
    [fetchCapabilities]
  );

  const forceExpireToLogin = useCallback(() => {
    clearAccessToken();
    setAuthSession(null);
    setSessions([]);
    // The URL is intentionally preserved: if the session merely expired, signing back in
    // returns the user to the same thread. Explicit logouts navigate home (see below).
    setDocuments([]);
    setSelectedFileIds([]);
    setProjects([]);
    setActiveProjectId(null);
    setActiveArtifact(null);
    setIsAdminModalOpen(false);
    setIsSettingsOpen(false);
    setIsStorageModalOpen(false);
    setIsSkillsModalOpen(false);
    setIsProjectsModalOpen(false);
    setIsMemoryTasksModalOpen(false);
    setIsCommandPaletteOpen(false);
    setStreamingSessionIds({});
    if (reconnectTimerRef.current) {
      clearTimeout(reconnectTimerRef.current);
      reconnectTimerRef.current = null;
    }
    if (wsRef.current) {
      wsRef.current.onclose = null;
      wsRef.current.close();
      wsRef.current = null;
    }
    try {
      localStorage.removeItem('claude_auth_session');
    } catch {
      // ignore
    }
  }, []);

  const handleLogout = useCallback(async () => {
    try {
      await fetch(`${API_BASE}/api/auth/logout`, {
        method: 'POST',
        credentials: 'include',
      });
    } catch {
      // ignore network error on logout
    }
    forceExpireToLogin();
    // Do not leave the previous user's thread id in the address bar / history entry.
    goHome({ replace: true });
  }, [forceExpireToLogin, goHome]);

  const handleLogoutAll = useCallback(() => {
    forceExpireToLogin();
    goHome({ replace: true });
  }, [forceExpireToLogin, goHome]);

  // Install Zero-Trust fetch interceptor and restore session via HttpOnly refresh cookie
  useEffect(() => {
    installAuthFetchInterceptor(
      API_BASE,
      (refreshed) => {
        setAuthSession(refreshed);
        if (refreshed.models && refreshed.models.length > 0) {
          setModels(refreshed.models);
        } else {
          setModels([]);
        }
      },
      () => {
        forceExpireToLogin();
      }
    );

    let cancelled = false;
    (async () => {
      setIsAuthChecking(true);
      const restored = await refreshAccessToken(API_BASE);
      if (!cancelled) {
        if (restored) {
          setAuthSession(restored);
          if (restored.models && restored.models.length > 0) {
            setModels(restored.models);
            const savedLast = localStorage.getItem('last_selected_model_id');
            const chosen =
              (savedLast && restored.models.some((m) => m.id === savedLast) && savedLast) ||
              (restored.default_model && restored.models.some((m) => m.id === restored.default_model) && restored.default_model) ||
              restored.models[0].id;
            setSelectedModelId(chosen);
          } else {
            setModels([]);
            setSelectedModelId('');
          }
        } else {
          forceExpireToLogin();
        }
        setIsAuthChecking(false);
      }
    })();

    return () => {
      cancelled = true;
    };
  }, [forceExpireToLogin]);

  // Verify browser cookie session on tab focus / visibility change
  useEffect(() => {
    if (!authSession) return;
    const verifyCookieSession = async () => {
      if (document.visibilityState === 'hidden') return;
      try {
        const res = await fetch(`${API_BASE}/api/auth/me`, {
          credentials: 'include',
        });
        if (res.status === 401) {
          forceExpireToLogin();
        }
      } catch {
        // ignore transient network errors
      }
    };
    window.addEventListener('focus', verifyCookieSession);
    document.addEventListener('visibilitychange', verifyCookieSession);
    return () => {
      window.removeEventListener('focus', verifyCookieSession);
      document.removeEventListener('visibilitychange', verifyCookieSession);
    };
  }, [authSession, forceExpireToLogin]);

  const connectWebSocket = useCallback(() => {
    // Guard: never connect without a valid access token
    if (!getAccessToken()) return;

    if (
      wsRef.current?.readyState === WebSocket.OPEN ||
      wsRef.current?.readyState === WebSocket.CONNECTING
    ) {
      return;
    }

    const ws = new WebSocket(getWsUrl());
    wsRef.current = ws;

    ws.onopen = () => {
      reconnectAttemptRef.current = 0;
      // Send auth handshake as first message, NOT in URL
      const token = getAccessToken();
      if (token) {
        ws.send(JSON.stringify({ type: 'auth', token }));
      }
    };

    ws.onmessage = (event) => {
      try {
        const data = JSON.parse(event.data);
        // Handle asynchronous AI title_generated events globally
        if (data.type === 'title_generated' && data.session_id && data.title) {
          setSessions((prev) => {
            const next = prev.map((s) =>
              s.id === data.session_id ? { ...s, title: data.title } : s
            );
            localStorage.setItem(userSessionsStorageKeyRef.current, JSON.stringify(next));
            return next;
          });
          return;
        }
        const targetHandler =
          (data.session_id && sessionHandlersRef.current.get(data.session_id)) ||
          messageHandlerRef.current;
        targetHandler?.(data);
      } catch (e) {
        console.error('Failed to parse WebSocket message:', e);
      }
    };

    ws.onclose = (event) => {
      wsRef.current = null;
      setStreamingSessionIds((prevStreaming) => {
        const activeIds = Object.keys(prevStreaming).filter((k) => prevStreaming[k]);
        if (activeIds.length > 0) {
          setSessions((prev) => {
            const next = prev.map((s) => {
              if (prevStreaming[s.id] || s.id === activeSessionIdRef.current) {
                const msgs = [...s.messages];
                if (msgs.length > 0 && msgs[msgs.length - 1].role === 'model') {
                  const last = msgs[msgs.length - 1];
                  const updatedToolCalls = last.toolCalls ? { ...last.toolCalls } : undefined;
                  if (updatedToolCalls) {
                    for (const k of Object.keys(updatedToolCalls)) {
                      const idx = Number(k);
                      if (updatedToolCalls[idx].status !== 'completed') {
                        updatedToolCalls[idx].status = 'error';
                      }
                    }
                  }
                  msgs[msgs.length - 1] = {
                    ...last,
                    error: true,
                    errorMessage:
                      'Mất kết nối với máy chủ. Vui lòng kiểm tra lại kết nối và thử lại.',
                    content:
                      last.content ||
                      'Mất kết nối với máy chủ trong quá trình xử lý. Vui lòng bấm Thử lại.',
                    toolCalls: updatedToolCalls,
                  };
                }
                return { ...s, messages: msgs };
              }
              return s;
            });
            localStorage.setItem(userSessionsStorageKeyRef.current, JSON.stringify(next));
            return next;
          });
        }
        return {};
      });
      sessionHandlersRef.current.clear();
      messageHandlerRef.current = null;

      if (!event.wasClean) {
        const delay = Math.min(1000 * Math.pow(2, reconnectAttemptRef.current), 30000);
        reconnectAttemptRef.current++;
        reconnectTimerRef.current = setTimeout(() => {
          if (authSessionRef.current) connectWebSocket();
        }, delay);
      }
    };

    ws.onerror = () => {
      setStreamingSessionIds({});
      sessionHandlersRef.current.clear();
      messageHandlerRef.current = null;
      ws.close();
    };
  }, []);

  useEffect(() => {
    if (!authSession) return;
    connectWebSocket();
    return () => {
      if (reconnectTimerRef.current) {
        clearTimeout(reconnectTimerRef.current);
      }
      if (wsRef.current) {
        wsRef.current.onclose = null;
        wsRef.current.close();
      }
    };
  }, [authSession, connectWebSocket]);

  const fetchDocuments = useCallback(async () => {
    if (!authSession) return;
    try {
      const data = await fetchStorageFiles(API_BASE);
      setDocuments(data);
    } catch (e) {
      console.error('Error fetching storage files', e);
    }
  }, [authSession]);

  useEffect(() => {
    if (!authSession) return;
    fetchDocuments();
    const interval = setInterval(() => {
      if (typeof document !== 'undefined' && !document.hidden) {
        fetchDocuments();
      }
    }, 15000);
    return () => clearInterval(interval);
  }, [authSession, fetchDocuments]);

  // Fetch thread-scoped files when active session changes
  const fetchThreadFiles = useCallback(async (threadId: string) => {
    try {
      const items = await fetchThreadFilesApi(API_BASE, threadId);
      setThreadFiles(items);
    } catch {
      setThreadFiles([]);
    }
  }, []);

  useEffect(() => {
    if (!authSession || !activeSessionId) {
      setThreadFiles([]);
      return;
    }
    fetchThreadFiles(activeSessionId);
  }, [authSession, activeSessionId, fetchThreadFiles]);

  // Fetch sandbox files (artifacts) when active session changes or agent creates files
  const fetchSandboxFiles = useCallback(async (threadId?: string) => {
    try {
      const items = await listSandboxFiles(API_BASE, threadId);
      setSandboxFiles(items);
    } catch {
      setSandboxFiles([]);
    }
  }, []);

  useEffect(() => {
    if (!authSession) {
      setSandboxFiles([]);
      return;
    }
    fetchSandboxFiles(activeSessionId || undefined);
  }, [authSession, activeSessionId, fetchSandboxFiles]);

  // Fast-poll thread files while any thread file is queued or processing
  useEffect(() => {
    if (!authSession || !activeSessionId) return;
    const hasPending = threadFiles.some(
      (f) => f.status === 'queued' || f.status === 'pending' || f.status === 'processing'
    );
    if (!hasPending) return;
    const timer = setInterval(() => {
      if (typeof document !== 'undefined' && !document.hidden) {
        fetchThreadFiles(activeSessionId);
      }
    }, 3500);
    return () => clearInterval(timer);
  }, [authSession, activeSessionId, threadFiles, fetchThreadFiles]);

  const handleToggleThreadFile = useCallback(
    async (fileId: string, isActive: boolean) => {
      const tid = activeSessionIdRef.current;
      if (!tid) return;
      // Optimistic update
      setThreadFiles((prev) =>
        prev.map((f) => (f.file_id === fileId ? { ...f, is_active: isActive } : f))
      );
      try {
        await toggleThreadFileApi(API_BASE, tid, fileId, isActive);
      } catch (err: any) {
        console.error('Failed to toggle thread file:', err);
        showToast(err?.message || 'Không thể cập nhật trạng thái tệp trong thread.', 'error');
        fetchThreadFiles(tid);
      }
    },
    [fetchThreadFiles, showToast]
  );

  const handleRemoveThreadFile = useCallback(
    async (fileId: string) => {
      const tid = activeSessionIdRef.current;
      if (!tid) return;
      setThreadFiles((prev) => prev.filter((f) => f.file_id !== fileId));
      try {
        await removeThreadFileApi(API_BASE, tid, fileId);
      } catch (err: any) {
        console.error('Failed to remove thread file:', err);
        showToast(err?.message || 'Không thể xoá tệp khỏi thread.', 'error');
        fetchThreadFiles(tid);
      }
    },
    [fetchThreadFiles, showToast]
  );

  const handleToggleSelectFile = (id: string) => {
    setSelectedFileIds((prev) =>
      prev.includes(id) ? prev.filter((item) => item !== id) : [...prev, id]
    );
  };

  const handleOpenStorageModal = (fileId?: string) => {
    if (fileId) {
      setInspectFileId(fileId);
    }
    setIsStorageModalOpen(true);
  };

  const handleUploadFile = async (filesInput: File | FileList | File[]) => {
    const fileArray: File[] =
      filesInput instanceof File
        ? [filesInput]
        : Array.from(filesInput as FileList | File[]);
    if (fileArray.length === 0) return;

    setIsUploading(true);
    const newlyUploadedIds: string[] = [];
    try {
      for (const file of fileArray) {
        const res = await uploadStorageFile(API_BASE, file);
        if (!res.ok) {
          const err = await res.json().catch(() => ({}));
          showToast(`Upload failed for "${file.name}": ${err.detail || 'Unknown error'}`, 'error');
        } else {
          const data = await res.json().catch(() => ({}));
          const uploadedId = data?.document?.id;
          if (uploadedId) {
            newlyUploadedIds.push(String(uploadedId));
          }
        }
      }
      await fetchDocuments();
      if (newlyUploadedIds.length > 0) {
        setSelectedFileIds((prev) => {
          const merged = [...prev];
          for (const id of newlyUploadedIds) {
            if (!merged.includes(id)) {
              merged.push(id);
            }
          }
          return merged;
        });
      }
    } catch (e) {
      console.error('Error uploading file:', e);
      showToast('Connection error when uploading file!', 'error');
    } finally {
      setIsUploading(false);
    }
  };

  const ensureActiveThreadSession = (): ChatSession => {
    // While a deep-linked thread is still loading, never create a new thread in its place.
    if (isResolvingThread) {
      throw new Error('Đang tải cuộc hội thoại, vui lòng thử lại sau giây lát.');
    }
    const existing = sessions.find((s) => s.id === activeSessionIdRef.current);
    if (existing) return existing;
    return createAndOpenSession();
  };

  const handleUploadChatImage = async (file: File): Promise<ChatAttachment | null> => {
    try {
      const targetSession = ensureActiveThreadSession();
      await syncThreadToBackend(targetSession);
      const attachment = await uploadChatAttachmentFile(
        API_BASE,
        file,
        undefined,
        targetSession.id
      );
      await fetchThreadFiles(targetSession.id);
      return attachment;
    } catch (e: any) {
      console.error('Error uploading chat attachment:', e);
      showToast(e?.message || 'Lỗi khi tải tệp lên thread!', 'error');
      return null;
    }
  };

  const handleUploadThreadFile = async (files: FileList | File[]) => {
    const fileArr = Array.from(files);
    if (fileArr.length === 0) return;
    setIsUploadingThreadFile(true);
    try {
      const targetSession = ensureActiveThreadSession();
      await syncThreadToBackend(targetSession);
      for (const file of fileArr) {
        try {
          await uploadChatAttachmentFile(API_BASE, file, undefined, targetSession.id);
        } catch (err: any) {
          console.error('Failed to upload thread file:', err);
          showToast(err?.message || `Không thể tải "${file.name}" vào thread.`, 'error');
          break;
        }
      }
      await fetchThreadFiles(targetSession.id);
    } catch (err: any) {
      console.error('Failed to upload thread files:', err);
      showToast(err?.message || 'Không thể tải tệp vào thread.', 'error');
    } finally {
      setIsUploadingThreadFile(false);
    }
  };

  const handlePinGlobalFileToThread = async (fileId: string) => {
    try {
      const targetSession = ensureActiveThreadSession();
      await syncThreadToBackend(targetSession);
      await attachFileToThreadApi(API_BASE, targetSession.id, fileId);
      await fetchThreadFiles(targetSession.id);
      showToast('Đã gắn tệp Global vào cuộc hội thoại này.', 'success');
    } catch (err: any) {
      console.error('Failed to pin global file to thread:', err);
      showToast(err?.message || 'Không thể gắn tệp vào thread.', 'error');
    }
  };

  const syncThreadToBackend = useCallback(
    async (session: ChatSession) => {
      if (!authSession) return;
      await upsertChatThread(API_BASE, session, {
        modelId: selectedModelId,
        systemInstruction: config.systemInstruction,
        temperature: config.temperature,
      });
    },
    [authSession, selectedModelId, config.systemInstruction, config.temperature]
  );

  useEffect(() => {
    const savedConfig = localStorage.getItem('chat_config') || localStorage.getItem('openai_chat_config');
    if (savedConfig) {
      try {
        setConfig(JSON.parse(savedConfig));
      } catch {
        // ignore
      }
    }
  }, []);

  // Load the user's threads once per signed-in user.
  // Keyed on the user id (NOT the authSession object): the auth interceptor replaces the
  // object on every token refresh, which previously reloaded the list and reset the
  // selected thread every ~15 minutes.
  const authUserId = authSession?.id ?? null;
  const modelsRef = useRef(models);
  useEffect(() => {
    modelsRef.current = models;
  }, [models]);

  useEffect(() => {
    if (!authUserId) {
      setSessions([]);
      setThreadsStatus('idle');
      return;
    }

    let cancelled = false;
    setThreadsStatus('loading');

    (async () => {
      let serverThreads: Awaited<ReturnType<typeof fetchChatThreads>> = null;
      try {
        serverThreads = await fetchChatThreads(API_BASE);
      } catch {
        serverThreads = null; // fall back to the user-scoped local cache
      }
      if (cancelled) return;

      let cached: ChatSession[] = [];
      try {
        const raw = localStorage.getItem(userSessionsStorageKey);
        const parsed = raw ? JSON.parse(raw) : [];
        cached = Array.isArray(parsed) ? parsed.filter((s) => s && typeof s.id === 'string') : [];
      } catch {
        cached = [];
      }

      setSessions((prev) => {
        // In-memory sessions (e.g. a thread created while loading) win over the cache.
        const prevIds = new Set(prev.map((s) => s.id));
        const local = [...prev, ...cached.filter((s) => !prevIds.has(s.id))];
        const merged = mergeServerAndLocalThreads(serverThreads, local, {
          modelId: modelsRef.current[0]?.id || '',
          systemInstruction: DEFAULT_SYSTEM_INSTRUCTION,
          temperature: 0.7,
        });
        try {
          localStorage.setItem(userSessionsStorageKey, JSON.stringify(merged));
        } catch {
          // ignore quota errors
        }
        return merged;
      });
      setThreadsStatus('ready');
    })();

    return () => {
      cancelled = true;
    };
  }, [authUserId, userSessionsStorageKey]);

  const saveSessionsToLocal = (newSessions: ChatSession[], changedSession?: ChatSession) => {
    setSessions(newSessions);
    try {
      localStorage.setItem(userSessionsStorageKey, JSON.stringify(newSessions));
    } catch {
      // ignore
    }
    if (changedSession) {
      syncThreadToBackend(changedSession);
    }
  };

  const handleSaveConfig = (newConfig: ModelConfig) => {
    setConfig(newConfig);
    localStorage.setItem('chat_config', JSON.stringify(newConfig));
  };

  /** User-initiated thread switch (Sidebar, Command Palette). Pushes a history entry. */
  const handleSelectSession = (id: string) => {
    goToThread(id);
  };

  // Latest sessions for effects that must NOT re-run on every streamed token.
  const sessionsRef = useRef(sessions);
  useEffect(() => {
    sessionsRef.current = sessions;
  }, [sessions]);

  // Entering a thread — by click, Back/Forward, deep link or reload — restores that
  // thread's per-thread preferences and closes the previous thread's artifact panel.
  // Depends ONLY on the id on purpose (sessions changes constantly while streaming).
  useEffect(() => {
    if (!activeSessionId) return;
    setActiveArtifact(null);
    const target = sessionsRef.current.find((s) => s.id === activeSessionId);
    if (!target) return;

    if (typeof target.thinkingMode === 'boolean') {
      setThinkingMode(target.thinkingMode);
    }
    const availableModels = modelsRef.current;
    const isKnownModel =
      Boolean(target.modelId) &&
      (availableModels.length === 0 || availableModels.some((m) => m.id === target.modelId));
    if (target.modelId && isKnownModel) {
      setSelectedModelId(target.modelId);
      try {
        localStorage.setItem('last_selected_model_id', target.modelId);
      } catch {
        // ignore
      }
    } else {
      setSelectedModelId((prev) => {
        if (prev) return prev;
        try {
          const saved = localStorage.getItem('last_selected_model_id');
          if (saved) return saved;
        } catch {
          // ignore
        }
        return availableModels.length > 0 ? availableModels[0].id : prev;
      });
    }
    if (target.responseStyle) {
      setSelectedStyle(target.responseStyle);
    }
    if (target.activeSkillIds) {
      setActiveSkillIds(target.activeSkillIds);
    }
  }, [activeSessionId]);

  // Browser tab / history entry title.
  const activeSessionTitle = sessions.find((s) => s.id === activeSessionId)?.title;
  useEffect(() => {
    document.title = activeSessionTitle ? `${activeSessionTitle} · ${APP_TITLE}` : APP_TITLE;
  }, [activeSessionTitle]);

  const handleSelectModel = useCallback(
    (modelId: string) => {
      const clean = modelId.trim();
      if (!clean) return;
      setSelectedModelId(clean);
      try {
        localStorage.setItem('last_selected_model_id', clean);
      } catch {
        // ignore
      }
      if (activeSessionId) {
        setSessions((prevSessions) => {
          let updatedSession: ChatSession | undefined;
          const nextSessions = prevSessions.map((s) => {
            if (s.id === activeSessionId) {
              updatedSession = { ...s, modelId: clean };
              return updatedSession;
            }
            return s;
          });
          try {
            localStorage.setItem(userSessionsStorageKey, JSON.stringify(nextSessions));
          } catch {
            // ignore
          }
          if (updatedSession) {
            syncThreadToBackend(updatedSession);
          }
          return nextSessions;
        });
      }
    },
    [activeSessionId, userSessionsStorageKey, syncThreadToBackend]
  );

  const handleToggleThinkingMode = () => {
    setThinkingMode((prev) => {
      const next = !prev;
      if (activeSessionId) {
        setSessions((prevSessions) => {
          let updatedSession: ChatSession | undefined;
          const nextSessions = prevSessions.map((s) => {
            if (s.id === activeSessionId) {
              updatedSession = { ...s, thinkingMode: next };
              return updatedSession;
            }
            return s;
          });
          try {
            localStorage.setItem(userSessionsStorageKey, JSON.stringify(nextSessions));
          } catch {
            // ignore
          }
          if (updatedSession) {
            syncThreadToBackend(updatedSession);
          }
          return nextSessions;
        });
      }
      return next;
    });
  };

  /** Build a new, empty thread carrying the current composer preferences. */
  const buildNewSession = (): ChatSession => {
    const fallbackModel =
      selectedModelId ||
      localStorage.getItem('last_selected_model_id') ||
      (models.length > 0 ? models[0].id : '');
    return {
      id: safeRandomUUID(),
      title: 'New Conversation',
      messages: [],
      systemInstruction: config.systemInstruction,
      temperature: config.temperature,
      createdAt: Date.now(),
      projectId: activeProjectId || undefined,
      modelId: fallbackModel,
      responseStyle: selectedStyle,
      thinkingMode,
      activeSkillIds,
    };
  };

  /**
   * Eagerly create + persist a thread and open it. Only used when something must be
   * attached to a thread before the first message (thread file upload / pin).
   * Order matters: sessions are updated BEFORE navigating so the new id is already known
   * when the URL changes (never flagged as "missing").
   */
  const createAndOpenSession = (): ChatSession => {
    const newSession = buildNewSession();
    saveSessionsToLocal([newSession, ...sessions], newSession);
    setActiveArtifact(null);
    goToThread(newSession.id);
    return newSession;
  };

  /** "New chat": go to `/` (empty composer). The thread is created on first send. */
  const handleNewSession = () => {
    setActiveArtifact(null);
    goHome();
  };

  const handleDeleteSession = (id: string) => {
    markThreadDeleted(id);
    const updatedSessions = sessions.filter((s) => s.id !== id);
    saveSessionsToLocal(updatedSessions);
    deleteChatThread(API_BASE, id);

    if (activeSessionId === id) {
      // `replace` so Back does not lead to the deleted thread.
      goHome({ replace: true });
    }
  };

  const handleRenameSession = (id: string, newTitle: string) => {
    let target: ChatSession | undefined;
    const updatedSessions = sessions.map((s) => {
      if (s.id === id) {
        target = { ...s, title: newTitle };
        return target;
      }
      return s;
    });
    saveSessionsToLocal(updatedSessions, target);
  };

  const handleToggleStarSession = (id: string) => {
    let target: ChatSession | undefined;
    const updatedSessions = sessions.map((s) => {
      if (s.id === id) {
        target = { ...s, starred: !s.starred };
        return target;
      }
      return s;
    });
    saveSessionsToLocal(updatedSessions, target);
  };

  const handleForkSession = (upToMessageId?: string) => {
    const currentSession = sessions.find((s) => s.id === activeSessionId);
    if (!currentSession) return;

    let messagesToCopy = currentSession.messages;
    if (upToMessageId) {
      const idx = currentSession.messages.findIndex((m) => m.id === upToMessageId);
      if (idx !== -1) {
        messagesToCopy = currentSession.messages.slice(0, idx + 1);
      }
    }

    const forked: ChatSession = {
      ...currentSession,
      id: safeRandomUUID(),
      title: `${currentSession.title} (Fork)`,
      messages: messagesToCopy.map((m) => ({ ...m, id: safeRandomUUID() })),
      createdAt: Date.now(),
    };

    const updated = [forked, ...sessions];
    // Persist the fork server-side too, otherwise its link is dead on other devices.
    saveSessionsToLocal(updated, forked);
    goToThread(forked.id);
  };

  const handleRegenerateTitle = async () => {
    const currentSession = sessions.find((s) => s.id === activeSessionId);
    if (!currentSession || currentSession.messages.length === 0) return;

    try {
      const title = await generateChatTitle(
        API_BASE,
        currentSession.messages.map((m) => ({
          role: m.role,
          content: m.content,
        })),
        selectedModelId
      );
      if (title) {
        handleRenameSession(currentSession.id, title);
      }
    } catch (e) {
      console.error('Failed to regenerate title:', e);
    }
  };

  const handleToggleSkill = (skillId: string) => {
    setActiveSkillIds((prev) =>
      prev.includes(skillId) ? prev.filter((id) => id !== skillId) : [...prev, skillId]
    );
  };

  const handleSelectProject = (projectId: string | null) => {
    setActiveProjectId(projectId);
    if (projectId) {
      const proj = projects.find((p) => p.id === projectId);
      if (proj && proj.file_ids && proj.file_ids.length > 0) {
        setSelectedFileIds(proj.file_ids);
      }
    }
  };

  const clearSessionStreaming = useCallback((sid: string) => {
    setStreamingSessionIds((prev) => {
      if (!prev[sid]) return prev;
      const next = { ...prev };
      delete next[sid];
      return next;
    });
    sessionHandlersRef.current.delete(sid);
    if (activeSessionIdRef.current === sid) {
      messageHandlerRef.current = null;
    }
  }, []);

  const handleSendMessage = async (
    text: string,
    attachments?: ChatAttachment[],
    scopedIds?: string[]
  ) => {
    // Synchronous mutex guard against rapid double-invocation (e.g. Enter + click, IME composition end)
    if (isSendingMessageRef.current) return;
    // The URL points at a thread that is still loading: sending now would silently start a
    // brand-new thread instead of continuing the linked one.
    if (isResolvingThread) {
      showToast('Đang tải cuộc hội thoại, vui lòng thử lại sau giây lát.', 'info');
      return;
    }
    isSendingMessageRef.current = true;

    try {
      if (!authSession?.has_llm_configured) {
        setSettingsTab('provider');
        setIsSettingsOpen(true);
        showToast('Bạn chưa cấu hình Nhà cung cấp AI (LLM Provider). Vui lòng chọn Provider, nhập API Key và chọn Model trước khi bắt đầu trò chuyện.', 'error');
        return;
      }

    try {
      const authCheck = await fetch(`${API_BASE}/api/auth/me`, {
        credentials: 'include',
      });
      if (authCheck.status === 401) {
        forceExpireToLogin();
        return;
      }
    } catch {
      // allow fallback if network check is transiently unreachable
    }

    let currentSession = sessions.find((s) => s.id === activeSessionId);
    if (currentSession && streamingSessionIds[currentSession.id]) return;

    let sessionToUse: ChatSession;
    let sessionsListToMap = sessions;
    let isNewThread = false;

    if (!currentSession) {
      sessionToUse = buildNewSession();
      sessionsListToMap = [sessionToUse, ...sessions];
      isNewThread = true;
    } else {
      sessionToUse = currentSession;
    }

    const activeScopedIds =
      scopedIds ?? (selectedFileIds.length > 0 ? selectedFileIds : undefined);

    const userMessage: Message = {
      id: safeRandomUUID(),
      role: 'user',
      content: text,
      timestamp: Date.now(),
      status: 'sending',
      ...(attachments && attachments.length > 0 ? { attachments } : {}),
      ...(activeScopedIds && activeScopedIds.length > 0
        ? { selectedFileIds: activeScopedIds }
        : {}),
    };

    const isFirstMessage = sessionToUse.messages.length === 0;
    const originalTitle = sessionToUse.title;
    const newTitle = isFirstMessage
      ? text.length > 50
        ? text.substring(0, 50).trim()
        : text.trim()
      : originalTitle;

    const updatedMessages = [...sessionToUse.messages, userMessage];

    const assistantMessageId = safeRandomUUID();
    const assistantPlaceholderMessage: Message = {
      id: assistantMessageId,
      role: 'model',
      content: '',
      timestamp: Date.now(),
      modelUsed: selectedModelId,
    };

    const initialSessionsState = sessionsListToMap.map((s) => {
      if (s.id === sessionToUse.id) {
        return {
          ...s,
          title: newTitle,
          messages: [...updatedMessages, assistantPlaceholderMessage],
        };
      }
      return s;
    });

    saveSessionsToLocal(initialSessionsState);
    setStreamingSessionIds((prev) => ({ ...prev, [sessionToUse.id]: true }));
    if (isNewThread) {
      // After the sessions update, so the id is already known when the URL changes.
      goToThread(sessionToUse.id);
    }

    if (!wsRef.current || wsRef.current.readyState !== WebSocket.OPEN) {
      connectWebSocket();
      await new Promise<void>((resolve, reject) => {
        const checkInterval = setInterval(() => {
          if (wsRef.current?.readyState === WebSocket.OPEN) {
            clearInterval(checkInterval);
            resolve();
          }
        }, 100);
        setTimeout(() => {
          clearInterval(checkInterval);
          reject(new Error('WebSocket connection timeout'));
        }, 5000);
      }).catch((err) => {
        clearSessionStreaming(sessionToUse.id);
        setSessions((prev) => {
          const next = prev.map((s) => {
            if (s.id === sessionToUse.id) {
              return {
                ...s,
                messages: s.messages.map((m) =>
                  m.id === assistantMessageId
                    ? { ...m, content: err.message || 'Connection failed.', error: true }
                    : m
                ),
              };
            }
            return s;
          });
          localStorage.setItem(userSessionsStorageKey, JSON.stringify(next));
          return next;
        });
        return;
      });
    }

    setSessions((prevSessions) => {
      const next = prevSessions.map((s) => {
        if (s.id === sessionToUse.id) {
          return {
            ...s,
            messages: s.messages.map((m) =>
              m.id === userMessage.id ? { ...m, status: 'sent' as const } : m
            ),
          };
        }
        return s;
      });
      localStorage.setItem(userSessionsStorageKeyRef.current, JSON.stringify(next));
      return next;
    });

    let accumulatedText = '';
    let accumulatedThinking = '';
    let accumulatedCitations: import('./types').Citation[] = [];
    let executedModelUsed = selectedModelId;
    const currentToolCalls: Record<number, ToolCallState> = {};
    const currentSteps: import('./types').AgentStep[] = [];

    const updateSessionMessages = () => {
      const toolCallsSnapshot =
        Object.keys(currentToolCalls).length > 0 ? { ...currentToolCalls } : undefined;
      const stepsSnapshot =
        currentSteps.length > 0 ? [...currentSteps] : undefined;

      setSessions((prevSessions) => {
        const next = prevSessions.map((s) => {
          if (s.id === sessionToUse.id) {
            return {
              ...s,
              messages: s.messages.map((m) => {
                if (m.id === assistantMessageId) {
                  return {
                    ...m,
                    content: accumulatedText,
                    modelUsed: executedModelUsed || m.modelUsed || selectedModelId,
                    ...(accumulatedThinking ? { thinking: accumulatedThinking } : {}),
                    ...(toolCallsSnapshot ? { toolCalls: toolCallsSnapshot } : {}),
                    ...(stepsSnapshot ? { agentSteps: stepsSnapshot } : {}),
                    ...(accumulatedCitations.length > 0
                      ? { citations: [...accumulatedCitations] }
                      : {}),
                  };
                }
                if (
                  m.id === userMessage.id &&
                  m.status !== 'delivered' &&
                  m.status !== 'read'
                ) {
                  return { ...m, status: 'delivered' as const };
                }
                return m;
              }),
            };
          }
          return s;
        });
        localStorage.setItem(userSessionsStorageKey, JSON.stringify(next));
        return next;
      });
    };

    const finalizeStream = () => {
      if (Object.keys(currentToolCalls).length > 0) {
        for (const k of Object.keys(currentToolCalls)) {
          const idx = Number(k);
          if (currentToolCalls[idx] && currentToolCalls[idx].status !== 'completed') {
            currentToolCalls[idx].status = 'completed';
          }
        }
      }

      for (const step of currentSteps) {
        if (step.type === 'thinking' && step.status === 'streaming') {
          step.status = 'completed';
          step.endTime = Date.now();
        } else if (step.type === 'tool_call' && step.status !== 'completed' && step.status !== 'error') {
          step.status = 'completed';
          step.toolCall.status = 'completed';
        }
      }

      const finalToolCallsSnapshot =
        Object.keys(currentToolCalls).length > 0 ? { ...currentToolCalls } : undefined;
      const finalStepsSnapshot =
        currentSteps.length > 0 ? [...currentSteps] : undefined;

      // Auto-open Claude Artifact or Sandbox file created in this turn
      const { artifacts } = extractArtifactsFromContent(accumulatedText);
      if (artifacts.length > 0) {
        setActiveArtifact(artifacts[artifacts.length - 1]);
      } else if (finalToolCallsSnapshot) {
        const fileToolCall = Object.values(finalToolCallsSnapshot).reverse().find(
          (tc) => (tc.name === 'write_file' || tc.name === 'edit_file') && tc.status === 'completed'
        );
        if (fileToolCall && fileToolCall.input && typeof fileToolCall.input === 'object') {
          const fp = (fileToolCall.input as any).file_path || (fileToolCall.input as any).filename;
          if (fp && typeof fp === 'string') {
            const cleanPath = fp.replace(/^[./\\]+/, '');
            const filename = cleanPath.split('/').pop() || cleanPath;
            const ext = filename.includes('.') ? filename.split('.').pop()?.toLowerCase() || '' : '';
            let artType = 'code';
            if (ext === 'md' || ext === 'markdown') artType = 'markdown';
            else if (ext === 'html' || ext === 'htm') artType = 'html';
            else if (ext === 'svg') artType = 'svg';
            else if (ext === 'mmd' || ext === 'mermaid') artType = 'mermaid';

            const fileContent = typeof (fileToolCall.input as any).content === 'string' ? (fileToolCall.input as any).content : '';
            setActiveArtifact({
              id: `sandbox-${cleanPath}`,
              title: filename,
              type: artType,
              language: ext,
              content: fileContent,
              filePath: cleanPath,
              source: 'sandbox',
              size: fileContent ? fileContent.length : undefined,
            });
          }
        }
      }

      // Refresh live sandbox files list
      fetchSandboxFiles(sessionToUse.id);

      setSessions((prevSessions) => {
        let completedSession: ChatSession | undefined;
        const next = prevSessions.map((s) => {
          if (s.id === sessionToUse.id) {
            completedSession = {
              ...s,
              messages: s.messages.map((m) => {
                if (m.id === userMessage.id) {
                  return { ...m, status: 'read' as const };
                }
                if (m.id === assistantMessageId) {
                  return {
                    ...m,
                    content: accumulatedText,
                    modelUsed: executedModelUsed || m.modelUsed || selectedModelId,
                    ...(accumulatedThinking ? { thinking: accumulatedThinking } : {}),
                    ...(finalToolCallsSnapshot ? { toolCalls: finalToolCallsSnapshot } : {}),
                    ...(finalStepsSnapshot ? { agentSteps: finalStepsSnapshot } : {}),
                    ...(accumulatedCitations.length > 0
                      ? { citations: [...accumulatedCitations] }
                      : {}),
                  };
                }
                return m;
              }),
            };
            return completedSession;
          }
          return s;
        });
        try {
          localStorage.setItem(userSessionsStorageKey, JSON.stringify(next));
        } catch {
          // ignore
        }
        if (completedSession) {
          syncThreadToBackend(completedSession);
        }
        return next;
      });

      clearSessionStreaming(sessionToUse.id);
    };

    const handleSessionEvent = (parsed: any) => {
      if (parsed.error && parsed.type !== 'error') {
        setSessions((prev) => {
          const next = prev.map((s) => {
            if (s.id === sessionToUse.id) {
              return {
                ...s,
                messages: s.messages.map((m) =>
                  m.id === assistantMessageId
                    ? { ...m, content: parsed.error, error: true }
                    : m
                ),
              };
            }
            return s;
          });
          localStorage.setItem(userSessionsStorageKey, JSON.stringify(next));
          return next;
        });
        clearSessionStreaming(sessionToUse.id);
        return;
      }

      const msgType = parsed.type;

      if (msgType === 'text_delta') {
        const lastStep = currentSteps[currentSteps.length - 1];
        if (lastStep && lastStep.type === 'thinking' && lastStep.status === 'streaming') {
          lastStep.status = 'completed';
          lastStep.endTime = Date.now();
        }
        const chunkText = parsed.content || parsed.text || '';
        accumulatedText += chunkText;
        updateSessionMessages();
      } else if (msgType === 'citations') {
        if (Array.isArray(parsed.citations)) {
          const seen = new Set(
            accumulatedCitations.map((c) => `${c.id}-${c.chunk_id}-${c.filename}`)
          );
          const uniqueNew = parsed.citations.filter(
            (c: any) => !seen.has(`${c.id}-${c.chunk_id}-${c.filename}`)
          );
          accumulatedCitations = [...accumulatedCitations, ...uniqueNew];
          updateSessionMessages();
        }
      } else if (msgType === 'thinking_delta') {
        const chunkThinking = parsed.content || '';
        accumulatedThinking += chunkThinking;

        const lastStep = currentSteps[currentSteps.length - 1];
        if (lastStep && lastStep.type === 'thinking' && lastStep.status === 'streaming') {
          lastStep.content += chunkThinking;
        } else {
          if (lastStep && lastStep.type === 'thinking' && lastStep.status === 'streaming') {
            lastStep.status = 'completed';
            lastStep.endTime = Date.now();
          }
          currentSteps.push({
            id: `step-thinking-${Date.now()}-${currentSteps.length}`,
            type: 'thinking',
            content: chunkThinking,
            status: 'streaming',
            startTime: Date.now(),
          });
        }
        updateSessionMessages();
      } else if (msgType === 'tool_call_delta') {
        const lastStep = currentSteps[currentSteps.length - 1];
        if (lastStep && lastStep.type === 'thinking' && lastStep.status === 'streaming') {
          lastStep.status = 'completed';
          lastStep.endTime = Date.now();
        }

        const index = parsed.index ?? 0;
        const existing = currentToolCalls[index] || { args: '', status: 'calling' };
        currentToolCalls[index] = {
          ...existing,
          id: parsed.id || existing.id,
          name: parsed.name || existing.name,
          args: existing.args + (parsed.args || ''),
          status: existing.status === 'completed' ? 'completed' : 'calling',
        };

        let toolStep = currentSteps.find(
          (s): s is import('./types').ToolCallStep =>
            s.type === 'tool_call' &&
            (s.toolIndex === index ||
              (Boolean(s.toolCall.id) && s.toolCall.id === currentToolCalls[index].id))
        );
        if (!toolStep) {
          toolStep = {
            id: `step-tool-${index}-${Date.now()}`,
            type: 'tool_call',
            toolIndex: index,
            toolCall: { ...currentToolCalls[index] },
            status: currentToolCalls[index].status,
          };
          currentSteps.push(toolStep);
        } else {
          toolStep.toolCall = { ...currentToolCalls[index] };
          toolStep.status = currentToolCalls[index].status;
        }
        updateSessionMessages();
      } else if (msgType === 'tool_call_executing') {
        const lastStep = currentSteps[currentSteps.length - 1];
        if (lastStep && lastStep.type === 'thinking' && lastStep.status === 'streaming') {
          lastStep.status = 'completed';
          lastStep.endTime = Date.now();
        }

        let targetIndex: number | null = null;
        for (const [k, v] of Object.entries(currentToolCalls)) {
          const idx = Number(k);
          if ((v as any).runId === parsed.id || v.id === parsed.id) {
            targetIndex = idx;
            break;
          }
        }
        if (targetIndex === null) {
          // Prioritize matching tools in 'calling' state first to avoid colliding with another executing tool of the same name
          for (const [k, v] of Object.entries(currentToolCalls)) {
            const idx = Number(k);
            if (v.name === parsed.name && v.status === 'calling') {
              targetIndex = idx;
              break;
            }
          }
        }
        if (targetIndex === null) {
          for (const [k, v] of Object.entries(currentToolCalls)) {
            const idx = Number(k);
            if (v.name === parsed.name && v.status !== 'completed') {
              targetIndex = idx;
              break;
            }
          }
        }
        if (targetIndex === null) {
          const keys = Object.keys(currentToolCalls).map(Number);
          targetIndex = keys.length > 0 ? Math.max(...keys) + 1 : 0;
        }

        const existing = currentToolCalls[targetIndex] || { args: '', status: 'executing' };
        currentToolCalls[targetIndex] = {
          ...existing,
          id: existing.id || parsed.id,
          runId: parsed.id || (existing as any).runId,
          name: parsed.name || existing.name,
          input: parsed.input || existing.input,
          status: 'executing',
        } as ToolCallState;

        let toolStep = currentSteps.find(
          (s): s is import('./types').ToolCallStep =>
            s.type === 'tool_call' &&
            (s.toolIndex === targetIndex ||
              (Boolean(parsed.id) &&
                (s.toolCall.id === parsed.id || (s.toolCall as any).runId === parsed.id)))
        );
        if (!toolStep) {
          toolStep = {
            id: `step-tool-${targetIndex}-${Date.now()}`,
            type: 'tool_call',
            toolIndex: targetIndex,
            toolCall: { ...currentToolCalls[targetIndex] },
            status: 'executing',
          };
          currentSteps.push(toolStep);
        } else {
          toolStep.toolCall = { ...currentToolCalls[targetIndex] };
          toolStep.status = 'executing';
        }
        updateSessionMessages();
      } else if (msgType === 'tool_call_end') {
        let targetIndex: number | null = null;
        for (const [k, v] of Object.entries(currentToolCalls)) {
          const idx = Number(k);
          if ((v as any).runId === parsed.id || v.id === parsed.id) {
            targetIndex = idx;
            break;
          }
        }
        if (targetIndex === null) {
          for (const [k, v] of Object.entries(currentToolCalls)) {
            const idx = Number(k);
            if (v.name === parsed.name && v.status === 'executing') {
              targetIndex = idx;
              break;
            }
          }
        }
        if (targetIndex === null) {
          for (const [k, v] of Object.entries(currentToolCalls)) {
            const idx = Number(k);
            if (v.name === parsed.name && v.status !== 'completed') {
              targetIndex = idx;
              break;
            }
          }
        }
        if (targetIndex === null) {
          for (const [k, v] of Object.entries(currentToolCalls)) {
            const idx = Number(k);
            if (v.status !== 'completed') {
              targetIndex = idx;
              break;
            }
          }
          if (targetIndex === null) {
            targetIndex = 0;
          }
        }
        const existing = currentToolCalls[targetIndex] || { args: '', status: 'completed' };
        currentToolCalls[targetIndex] = {
          ...existing,
          status: 'completed',
          output: parsed.output || undefined,
        };

        let toolStep = currentSteps.find(
          (s): s is import('./types').ToolCallStep =>
            s.type === 'tool_call' &&
            (s.toolIndex === targetIndex ||
              (Boolean(parsed.id) &&
                (s.toolCall.id === parsed.id || (s.toolCall as any).runId === parsed.id)))
        );
        if (toolStep) {
          toolStep.toolCall = { ...currentToolCalls[targetIndex] };
          toolStep.status = 'completed';
        } else {
          currentSteps.push({
            id: `step-tool-${targetIndex}-${Date.now()}`,
            type: 'tool_call',
            toolIndex: targetIndex,
            toolCall: { ...currentToolCalls[targetIndex] },
            status: 'completed',
          });
        }
        updateSessionMessages();
      } else if (msgType === 'done') {
        if (parsed.model_used) {
          executedModelUsed = parsed.model_used;
        }
        finalizeStream();
      } else if (msgType === 'cancelled') {
        if (!accumulatedText.trim()) {
          accumulatedText = 'Quá trình phản hồi đã bị dừng.';
        }
        finalizeStream();
      } else if (msgType === 'error') {
        const errorToolCalls =
          Object.keys(currentToolCalls).length > 0 ? { ...currentToolCalls } : undefined;
        if (errorToolCalls) {
          for (const k of Object.keys(errorToolCalls)) {
            const idx = Number(k);
            if (errorToolCalls[idx] && errorToolCalls[idx].status !== 'completed') {
              errorToolCalls[idx].status = 'error';
            }
          }
        }
        for (const step of currentSteps) {
          if (step.type === 'thinking' && step.status === 'streaming') {
            step.status = 'completed';
            step.endTime = Date.now();
          } else if (step.type === 'tool_call' && step.status !== 'completed') {
            step.status = 'error';
            step.toolCall.status = 'error';
          }
        }
        const errorStepsSnapshot =
          currentSteps.length > 0 ? [...currentSteps] : undefined;
        const errText =
          parsed.error || 'Đã có lỗi xảy ra trong quá trình xử lý. Vui lòng thử lại.';
        if (
          errText.includes('Yêu cầu đăng nhập') ||
          errText.includes('Phiên đăng nhập') ||
          errText.includes('expired access token')
        ) {
          clearSessionStreaming(sessionToUse.id);
          forceExpireToLogin();
          return;
        }
        setSessions((prev) => {
          const next = prev.map((s) => {
            if (s.id === sessionToUse.id) {
              return {
                ...s,
                messages: s.messages.map((m) =>
                  m.id === assistantMessageId
                    ? {
                        ...m,
                        content: accumulatedText
                          ? `${accumulatedText}\n\n⚠️ ${errText}`
                          : errText,
                        error: true,
                        errorMessage: errText,
                        toolCalls: errorToolCalls,
                        agentSteps: errorStepsSnapshot,
                      }
                    : m
                ),
              };
            }
            return s;
          });
          localStorage.setItem(userSessionsStorageKey, JSON.stringify(next));
          return next;
        });
        clearSessionStreaming(sessionToUse.id);
      }
    };

    sessionHandlersRef.current.set(sessionToUse.id, handleSessionEvent);
    messageHandlerRef.current = handleSessionEvent;

    const sanitizedOutgoing = updatedMessages
      .filter((m) => !m.error && (m.content || '').trim().length > 0)
      .map((m) => ({
        role: m.role,
        content: m.content,
        error: m.error,
        ...(m.attachments ? { attachments: m.attachments } : {}),
      }));

    wsRef.current!.send(
      JSON.stringify({
        type: 'chat',
        session_id: sessionToUse.id,
        user_id: authSession?.id || authSession?.user_id || '',
        access_token: getAccessToken() || '',
        token: getAccessToken() || '',
        model_id: selectedModelId,
        thinking_mode: thinkingMode,
        enabled_tools:
          enabledTools.length === toolsCatalog.length ? undefined : enabledTools,
        skill_ids: activeSkillIds,
        response_style: selectedStyle,
        project_id: activeProjectId || sessionToUse.projectId || undefined,
        thread_id: sessionToUse.id,
        selected_file_ids: activeScopedIds || [],
        messages: sanitizedOutgoing,
        config: {
          systemInstruction: config.systemInstruction,
          temperature: config.temperature,
        },
      })
    );
    } finally {
      isSendingMessageRef.current = false;
    }
  };

  const handleRetryMessage = (messageId: string) => {
    if (isStreaming) return;
    const currentSession = sessions.find((s) => s.id === activeSessionId);
    if (!currentSession) return;

    const msgIndex = currentSession.messages.findIndex((m) => m.id === messageId);
    if (msgIndex === -1) return;

    let userMsgIndex = -1;
    for (let i = msgIndex - 1; i >= 0; i--) {
      if (currentSession.messages[i].role === 'user') {
        userMsgIndex = i;
        break;
      }
    }
    if (userMsgIndex === -1) return;

    const userMsg = currentSession.messages[userMsgIndex];
    const cleanedMessages = currentSession.messages.filter(
      (_, idx) => idx !== msgIndex && idx !== userMsgIndex
    );

    const updatedSessions = sessions.map((s) =>
      s.id === currentSession.id ? { ...s, messages: cleanedMessages } : s
    );
    saveSessionsToLocal(updatedSessions);

    setTimeout(() => {
      handleSendMessage(userMsg.content, userMsg.attachments, userMsg.selectedFileIds);
    }, 50);
  };

  const handleDeleteMessage = (messageId: string) => {
    if (isStreaming) return;
    const currentSession = sessions.find((s) => s.id === activeSessionId);
    if (!currentSession) return;

    const cleanedMessages = currentSession.messages.filter((m) => m.id !== messageId);
    const updatedSessions = sessions.map((s) =>
      s.id === currentSession.id ? { ...s, messages: cleanedMessages } : s
    );
    saveSessionsToLocal(updatedSessions);
  };

  const handleEditMessage = (messageId: string, newContent: string) => {
    if (isStreaming || !newContent.trim()) return;
    const currentSession = sessions.find((s) => s.id === activeSessionId);
    if (!currentSession) return;

    const msgIndex = currentSession.messages.findIndex((m) => m.id === messageId);
    if (msgIndex === -1) return;

    const targetMsg = currentSession.messages[msgIndex];
    const truncatedMessages = currentSession.messages.slice(0, msgIndex);

    const updatedSessions = sessions.map((s) =>
      s.id === currentSession.id ? { ...s, messages: truncatedMessages } : s
    );
    saveSessionsToLocal(updatedSessions);

    setTimeout(() => {
      handleSendMessage(
        newContent.trim(),
        targetMsg.attachments,
        targetMsg.selectedFileIds
      );
    }, 50);
  };

  const handleStopGeneration = () => {
    if (wsRef.current?.readyState === WebSocket.OPEN) {
      wsRef.current.send(
        JSON.stringify({
          type: 'cancel',
          ...(activeSessionId ? { session_id: activeSessionId } : {}),
        })
      );
    }
  };

  const handleDeleteDocument = async (id: string) => {
    try {
      const res = await deleteStorageFile(API_BASE, id);
      if (res.ok) {
        setSelectedFileIds((prev) => prev.filter((fid) => fid !== id));
        await fetchDocuments();
      } else {
        const err = await res.json().catch(() => ({}));
        showToast(`File deletion failed: ${err.detail || 'Unknown error'}`, 'error');
      }
    } catch (e) {
      console.error('Error deleting file:', e);
      showToast('Connection error when deleting file!', 'error');
    }
  };

  const activeSession = sessions.find((s) => s.id === activeSessionId) || null;
  const activeProject = projects.find((p) => p.id === activeProjectId) || null;

  // Collect all artifacts generated in the active session (combining <artifact> tags, tool write_file/edit_file, and sandbox disk files)
  const sessionArtifacts = useMemo(() => {
    const seenMap = new Map<string, ArtifactItem>();

    // 1. Tag-based artifacts (<artifact ...>...</artifact>)
    if (activeSession) {
      activeSession.messages.forEach((m) => {
        if (m.role === 'model' && m.content) {
          const { artifacts } = extractArtifactsFromContent(m.content);
          artifacts.forEach((art) => {
            const key = art.filePath || art.title || art.id;
            seenMap.set(key, { ...art, source: 'tag' });
          });
        }

        // 2. Sandbox file artifacts from toolCalls (write_file / edit_file)
        if (m.toolCalls && typeof m.toolCalls === 'object') {
          const tcs = Object.values(m.toolCalls);
          tcs.forEach((tc) => {
            if (!tc || (tc.name !== 'write_file' && tc.name !== 'edit_file')) return;
            const input = tc.input as any;
            const filePath = input?.file_path || input?.filename;
            if (!filePath || typeof filePath !== 'string') return;

            const cleanPath = filePath.replace(/^[./\\]+/, '');
            const filename = cleanPath.split('/').pop() || cleanPath;
            const ext = filename.includes('.') ? filename.split('.').pop()?.toLowerCase() || '' : '';

            let type = 'code';
            if (ext === 'md' || ext === 'markdown') type = 'markdown';
            else if (ext === 'html' || ext === 'htm') type = 'html';
            else if (ext === 'svg') type = 'svg';
            else if (ext === 'mmd' || ext === 'mermaid') type = 'mermaid';

            const content = typeof input?.content === 'string' ? input.content : '';
            const key = cleanPath;

            const existing = seenMap.get(key);
            seenMap.set(key, {
              id: existing?.id || `sandbox-${cleanPath}`,
              title: filename,
              type,
              language: ext,
              content: content || existing?.content || '',
              filePath: cleanPath,
              source: 'sandbox',
              size: content ? content.length : existing?.size,
            });
          });
        }
      });
    }

    // 3. Files present on sandbox disk (from backend API)
    sandboxFiles.forEach((file) => {
      const cleanPath = file.file_path.replace(/^[./\\]+/, '');
      const filename = file.filename || cleanPath.split('/').pop() || cleanPath;
      const rawExt = (file.extension || filename.split('.').pop() || '').toLowerCase();
      const ext = rawExt.replace(/^\./, '');

      let type = 'code';
      if (ext === 'md' || ext === 'markdown') type = 'markdown';
      else if (ext === 'html' || ext === 'htm') type = 'html';
      else if (ext === 'svg') type = 'svg';
      else if (ext === 'mmd' || ext === 'mermaid') type = 'mermaid';

      const key = cleanPath;
      const existing = seenMap.get(key);
      if (!existing) {
        seenMap.set(key, {
          id: `sandbox-${cleanPath}`,
          title: filename,
          type,
          language: ext,
          content: '', // lazy fetched when opened if empty
          filePath: cleanPath,
          source: 'sandbox',
          size: file.size,
        });
      } else {
        if (!existing.size && file.size) {
          existing.size = file.size;
        }
        if (existing.type === 'code' && type !== 'code') {
          existing.type = type;
        }
        if (!existing.language && ext) {
          existing.language = ext;
        }
      }
    });

    return Array.from(seenMap.values());
  }, [
    activeSession?.id,
    activeSession?.messages?.length,
    activeSession?.messages?.map(m => `${m.id}-${m.content?.length || 0}-${m.toolCalls ? Object.keys(m.toolCalls).length : 0}`).join(','),
    sandboxFiles,
  ]);

  // Child routes render `null`; the Outlet only exists so the catch-all `*` route can
  // redirect unknown paths to `/`. Rendered in every branch below.
  const routeOutlet = <Outlet />;

  // Show loading state while verifying HttpOnly refresh cookie session
  if (isAuthChecking) {
    return (
      <div className="min-h-screen w-full bg-[#FAF9F5] flex items-center justify-center font-sans text-[#5b5950] text-sm">
        {routeOutlet}
        <div className="flex items-center gap-2.5">
          <div className="size-4 rounded-full border-2 border-[#c96442] border-t-transparent animate-spin" />
          <span>Đang xác thực phiên đăng nhập bảo mật...</span>
        </div>
      </div>
    );
  }

  // Mandatory Login Gate: Show LoginScreen if user is not authenticated.
  // The URL (e.g. /threads/:id) is kept so the user lands on that thread after signing in.
  if (!authSession) {
    return (
      <>
        {routeOutlet}
        <LoginScreen
          apiBase={API_BASE}
          onLoginSuccess={handleLoginSuccess}
          theme={theme}
          onToggleTheme={handleToggleTheme}
        />
      </>
    );
  }

  return (
    <main
      className="flex w-screen h-screen overflow-hidden bg-[var(--bg-primary)] font-sans antialiased text-[var(--text-primary)]"
      id="main-layout"
    >
      {routeOutlet}
      <Sidebar
        sessions={sessions}
        activeSessionId={activeSessionId}
        onNewSession={handleNewSession}
        onDeleteSession={handleDeleteSession}
        onRenameSession={handleRenameSession}
        onToggleStarSession={handleToggleStarSession}
        onOpenSettings={(tab = 'preferences') => {
          setSettingsTab(tab);
          setIsSettingsOpen(true);
        }}
        isMobileOpen={isMobileSidebarOpen}
        onToggleMobile={() => setIsMobileSidebarOpen(!isMobileSidebarOpen)}
        isCollapsed={isSidebarCollapsed}
        onToggleCollapse={handleToggleSidebarCollapse}
        documents={documents}
        isUploading={isUploading}
        onUploadFile={handleUploadFile}
        onRefreshDocuments={fetchDocuments}
        onOpenStorageModal={handleOpenStorageModal}
        selectedFileIds={selectedFileIds}
        onToggleSelectFile={handleToggleSelectFile}
        apiBase={API_BASE}
        authSession={authSession}
        onLogout={handleLogout}
        onOpenAdminModal={
          authSession.role === 'admin' ? () => setIsAdminModalOpen(true) : undefined
        }
        onOpenSkillsModal={() => setIsSkillsModalOpen(true)}
        onOpenProjectsModal={() => setIsProjectsModalOpen(true)}
        onOpenMemoryTasksModal={() => setIsMemoryTasksModalOpen(true)}
        onOpenCommandPalette={() => setIsCommandPaletteOpen(true)}
        activeSkillCount={activeSkillIds.length}
        projects={projects}
        activeProjectId={activeProjectId}
        onSelectProject={handleSelectProject}
        theme={theme}
        onToggleTheme={handleToggleTheme}
      />

      {/* Main Split-Screen Container: ChatArea + Optional Claude ArtifactPanel */}
      <div className="flex-1 flex h-full overflow-hidden">
        <ChatArea
          session={activeSession}
          isLoadingThread={isResolvingThread}
          onSendMessage={handleSendMessage}
          onRetryMessage={handleRetryMessage}
          onDeleteMessage={handleDeleteMessage}
          onEditMessage={handleEditMessage}
          onForkSession={handleForkSession}
          onRegenerateTitle={handleRegenerateTitle}
          onToggleStarSession={handleToggleStarSession}
          onRenameSession={handleRenameSession}
          onDeleteSession={handleDeleteSession}
          isStreaming={isStreaming}
          onToggleMobile={() => setIsMobileSidebarOpen(!isMobileSidebarOpen)}
          isSidebarCollapsed={isSidebarCollapsed}
          onToggleSidebarCollapse={handleToggleSidebarCollapse}
          onNewSession={handleNewSession}
          onStopGeneration={handleStopGeneration}
          files={documents}
          selectedFileIds={selectedFileIds}
          onToggleSelectFile={handleToggleSelectFile}
          onSetSelectedFileIds={setSelectedFileIds}
          onUploadChatImage={handleUploadChatImage}
          onOpenStorageModal={handleOpenStorageModal}
          apiBase={API_BASE}
          models={models}
          selectedModelId={selectedModelId}
          onSelectModel={handleSelectModel}
          thinkingMode={thinkingMode}
          onToggleThinkingMode={handleToggleThinkingMode}
          toolsCatalog={toolsCatalog}
          enabledTools={enabledTools}
          onSetEnabledTools={setEnabledTools}
          skills={skills}
          activeSkillIds={activeSkillIds}
          onToggleSkill={handleToggleSkill}
          onOpenSkillsModal={() => setIsSkillsModalOpen(true)}
          styles={styles}
          selectedStyle={selectedStyle}
          onSelectStyle={setSelectedStyle}
          activeProject={activeProject}
          onOpenProjectsModal={() => setIsProjectsModalOpen(true)}
          onOpenArtifact={(art) => setActiveArtifact(art)}
          sessionArtifactsCount={sessionArtifacts.length}
          hasLlmConfigured={Boolean(authSession?.has_llm_configured)}
          onOpenSettings={(tab = 'provider') => {
            setSettingsTab(tab);
            setIsSettingsOpen(true);
          }}
          threadFiles={threadFiles}
          isUploadingThreadFile={isUploadingThreadFile}
          onToggleThreadFile={handleToggleThreadFile}
          onRemoveThreadFile={handleRemoveThreadFile}
          onUploadThreadFile={handleUploadThreadFile}
          onPinGlobalFileToThread={handlePinGlobalFileToThread}
          onToggleArtifactDrawer={() => {
            if (activeArtifact) {
              setActiveArtifact(null);
            } else if (sessionArtifacts.length > 0) {
              setActiveArtifact(sessionArtifacts[sessionArtifacts.length - 1]);
            }
          }}
        />

        {activeArtifact && (
          <ArtifactPanel
            artifact={activeArtifact}
            allArtifacts={
              sessionArtifacts.some((a) => a.id === activeArtifact.id)
                ? sessionArtifacts
                : [...sessionArtifacts, activeArtifact]
            }
            onSelectArtifact={setActiveArtifact}
            onClose={() => setActiveArtifact(null)}
            apiBase={API_BASE}
            threadId={activeSession?.id}
            onDownloadZip={() => downloadSandboxZip(API_BASE, activeSession?.id)}
          />
        )}
      </div>

      {/* Modals */}
      <FileStorageModal
        isOpen={isStorageModalOpen}
        onClose={() => setIsStorageModalOpen(false)}
        files={documents}
        isUploading={isUploading}
        onUploadFiles={handleUploadFile}
        onDeleteFile={handleDeleteDocument}
        onRefreshFiles={fetchDocuments}
        selectedFileIds={selectedFileIds}
        onToggleSelectFile={handleToggleSelectFile}
        onSetSelectedFileIds={setSelectedFileIds}
        apiBase={API_BASE}
        initialInspectFileId={inspectFileId}
      />

      <SettingsModal
        isOpen={isSettingsOpen}
        onClose={() => setIsSettingsOpen(false)}
        config={config}
        onSaveConfig={handleSaveConfig}
        apiBase={API_BASE}
        authSession={authSession}
        models={models}
        initialTab={settingsTab}
        onProfileUpdated={(updatedSession) => {
          setAuthSession(updatedSession);
          if (updatedSession.default_model) {
            setSelectedModelId(updatedSession.default_model);
          }
        }}
        onLogoutAll={handleLogoutAll}
        onToolsUpdated={fetchCapabilities}
      />

      <AdminDashboardModal
        isOpen={isAdminModalOpen}
        onClose={() => setIsAdminModalOpen(false)}
        apiBase={API_BASE}
        onModelsOrKeysUpdated={() => fetchCapabilities()}
      />

      <SkillsModal
        isOpen={isSkillsModalOpen}
        onClose={() => setIsSkillsModalOpen(false)}
        skills={skills}
        activeSkillIds={activeSkillIds}
        onToggleSkill={handleToggleSkill}
        onSkillsUpdated={() => fetchCapabilities()}
      />

      <ProjectsModal
        isOpen={isProjectsModalOpen}
        onClose={() => setIsProjectsModalOpen(false)}
        projects={projects}
        activeProjectId={activeProjectId}
        onSelectProject={handleSelectProject}
        onProjectsUpdated={() => fetchCapabilities()}
      />

      <MemoryTasksModal
        isOpen={isMemoryTasksModalOpen}
        onClose={() => setIsMemoryTasksModalOpen(false)}
        apiBase={API_BASE}
      />

      <CommandPaletteModal
        isOpen={isCommandPaletteOpen}
        onClose={() => setIsCommandPaletteOpen(false)}
        sessions={sessions}
        models={models}
        skills={skills}
        projects={projects}
        onSelectSession={handleSelectSession}
        onNewChat={handleNewSession}
        onSelectModel={handleSelectModel}
        onToggleSkill={handleToggleSkill}
        onSelectProject={handleSelectProject}
        onOpenAdmin={() => setIsAdminModalOpen(true)}
        onOpenMemoryTasks={() => setIsMemoryTasksModalOpen(true)}
        onOpenStorage={() => handleOpenStorageModal()}
        onOpenSkills={() => setIsSkillsModalOpen(true)}
        onOpenProjects={() => setIsProjectsModalOpen(true)}
        onToggleTheme={handleToggleTheme}
        theme={theme}
      />

      {toast && (
        <div className={`fixed bottom-6 right-6 z-50 flex items-center gap-2 px-4 py-2.5 rounded-xl shadow-xl text-xs font-medium text-white transition-all ${
          toast.type === 'error' ? 'bg-[#b53333]' : toast.type === 'success' ? 'bg-[#2c6e49]' : 'bg-[#141413]'
        }`}>
          <span>{toast.message}</span>
          <button type="button" onClick={() => setToast(null)} className="ml-2 hover:opacity-80 cursor-pointer">✕</button>
        </div>
      )}
    </main>
  );
}

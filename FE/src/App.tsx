/**
 * @license
 * SPDX-License-Identifier: Apache-2.0
 */

import React, { useState, useEffect, useRef, useCallback } from 'react';
import Sidebar from './components/Sidebar';
import ChatArea from './components/ChatArea';
import SettingsModal from './components/SettingsModal';
import FileStorageModal from './components/FileStorageModal';
import {
  ChatSession,
  Message,
  ModelConfig,
  ToolCallState,
  StorageFileItem,
  ChatAttachment,
} from './types';

const DEFAULT_SYSTEM_INSTRUCTION =
  "You are a professional, polite, and reliable AI assistant with access to a Unified File Storage & Multimodal RAG system. " +
  "Provide clear, accurate, well-structured answers using Markdown format " +
  "and write in natural English unless the user requests a different language.";

const DEFAULT_CONFIG: ModelConfig = {
  systemInstruction: DEFAULT_SYSTEM_INSTRUCTION,
  temperature: 0.7,
  topP: 0.95,
  topK: 40,
};

const API_BASE = window.location.hostname === 'localhost' ? 'http://localhost:8000' : '';

function getWsUrl(): string {
  const loc = window.location;
  const protocol = loc.protocol === 'https:' ? 'wss:' : 'ws:';
  if (loc.hostname === 'localhost' && loc.port !== '8000') {
    return 'ws://localhost:8000/ws/chat';
  }
  return `${protocol}//${loc.host}/ws/chat`;
}

export default function App() {
  const [sessions, setSessions] = useState<ChatSession[]>([]);
  const [activeSessionId, setActiveSessionId] = useState<string | null>(null);
  const [config, setConfig] = useState<ModelConfig>(DEFAULT_CONFIG);

  const [isSettingsOpen, setIsSettingsOpen] = useState(false);
  const [isMobileSidebarOpen, setIsMobileSidebarOpen] = useState(false);
  const [isSidebarCollapsed, setIsSidebarCollapsed] = useState<boolean>(() => {
    try {
      return localStorage.getItem('claude_sidebar_collapsed') === 'true';
    } catch {
      return false;
    }
  });
  const [isStreaming, setIsStreaming] = useState(false);

  const handleToggleSidebarCollapse = () => {
    setIsSidebarCollapsed((prev) => {
      const next = !prev;
      try {
        localStorage.setItem('claude_sidebar_collapsed', String(next));
      } catch {
        // ignore storage error
      }
      return next;
    });
  };

  const [documents, setDocuments] = useState<StorageFileItem[]>([]);
  const [isUploading, setIsUploading] = useState(false);
  const [selectedFileIds, setSelectedFileIds] = useState<string[]>([]);
  const [isStorageModalOpen, setIsStorageModalOpen] = useState(false);
  const [inspectFileId, setInspectFileId] = useState<string | null>(null);

  const wsRef = useRef<WebSocket | null>(null);
  const messageHandlerRef = useRef<((data: any) => void) | null>(null);
  const reconnectAttemptRef = useRef(0);
  const reconnectTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const activeSessionIdRef = useRef<string | null>(null);

  useEffect(() => {
    activeSessionIdRef.current = activeSessionId;
  }, [activeSessionId]);

  const connectWebSocket = useCallback(() => {
    if (wsRef.current?.readyState === WebSocket.OPEN || wsRef.current?.readyState === WebSocket.CONNECTING) {
      return;
    }

    const ws = new WebSocket(getWsUrl());
    wsRef.current = ws;

    ws.onopen = () => {
      reconnectAttemptRef.current = 0;
      console.log('WebSocket connected');
    };

    ws.onmessage = (event) => {
      try {
        const data = JSON.parse(event.data);
        messageHandlerRef.current?.(data);
      } catch (e) {
        console.error('Failed to parse WebSocket message:', e);
      }
    };

    ws.onclose = (event) => {
      wsRef.current = null;
      // Terminate any hanging stream if WebSocket closes unexpectedly
      setIsStreaming((streaming) => {
        if (streaming) {
          setSessions((prev) => {
            const next = prev.map((s) => {
              if (s.id === activeSessionIdRef.current) {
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
                    errorMessage: 'Mất kết nối với máy chủ. Vui lòng kiểm tra lại kết nối và thử lại.',
                    content: last.content || 'Mất kết nối với máy chủ trong quá trình xử lý. Vui lòng bấm Thử lại.',
                    toolCalls: updatedToolCalls,
                  };
                }
                return { ...s, messages: msgs };
              }
              return s;
            });
            localStorage.setItem('openai_chat_sessions', JSON.stringify(next));
            return next;
          });
        }
        return false;
      });
      messageHandlerRef.current = null;

      if (!event.wasClean) {
        const delay = Math.min(1000 * Math.pow(2, reconnectAttemptRef.current), 30000);
        reconnectAttemptRef.current++;
        console.log(`WebSocket closed unexpectedly. Reconnecting in ${delay}ms...`);
        reconnectTimerRef.current = setTimeout(connectWebSocket, delay);
      }
    };

    ws.onerror = () => {
      setIsStreaming(false);
      messageHandlerRef.current = null;
      ws.close();
    };
  }, []);

  useEffect(() => {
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
  }, [connectWebSocket]);

  const fetchDocuments = async () => {
    try {
      const res = await fetch(`${API_BASE}/api/files`);
      if (res.ok) {
        const data = await res.json();
        setDocuments(data);
      }
    } catch (e) {
      console.error('Error fetching storage files', e);
    }
  };

  useEffect(() => {
    fetchDocuments();
    const interval = setInterval(fetchDocuments, 5000);
    return () => clearInterval(interval);
  }, []);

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
    try {
      for (const file of fileArray) {
        const formData = new FormData();
        formData.append('file', file);
        const res = await fetch(`${API_BASE}/api/files/upload`, {
          method: 'POST',
          body: formData,
        });
        if (!res.ok) {
          const err = await res.json().catch(() => ({}));
          alert(`Upload failed for "${file.name}": ${err.detail || 'Unknown error'}`);
        }
      }
      await fetchDocuments();
    } catch (e) {
      console.error('Error uploading file:', e);
      alert('Connection error when uploading file!');
    } finally {
      setIsUploading(false);
    }
  };

  const handleUploadChatImage = async (file: File): Promise<ChatAttachment | null> => {
    const formData = new FormData();
    formData.append('file', file);
    try {
      const res = await fetch(`${API_BASE}/api/files/chat-image`, {
        method: 'POST',
        body: formData,
      });
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        alert(`Chat image upload failed: ${err.detail || 'Unknown error'}`);
        return null;
      }
      const data = await res.json();
      return {
        temp_key: data.temp_key,
        filename: data.filename,
        preview_url: data.preview_url,
        mime_type: data.mime_type,
      };
    } catch (e) {
      console.error('Error uploading chat image:', e);
      alert('Connection error when uploading chat image!');
      return null;
    }
  };

  useEffect(() => {
    const savedConfig = localStorage.getItem('openai_chat_config');
    if (savedConfig) {
      try {
        setConfig(JSON.parse(savedConfig));
      } catch (e) {
        console.error('Failed to parse saved config, using default');
      }
    }

    const savedSessions = localStorage.getItem('openai_chat_sessions');
    if (savedSessions) {
      try {
        const parsed = JSON.parse(savedSessions);
        setSessions(parsed);
        if (parsed.length > 0) {
          setActiveSessionId(parsed[0].id);
        }
      } catch (e) {
        console.error('Failed to parse saved sessions');
      }
    }
  }, []);

  const saveSessionsToLocal = (newSessions: ChatSession[]) => {
    setSessions(newSessions);
    localStorage.setItem('openai_chat_sessions', JSON.stringify(newSessions));
  };

  const handleSaveConfig = (newConfig: ModelConfig) => {
    setConfig(newConfig);
    localStorage.setItem('openai_chat_config', JSON.stringify(newConfig));
  };

  const handleSelectSession = (id: string) => {
    setActiveSessionId(id);
  };

  const handleNewSession = (): ChatSession => {
    const newSession: ChatSession = {
      id: crypto.randomUUID(),
      title: 'New Conversation',
      messages: [],
      systemInstruction: config.systemInstruction,
      temperature: config.temperature,
      createdAt: Date.now(),
    };

    const updatedSessions = [newSession, ...sessions];
    saveSessionsToLocal(updatedSessions);
    setActiveSessionId(newSession.id);
    return newSession;
  };

  const handleDeleteSession = (id: string) => {
    const updatedSessions = sessions.filter((s) => s.id !== id);
    saveSessionsToLocal(updatedSessions);

    if (activeSessionId === id) {
      if (updatedSessions.length > 0) {
        setActiveSessionId(updatedSessions[0].id);
      } else {
        setActiveSessionId(null);
      }
    }
  };

  const handleRenameSession = (id: string, newTitle: string) => {
    const updatedSessions = sessions.map((s) =>
      s.id === id ? { ...s, title: newTitle } : s
    );
    saveSessionsToLocal(updatedSessions);
  };

  const handleSendMessage = async (
    text: string,
    attachments?: ChatAttachment[],
    scopedIds?: string[]
  ) => {
    if (isStreaming) return;

    let currentSession = sessions.find((s) => s.id === activeSessionId);
    let sessionToUse: ChatSession;
    let sessionsListToMap = sessions;

    if (!currentSession) {
      sessionToUse = {
        id: crypto.randomUUID(),
        title: 'New Conversation',
        messages: [],
        systemInstruction: config.systemInstruction,
        temperature: config.temperature,
        createdAt: Date.now(),
      };
      sessionsListToMap = [sessionToUse, ...sessions];
      setActiveSessionId(sessionToUse.id);
    } else {
      sessionToUse = currentSession;
    }

    const activeScopedIds = scopedIds ?? (selectedFileIds.length > 0 ? selectedFileIds : undefined);

    const userMessage: Message = {
      id: crypto.randomUUID(),
      role: 'user',
      content: text,
      timestamp: Date.now(),
      status: 'sending',
      ...(attachments && attachments.length > 0 ? { attachments } : {}),
      ...(activeScopedIds && activeScopedIds.length > 0 ? { selectedFileIds: activeScopedIds } : {}),
    };

    const isFirstMessage = sessionToUse.messages.length === 0;
    const originalTitle = sessionToUse.title;
    const newTitle = isFirstMessage
      ? text.length > 30
        ? text.substring(0, 30) + '...'
        : text
      : originalTitle;

    const updatedMessages = [...sessionToUse.messages, userMessage];

    const assistantMessageId = crypto.randomUUID();
    const assistantPlaceholderMessage: Message = {
      id: assistantMessageId,
      role: 'model',
      content: '',
      timestamp: Date.now(),
      modelUsed: 'Graph RAG Assistant',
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
    setIsStreaming(true);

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
        setIsStreaming(false);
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
          localStorage.setItem('openai_chat_sessions', JSON.stringify(next));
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
              m.id === userMessage.id
                ? { ...m, status: 'sent' as const }
                : m
            ),
          };
        }
        return s;
      });
      localStorage.setItem('openai_chat_sessions', JSON.stringify(next));
      return next;
    });

    let accumulatedText = '';
    let accumulatedThinking = '';
    let accumulatedCitations: import('./types').Citation[] = [];
    const currentToolCalls: Record<number, ToolCallState> = {};

    const updateSessionMessages = () => {
      const toolCallsSnapshot = Object.keys(currentToolCalls).length > 0 ? { ...currentToolCalls } : undefined;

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
                    ...(accumulatedThinking ? { thinking: accumulatedThinking } : {}),
                    ...(toolCallsSnapshot ? { toolCalls: toolCallsSnapshot } : {}),
                    ...(accumulatedCitations.length > 0 ? { citations: [...accumulatedCitations] } : {}),
                  };
                }
                if (m.id === userMessage.id && m.status !== 'delivered' && m.status !== 'read') {
                  return { ...m, status: 'delivered' as const };
                }
                return m;
              }),
            };
          }
          return s;
        });
        localStorage.setItem('openai_chat_sessions', JSON.stringify(next));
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

      const finalToolCallsSnapshot = Object.keys(currentToolCalls).length > 0 ? { ...currentToolCalls } : undefined;

      setSessions((prevSessions) => {
        const next = prevSessions.map((s) => {
          if (s.id === sessionToUse.id) {
            return {
              ...s,
              messages: s.messages.map((m) => {
                if (m.id === userMessage.id) {
                  return { ...m, status: 'read' as const };
                }
                if (m.id === assistantMessageId) {
                  return {
                    ...m,
                    content: accumulatedText,
                    ...(accumulatedThinking ? { thinking: accumulatedThinking } : {}),
                    ...(finalToolCallsSnapshot ? { toolCalls: finalToolCallsSnapshot } : {}),
                    ...(accumulatedCitations.length > 0 ? { citations: [...accumulatedCitations] } : {}),
                  };
                }
                return m;
              }),
            };
          }
          return s;
        });
        localStorage.setItem('openai_chat_sessions', JSON.stringify(next));
        return next;
      });

      setIsStreaming(false);
      messageHandlerRef.current = null;
    };

    messageHandlerRef.current = (parsed: any) => {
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
          localStorage.setItem('openai_chat_sessions', JSON.stringify(next));
          return next;
        });
        setIsStreaming(false);
        messageHandlerRef.current = null;
        return;
      }

      const msgType = parsed.type;

      if (msgType === 'text_delta') {
        const chunkText = parsed.content || parsed.text || '';
        accumulatedText += chunkText;
        updateSessionMessages();
      } else if (msgType === 'citations') {
        if (Array.isArray(parsed.citations)) {
          accumulatedCitations = [...accumulatedCitations, ...parsed.citations];
          updateSessionMessages();
        }
      } else if (msgType === 'thinking_delta') {
        const chunkThinking = parsed.content || '';
        accumulatedThinking += chunkThinking;
        updateSessionMessages();
      } else if (msgType === 'tool_call_delta') {
        const index = parsed.index ?? 0;
        const existing = currentToolCalls[index] || { args: '', status: 'calling' };
        currentToolCalls[index] = {
          ...existing,
          id: parsed.id || existing.id,
          name: parsed.name || existing.name,
          args: existing.args + (parsed.args || ''),
          status: existing.status === 'completed' ? 'completed' : 'calling',
        };
        updateSessionMessages();
      } else if (msgType === 'tool_call_executing') {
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
          ...(parsed.id ? { runId: parsed.id } : {}),
          name: parsed.name || existing.name,
          input: parsed.input || existing.input,
          status: 'executing',
        } as ToolCallState;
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
          targetIndex = 0;
        }
        const existing = currentToolCalls[targetIndex] || { args: '', status: 'completed' };
        currentToolCalls[targetIndex] = {
          ...existing,
          status: 'completed',
          output: parsed.output || undefined,
        };
        updateSessionMessages();
      } else if (msgType === 'done') {
        finalizeStream();
      } else if (msgType === 'cancelled') {
        if (!accumulatedText.trim()) {
          accumulatedText = 'Quá trình phản hồi đã bị dừng.';
        }
        finalizeStream();
      } else if (msgType === 'error') {
        const errorToolCalls = Object.keys(currentToolCalls).length > 0 ? { ...currentToolCalls } : undefined;
        if (errorToolCalls) {
          for (const k of Object.keys(errorToolCalls)) {
            const idx = Number(k);
            if (errorToolCalls[idx] && errorToolCalls[idx].status !== 'completed') {
              errorToolCalls[idx].status = 'error';
            }
          }
        }
        const errText = parsed.error || 'Đã có lỗi xảy ra trong quá trình xử lý. Vui lòng thử lại.';
        setSessions((prev) => {
          const next = prev.map((s) => {
            if (s.id === sessionToUse.id) {
              return {
                ...s,
                messages: s.messages.map((m) =>
                  m.id === assistantMessageId
                    ? {
                        ...m,
                        content: accumulatedText ? `${accumulatedText}\n\n⚠️ ${errText}` : errText,
                        error: true,
                        errorMessage: errText,
                        toolCalls: errorToolCalls,
                      }
                    : m
                ),
              };
            }
            return s;
          });
          localStorage.setItem('openai_chat_sessions', JSON.stringify(next));
          return next;
        });
        setIsStreaming(false);
        messageHandlerRef.current = null;
      }
    };

    const sanitizedOutgoing = updatedMessages
      .filter((m) => !m.error && (m.content || '').trim().length > 0)
      .map((m) => ({
        role: m.role,
        content: m.content,
        error: m.error,
        ...(m.attachments ? { attachments: m.attachments } : {}),
      }));

    wsRef.current!.send(JSON.stringify({
      type: 'chat',
      session_id: sessionToUse.id,
      selected_file_ids: activeScopedIds || [],
      messages: sanitizedOutgoing,
      config: {
        systemInstruction: config.systemInstruction,
        temperature: config.temperature,
        topP: config.topP,
        topK: config.topK,
      },
    }));
  };

  const handleRetryMessage = (messageId: string) => {
    if (isStreaming) return;
    const currentSession = sessions.find((s) => s.id === activeSessionId);
    if (!currentSession) return;

    const msgIndex = currentSession.messages.findIndex((m) => m.id === messageId);
    if (msgIndex === -1) return;

    // Find the user message associated with this failed turn (the one right before it)
    let userMsgIndex = -1;
    for (let i = msgIndex - 1; i >= 0; i--) {
      if (currentSession.messages[i].role === 'user') {
        userMsgIndex = i;
        break;
      }
    }
    if (userMsgIndex === -1) return;

    const userMsg = currentSession.messages[userMsgIndex];

    // Remove the failed message and the user message from the session
    const cleanedMessages = currentSession.messages.filter(
      (_, idx) => idx !== msgIndex && idx !== userMsgIndex
    );

    const updatedSessions = sessions.map((s) =>
      s.id === currentSession.id ? { ...s, messages: cleanedMessages } : s
    );
    saveSessionsToLocal(updatedSessions);

    // Re-send the user's prompt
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
      handleSendMessage(newContent.trim(), targetMsg.attachments, targetMsg.selectedFileIds);
    }, 50);
  };

  const handleStopGeneration = () => {
    if (wsRef.current?.readyState === WebSocket.OPEN) {
      wsRef.current.send(JSON.stringify({ type: 'cancel' }));
    }
  };

  const handleDeleteDocument = async (id: string) => {
    try {
      const res = await fetch(`${API_BASE}/api/files/${id}`, {
        method: 'DELETE',
      });
      if (res.ok) {
        setSelectedFileIds((prev) => prev.filter((fid) => fid !== id));
        await fetchDocuments();
      } else {
        const err = await res.json().catch(() => ({}));
        alert(`File deletion failed: ${err.detail || 'Unknown error'}`);
      }
    } catch (e) {
      console.error('Error deleting file:', e);
      alert('Connection error when deleting file!');
    }
  };

  const activeSession = sessions.find((s) => s.id === activeSessionId) || null;

  return (
    <main className="flex w-screen h-screen overflow-hidden bg-[#F5F4ED] font-sans antialiased text-[#1a1a18]" id="main-layout">
      <Sidebar
        sessions={sessions}
        activeSessionId={activeSessionId}
        onSelectSession={handleSelectSession}
        onNewSession={handleNewSession}
        onDeleteSession={handleDeleteSession}
        onRenameSession={handleRenameSession}
        onOpenSettings={() => setIsSettingsOpen(true)}
        isMobileOpen={isMobileSidebarOpen}
        onToggleMobile={() => setIsMobileSidebarOpen(!isMobileSidebarOpen)}
        isCollapsed={isSidebarCollapsed}
        onToggleCollapse={handleToggleSidebarCollapse}
        documents={documents}
        isUploading={isUploading}
        onUploadFile={handleUploadFile}
        onDeleteDocument={handleDeleteDocument}
        onRefreshDocuments={fetchDocuments}
        onOpenStorageModal={handleOpenStorageModal}
        selectedFileIds={selectedFileIds}
        onToggleSelectFile={handleToggleSelectFile}
        apiBase={API_BASE}
      />

      <ChatArea
        session={activeSession}
        onSendMessage={handleSendMessage}
        onRetryMessage={handleRetryMessage}
        onDeleteMessage={handleDeleteMessage}
        onEditMessage={handleEditMessage}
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
      />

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
      />
    </main>
  );
}

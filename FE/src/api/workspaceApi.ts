/**
 * @license
 * SPDX-License-Identifier: Apache-2.0
 *
 * Workspace, Chat Threads, Capabilities & File Storage API Service Layer.
 */

import { ChatAttachment, ChatSession, StorageFileItem, ThreadFileItem } from '../types';
import { normalizeThreadsPayload, type RawChatThread } from '../routing/mergeThreads';

export interface ChunkDetailResponse {
  file_id: string;
  filename: string;
  chunk_index: number;
  total_chunks: number;
  content: string;
  parent_content?: string | null;
  metadata?: Record<string, any>;
}

export interface DocumentChunkItem {
  id: string;
  chunk_index: number;
  content: string;
  parent_content?: string | null;
  metadata?: Record<string, any>;
}

export interface DocumentChunkListResponse {
  file_id: string;
  filename: string;
  total_chunks: number;
  chunks: DocumentChunkItem[];
}

export interface UpdateChunkResponse {
  status: string;
  message: string;
  chunk: DocumentChunkItem;
}

export async function fetchFileAllChunks(
  apiBase: string,
  fileId: string
): Promise<DocumentChunkListResponse> {
  const res = await fetch(`${apiBase}/api/files/${encodeURIComponent(fileId)}/chunks`);
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || 'Failed to fetch file chunks');
  }
  return res.json();
}

export async function updateFileChunk(
  apiBase: string,
  fileId: string,
  chunkId: string,
  content: string
): Promise<UpdateChunkResponse> {
  const res = await fetch(
    `${apiBase}/api/files/${encodeURIComponent(fileId)}/chunks/${encodeURIComponent(chunkId)}`,
    {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ content }),
    }
  );
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || 'Failed to update chunk');
  }
  return res.json();
}

export async function fetchChunkDetail(
  apiBase: string,
  params: {
    file_id?: string;
    filename?: string;
    chunk_id?: number | string;
    chunk_index?: number | string;
    citation_id?: number | string;
    scoped_file_ids?: string[];
  }
): Promise<ChunkDetailResponse | null> {
  const query = new URLSearchParams();
  if (params.file_id) query.set('file_id', params.file_id);
  if (params.filename) query.set('filename', params.filename);
  if (params.chunk_id !== undefined && params.chunk_id !== null) {
    query.set('chunk_id', String(params.chunk_id));
  }
  if (params.chunk_index !== undefined && params.chunk_index !== null) {
    query.set('chunk_index', String(params.chunk_index));
  }
  if (params.citation_id !== undefined && params.citation_id !== null) {
    query.set('citation_id', String(params.citation_id));
  }
  if (params.scoped_file_ids && params.scoped_file_ids.length > 0) {
    query.set('scoped_file_ids', params.scoped_file_ids.join(','));
  }

  const endpoint = `${apiBase || ''}/api/files/chunk/lookup?${query.toString()}`;
  try {
    const res = await fetch(endpoint);
    if (!res.ok) return null;
    return await res.json();
  } catch {
    return null;
  }
}

export async function fetchWorkspaceCapabilities(apiBase: string, _apiKey?: string) {
  const res = await fetch(`${apiBase}/api/capabilities`);
  if (!res.ok) return null;
  return res.json();
}

export async function fetchStorageFiles(apiBase: string): Promise<StorageFileItem[]> {
  const res = await fetch(`${apiBase}/api/files?scope=global`);
  if (!res.ok) return [];
  return res.json();
}

export async function fetchThreadFilesApi(
  apiBase: string,
  threadId: string
): Promise<ThreadFileItem[]> {
  const res = await fetch(
    `${apiBase}/api/chat/threads/${encodeURIComponent(threadId)}/files`
  );
  if (!res.ok) return [];
  const data = await res.json();
  return Array.isArray(data?.files) ? data.files : [];
}

export async function attachFileToThreadApi(
  apiBase: string,
  threadId: string,
  fileId: string
): Promise<ThreadFileItem> {
  const res = await fetch(
    `${apiBase}/api/chat/threads/${encodeURIComponent(threadId)}/files`,
    {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ file_id: fileId }),
    }
  );
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || 'Failed to attach file to thread');
  }
  return res.json();
}

export async function toggleThreadFileApi(
  apiBase: string,
  threadId: string,
  fileId: string,
  isActive: boolean
): Promise<ThreadFileItem> {
  const res = await fetch(
    `${apiBase}/api/chat/threads/${encodeURIComponent(threadId)}/files/${encodeURIComponent(fileId)}`,
    {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ is_active: isActive }),
    }
  );
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || 'Failed to toggle thread file');
  }
  return res.json();
}

export async function removeThreadFileApi(
  apiBase: string,
  threadId: string,
  fileId: string
): Promise<void> {
  const res = await fetch(
    `${apiBase}/api/chat/threads/${encodeURIComponent(threadId)}/files/${encodeURIComponent(fileId)}`,
    {
      method: 'DELETE',
    }
  );
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || 'Failed to remove thread file');
  }
}

export async function deleteStorageFile(apiBase: string, fileId: string): Promise<Response> {
  return fetch(`${apiBase}/api/files/${fileId}`, { method: 'DELETE' });
}

export async function uploadStorageFile(apiBase: string, file: File): Promise<Response> {
  const formData = new FormData();
  formData.append('file', file);
  return fetch(`${apiBase}/api/files/upload`, {
    method: 'POST',
    body: formData,
  });
}

export async function uploadChatAttachmentFile(
  apiBase: string,
  file: File,
  onUploaded?: (fileId?: string) => void,
  threadId?: string
): Promise<ChatAttachment | null> {
  const formData = new FormData();
  formData.append('file', file);
  if (threadId) {
    formData.append('thread_id', threadId);
  }
  const res = await fetch(`${apiBase}/api/files/chat-attachment`, {
    method: 'POST',
    body: formData,
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || 'File upload failed');
  }
  const data = await res.json();
  const mkey = data.minio_key || data.temp_key || '';
  const rawPreview =
    data.preview_url || data.url || data.thumbnail_url || data.content_url || '';
  const extFromName = file.name.includes('.')
    ? `.${file.name.split('.').pop()?.toLowerCase()}`
    : '';
  if (onUploaded) {
    onUploaded(data.file_id);
  }
  return {
    file_id: data.file_id || data.document?.id,
    minio_key: mkey,
    temp_key: mkey,
    url: rawPreview,
    preview_url: rawPreview,
    thumbnail_url: data.thumbnail_url || data.document?.thumbnail_url || null,
    content_url: data.content_url || data.document?.content_url || null,
    filename: data.filename || file.name,
    file_type:
      data.file_type ||
      data.document?.file_type ||
      (file.type.startsWith('image/') ? 'image' : 'document'),
    mime_type: data.mime_type || file.type || 'application/octet-stream',
    extension: data.extension || data.document?.extension || extFromName,
    file_size: data.file_size ?? file.size,
    width: data.width ?? data.document?.width ?? null,
    height: data.height ?? data.document?.height ?? null,
  };
}

/**
 * Fetch the signed-in user's threads. Returns `null` when the request fails so callers can
 * fall back to the local cache. The backend responds with `{ threads: [...] }`.
 */
export async function fetchChatThreads(apiBase: string): Promise<RawChatThread[] | null> {
  const res = await fetch(`${apiBase}/api/chat/threads`);
  if (!res.ok) return null;
  const data = await res.json().catch(() => null);
  return normalizeThreadsPayload(data);
}

export async function upsertChatThread(
  apiBase: string,
  session: ChatSession,
  defaults: { modelId: string; systemInstruction: string; temperature: number }
) {
  return fetch(`${apiBase}/api/chat/threads/${encodeURIComponent(session.id)}`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      title: session.title,
      starred: Boolean(session.starred),
      project_id: session.projectId || null,
      model_id: session.modelId || defaults.modelId,
      system_instruction: session.systemInstruction || defaults.systemInstruction,
      temperature: session.temperature ?? defaults.temperature,
      messages: session.messages || [],
    }),
  });
}

export async function deleteChatThread(apiBase: string, threadId: string) {
  return fetch(`${apiBase}/api/chat/threads/${encodeURIComponent(threadId)}`, {
    method: 'DELETE',
  });
}

export async function generateChatTitle(
  apiBase: string,
  messages: Array<{ role: string; content: string }>,
  modelId: string,
  apiKey?: string
): Promise<string | null> {
  const res = await fetch(`${apiBase}/api/chat/generate-title`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      ...(apiKey ? { 'X-API-Key': apiKey } : {}),
    },
    body: JSON.stringify({ messages, model_id: modelId }),
  });
  if (!res.ok) return null;
  const data = await res.json();
  return data.title || null;
}

export async function enhanceChatPrompt(
  apiBase: string,
  prompt: string,
  modelId: string,
  apiKey?: string
): Promise<string | null> {
  const res = await fetch(`${apiBase}/api/chat/enhance-prompt`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      ...(apiKey ? { 'X-API-Key': apiKey } : {}),
    },
    body: JSON.stringify({ prompt, model_id: modelId }),
  });
  if (!res.ok) return null;
  const data = await res.json();
  return data.enhanced_prompt || null;
}

export interface SandboxFileItem {
  file_path: string;
  filename: string;
  size: number;
  modified_at: number;
  extension: string;
  download_url: string;
}

export async function listSandboxFiles(
  apiBase: string = '',
  threadId?: string
): Promise<SandboxFileItem[]> {
  try {
    const q = threadId ? `?thread_id=${encodeURIComponent(threadId)}` : '';
    const res = await fetch(`${apiBase}/api/chat/sandbox/files${q}`);
    if (!res.ok) return [];
    const data = await res.json();
    return Array.isArray(data?.files) ? data.files : [];
  } catch {
    return [];
  }
}

export async function downloadSandboxFile(
  apiBase: string = '',
  filePath: string,
  filename?: string,
  threadId?: string
): Promise<void> {
  const q = new URLSearchParams({ file_path: filePath });
  if (threadId) q.set('thread_id', threadId);
  const targetUrl = `${apiBase}/api/chat/sandbox/download?${q.toString()}`;
  try {
    const res = await fetch(targetUrl);
    if (!res.ok) throw new Error('Download failed');
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = filename || filePath.split('/').pop() || 'download';
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    URL.revokeObjectURL(url);
  } catch (err) {
    // Fallback: direct window navigation
    window.open(targetUrl, '_blank');
  }
}

export async function fetchSandboxFileContent(
  apiBase: string = '',
  filePath: string,
  threadId?: string
): Promise<{ content: string; filename: string; size: number } | null> {
  try {
    const q = new URLSearchParams({ file_path: filePath });
    if (threadId) q.set('thread_id', threadId);
    const res = await fetch(`${apiBase}/api/chat/sandbox/file-content?${q.toString()}`);
    if (!res.ok) return null;
    return await res.json();
  } catch {
    return null;
  }
}

export async function downloadSandboxZip(
  apiBase: string = '',
  threadId?: string
): Promise<void> {
  const q = threadId ? `?thread_id=${encodeURIComponent(threadId)}` : '';
  const targetUrl = `${apiBase}/api/chat/sandbox/download-zip${q}`;
  try {
    const res = await fetch(targetUrl);
    if (!res.ok) throw new Error('Download ZIP failed');
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = 'workspace-artifacts.zip';
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    URL.revokeObjectURL(url);
  } catch (err) {
    window.open(targetUrl, '_blank');
  }
}


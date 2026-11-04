/**
 * @license
 * SPDX-License-Identifier: Apache-2.0
 */

export type Role = 'user' | 'model';

export interface ToolCallState {
  id?: string;
  name?: string;
  args: string;
  input?: any;
  output?: string;
  status: 'calling' | 'executing' | 'completed' | 'error';
}

export interface Citation {
  id: number;
  file_id?: string;
  filename: string;
  chunk_id: number;
  scores?: Record<string, any>;
  score: number;
  content: string;
}

export interface ChatAttachment {
  minio_key: string;
  url: string;
  filename: string;
  mime_type?: string;
  file_size?: number;
}

export interface StorageFileItem {
  id: string; // UUIDv7
  filename: string;
  file_type: 'document' | 'image' | 'code' | 'spreadsheet' | 'presentation' | string;
  mime_type: string;
  extension: string;
  file_size: number;
  minio_key: string;
  thumbnail_key?: string | null;
  status: 'pending' | 'processing' | 'indexed' | 'deleting' | 'deleted' | 'failed' | string;
  chunk_count?: number;
  entity_count?: number;
  width?: number | null;
  height?: number | null;
  caption?: string | null;
  ocr_text?: string | null;
  extracted_metadata?: Record<string, any>;
  created_at: string;
  updated_at?: string | null;
}

export interface Message {
  id: string;
  role: Role;
  content: string;
  thinking?: string;
  toolCalls?: Record<number, ToolCallState>;
  citations?: Citation[];
  attachments?: ChatAttachment[];
  selectedFileIds?: string[];
  timestamp: number;
  modelUsed?: string;
  error?: boolean;
  errorMessage?: string;
  status?: 'sending' | 'sent' | 'delivered' | 'read';
}

export interface ChatSession {
  id: string;
  title: string;
  messages: Message[];
  systemInstruction?: string;
  temperature?: number;
  createdAt: number;
}

export interface ModelConfig {
  systemInstruction: string;
  temperature: number;
  topP?: number;
  topK?: number;
}

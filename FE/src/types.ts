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
  file_id?: string;
  minio_key?: string;
  temp_key?: string;
  url?: string;
  preview_url?: string;
  thumbnail_url?: string | null;
  content_url?: string | null;
  filename: string;
  file_type?: 'document' | 'image' | 'code' | 'spreadsheet' | 'presentation' | string;
  mime_type?: string;
  extension?: string;
  file_size?: number;
  width?: number | null;
  height?: number | null;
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
  thumbnail_url?: string | null;
  content_url?: string | null;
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

export interface ArtifactItem {
  id: string;
  type: 'html' | 'svg' | 'mermaid' | 'markdown' | 'code';
  title: string;
  language?: string;
  content: string;
  messageId?: string;
  version?: number;
}

export interface UpstreamModelItem {
  id: string;
  name: string;
  display_name: string;
  owned_by?: string;
  description?: string;
  supports_thinking?: boolean;
  supports_vision?: boolean;
  is_enabled?: boolean;
  sort_order?: number;
}

export interface ToolCatalogItem {
  name: string;
  label: string;
  category: 'rag_storage' | 'web_research' | 'memory_tasks' | 'utilities' | string;
  category_label: string;
  description: string;
  default_enabled: boolean;
}

export interface SkillItem {
  id: string;
  slug: string;
  name: string;
  description: string;
  icon: string;
  category: string;
  recommended_tools: string[];
  system_prompt: string;
  is_builtin: boolean;
  is_enabled?: boolean;
}

export interface ResponseStyleItem {
  id: string;
  name: string;
  description: string;
  instruction?: string;
}

export interface ProjectItem {
  id: string;
  name: string;
  description?: string;
  color: string;
  icon?: string;
  custom_instructions: string;
  instructions?: string;
  file_ids: string[];
  created_at?: string;
}

export interface SupportedProviderItem {
  id: string;
  name: string;
  default_host: string;
  requires_api_key: boolean;
  description: string;
  key_prefix_hint?: string;
}

export interface ProviderModelItem {
  id: string;
  name: string;
  description?: string;
  supports_vision?: boolean;
  supports_thinking?: boolean;
}

export interface UserConfiguredProviderItem {
  id: string;
  provider: string;
  provider_name: string;
  host: string;
  model: string;
  api_key_masked: string;
  has_api_key: boolean;
  is_active: boolean;
  models_cache?: ProviderModelItem[];
  updated_at?: string;
}

export interface UserLLMSettings {
  has_configured: boolean;
  provider: string;
  host: string;
  model: string;
  api_key_masked: string;
  has_api_key: boolean;
  models_cache?: ProviderModelItem[];
  configured_providers?: UserConfiguredProviderItem[];
  supported_providers: SupportedProviderItem[];
}

export interface AuthSession {
  id: string;
  user_id?: string;
  username?: string;
  email?: string;
  full_name?: string;
  name: string;
  api_key: string;
  key_prefix?: string;
  access_token?: string;
  session_id?: string;
  role: 'admin' | 'user';
  allowed_models: string[];
  default_model: string;
  allowed_tools?: string[];
  allowed_skills?: string[];
  models: UpstreamModelItem[];
  has_llm_configured?: boolean;
  llm_provider?: string;
  llm_model?: string;
}

export interface UserAdminItem {
  id: string;
  username: string;
  email: string;
  full_name: string;
  role: 'admin' | 'user';
  allowed_models: string[];
  default_model?: string;
  allowed_tools?: string[];
  allowed_skills?: string[];
  is_active: boolean;
  failed_login_attempts?: number;
  is_locked?: boolean;
  last_login_at?: string | null;
  created_at?: string | null;
  llm_provider?: string | null;
  llm_host?: string | null;
  llm_model?: string | null;
  llm_api_key_masked?: string | null;
  has_llm_api_key?: boolean;
}

export interface ApiKeyAdminItem {
  id: string;
  name: string;
  key_value: string;
  key_prefix: string;
  role: 'admin' | 'user';
  allowed_models: string[];
  default_model?: string;
  allowed_tools?: string[];
  is_active: boolean;
  usage_count: number;
  last_used_at?: string | null;
  created_at?: string | null;
}

export interface UserMemoryItem {
  id: string;
  category: 'preference' | 'fact' | 'project' | 'contact' | 'note' | string;
  content: string;
  importance: number;
  created_at?: string;
}

export interface DailyTaskItem {
  id: string;
  title: string;
  description?: string | null;
  status: 'todo' | 'in_progress' | 'done' | string;
  priority: 'low' | 'medium' | 'high' | string;
  due_date?: string | null;
  created_at?: string;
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
  artifacts?: ArtifactItem[];
  activeSkills?: string[];
  responseStyle?: string;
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
  pinned?: boolean;
  starred?: boolean;
  projectId?: string;
  modelId?: string;
  thinkingMode?: boolean;
  enabledTools?: string[];
  activeSkillIds?: string[];
  responseStyle?: string;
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

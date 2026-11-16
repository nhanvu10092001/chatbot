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
  /** Structural locator, e.g. "p.3-4", "slide 5", "sheet:Revenue", "L10-42" */
  locator?: string;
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
  status: 'queued' | 'pending' | 'processing' | 'indexed' | 'deleting' | 'deleted' | 'failed' | string;
  chunk_count?: number;
  entity_count?: number;
  width?: number | null;
  height?: number | null;
  caption?: string | null;
  ocr_text?: string | null;
  extracted_metadata?: Record<string, any>;
  scope_type?: 'global' | 'thread';
  thread_id?: string | null;
  created_at: string;
  updated_at?: string | null;
}

export interface ArtifactItem {
  id: string;
  type: 'html' | 'svg' | 'mermaid' | 'markdown' | 'code' | string;
  title: string;
  language?: string;
  content: string;
  messageId?: string;
  version?: number;
  filePath?: string;
  source?: 'tag' | 'sandbox' | 'tool';
  size?: number;
}

export interface ModelItem {
  id: string;
  name?: string;
  display_name: string;
  description?: string;
  supports_thinking?: boolean;
  supports_vision?: boolean;
  supports_tools?: boolean;
  owned_by?: string;
  is_enabled?: boolean;
  sort_order?: number;
}

export type UpstreamModelItem = ModelItem;

export interface AdminOverviewStats {
  total_users: number;
  active_users: number;
  locked_users: number;
  total_files: number;
  storage_size_bytes: number;
  total_tools: number;
  total_skills: number;
  [key: string]: any;
}

export interface ToolCatalogItem {
  name: string;
  label: string;
  category: 'rag_storage' | 'web_research' | 'memory_tasks' | 'utilities' | string;
  category_label: string;
  description: string;
  default_enabled: boolean;
  is_custom_mcp?: boolean;
  mcp_server_id?: string;
}

export interface MCPToolItem {
  name: string;
  description?: string;
  input_schema?: Record<string, any>;
  is_enabled: boolean;
}

export interface UserMCPServerItem {
  id: string;
  user_id: string;
  name: string;
  description?: string | null;
  transport_type: 'sse' | 'http' | 'streamable_http' | 'stdio' | string;
  url?: string | null;
  command?: string | null;
  args?: string[];
  headers?: Record<string, string>;
  is_active: boolean;
  status: 'connected' | 'error' | 'disconnected' | string;
  last_error?: string | null;
  tools_cache: MCPToolItem[];
  tools_count: number;
  created_at?: string | null;
  updated_at?: string | null;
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

export type AgentStepType = 'thinking' | 'tool_call';

export interface ThinkingStep {
  id: string;
  type: 'thinking';
  content: string;
  status: 'streaming' | 'completed';
  startTime?: number;
  endTime?: number;
}

export interface ToolCallStep {
  id: string;
  type: 'tool_call';
  toolIndex?: number;
  toolCall: ToolCallState;
  status: 'calling' | 'executing' | 'completed' | 'error';
}

export type AgentStep = ThinkingStep | ToolCallStep;

export interface Message {
  id: string;
  session_id?: string;
  role: Role;
  content: string;
  thinking?: string;
  toolCalls?: Record<number, ToolCallState>;
  agentSteps?: AgentStep[];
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
}

export interface IntegrationAppItem {
  app_name: string;
  display_name: string;
  category: string;
  description: string;
  icon: string;
  is_connected: boolean;
  account_identifier?: string;
  connected_at?: string;
  status?: string;
}

export interface ThreadFileItem {
  id?: string;
  thread_file_id: string;
  thread_id: string;
  file_id: string;
  is_active: boolean;
  attached_at: string | null;
  filename: string;
  file_type: string;
  mime_type: string;
  extension?: string;
  file_size: number;
  status: string;
  scope_type: 'global' | 'thread';
  thumbnail_url?: string | null;
  content_url?: string | null;
}

export interface ConnectAccountResponse {
  auth_url?: string;
  connection_id?: string;
  status: string;
  message?: string;
}

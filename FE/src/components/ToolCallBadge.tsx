import React, { useState } from 'react';
import { ChevronDown, ChevronRight, Loader2, Check, AlertCircle, Eye, Download } from 'lucide-react';
import { ToolCallState, ArtifactItem } from '../types';
import { downloadSandboxFile } from '../api/workspaceApi';

interface ToolCallBadgeProps {
  toolCall: ToolCallState;
  onOpenArtifact?: (artifact: ArtifactItem) => void;
  apiBase?: string;
  threadId?: string;
}

export const ToolCallBadge: React.FC<ToolCallBadgeProps> = ({
  toolCall,
  onOpenArtifact,
  apiBase,
  threadId,
}) => {
  const [isOpen, setIsOpen] = useState(false);

  if (!toolCall) return null;

  const formatToolName = (name?: string) => {
    if (!name) return 'Running tool…';
    if (name === 'search_documents') return 'Searched documents';
    if (name === 'list_indexed_documents') return 'Listed indexed files';
    if (name === 'get_document_chunks') return 'Read document passages';
    if (name === 'search_similar_images') return 'Searched visually similar images';
    if (name === 'search_images_by_text') return 'Searched images by text';
    if (name === 'inspect_image') return 'Inspected image with Vision';
    if (name === 'search_web') return 'Searched the web';
    if (name === 'read_webpage') return 'Read webpage content';
    if (name === 'get_weather') return 'Checked live weather';
    if (name === 'get_current_time') return 'Checked current date & time';
    if (name === 'get_youtube_transcript') return 'Fetched YouTube transcript';
    if (name === 'python_calculator') return 'Ran Python calculation';
    if (name === 'execute_python') return 'Executed Python in sandbox';
    if (name === 'write_todos') return 'Updated task plan (todos)';
    if (name === 'ls') return 'Listed sandbox files';
    if (name === 'read_file') return 'Read sandbox file';
    if (name === 'write_file') return 'Wrote sandbox file';
    if (name === 'edit_file') return 'Edited sandbox file';
    if (name === 'task') return 'Delegated to subagent';
    if (name === 'save_memory') return 'Saved to memory';
    if (name === 'search_memories') return 'Searched personal memories';
    if (name === 'delete_memory') return 'Deleted memory';
    if (name === 'manage_daily_tasks') return 'Updated daily tasks';
    if (name === 'generate_daily_briefing') return 'Compiled daily briefing';
    return name;
  };

  const getQueryPreview = (): string => {
    if (toolCall.input) {
      if (typeof toolCall.input === 'string') return toolCall.input;
      if (typeof toolCall.input === 'object') {
        if (toolCall.input.query) {
          const filter = toolCall.input.filename_filter ? ` [${toolCall.input.filename_filter}]` : '';
          return `${toolCall.input.query}${filter}`;
        }
        if (toolCall.input.url) return String(toolCall.input.url);
        if (toolCall.input.video_url_or_id) return String(toolCall.input.video_url_or_id);
        if (toolCall.input.city) return String(toolCall.input.city);
        if (toolCall.input.expression_or_code) return String(toolCall.input.expression_or_code);
        if (toolCall.input.file_path) return String(toolCall.input.file_path);
        if (toolCall.input.code) return String(toolCall.input.code).split('\n')[0];
        if (Array.isArray(toolCall.input.todos)) {
          return `${toolCall.input.todos.length} task(s)`;
        }
        if (toolCall.input.subagent_type) {
          return `${toolCall.input.subagent_type}: ${toolCall.input.description || ''}`;
        }
        if (toolCall.input.content) return String(toolCall.input.content);
        if (toolCall.input.action) {
          const t = toolCall.input.title ? `: ${toolCall.input.title}` : '';
          return `${toolCall.input.action}${t}`;
        }
        if (toolCall.input.filename) {
          return `${toolCall.input.filename} (offset=${toolCall.input.offset ?? 0})`;
        }
        if (toolCall.input.status_filter) {
          return `status=${toolCall.input.status_filter}`;
        }
      }
      return JSON.stringify(toolCall.input);
    }
    if (toolCall.args) {
      try {
        const parsed = JSON.parse(toolCall.args);
        if (parsed.query) {
          const filter = parsed.filename_filter ? ` [${parsed.filename_filter}]` : '';
          return `${parsed.query}${filter}`;
        }
        if (parsed.filename) return parsed.filename;
      } catch {
        // Fallback to raw streamed args string if incomplete JSON
      }
      return toolCall.args;
    }
    return '';
  };

  const queryPreview = getQueryPreview();

  const isFileTool = toolCall.name === 'write_file' || toolCall.name === 'edit_file';
  let extractedFilePath = '';
  let extractedContent = '';
  if (isFileTool && toolCall.input && typeof toolCall.input === 'object') {
    extractedFilePath = (toolCall.input as any).file_path || (toolCall.input as any).filename || '';
    extractedContent = typeof (toolCall.input as any).content === 'string' ? (toolCall.input as any).content : '';
  }

  const cleanPath = extractedFilePath.replace(/^[./\\]+/, '');
  const filename = cleanPath.split('/').pop() || cleanPath;
  const ext = filename.includes('.') ? filename.split('.').pop()?.toLowerCase() || '' : '';
  let artType = 'code';
  if (ext === 'md' || ext === 'markdown') artType = 'markdown';
  else if (ext === 'html' || ext === 'htm') artType = 'html';
  else if (ext === 'svg') artType = 'svg';
  else if (ext === 'mmd' || ext === 'mermaid') artType = 'mermaid';

  const fileArtifact: ArtifactItem | null = cleanPath
    ? {
        id: `sandbox-${cleanPath}`,
        title: filename,
        type: artType,
        language: ext,
        content: extractedContent,
        filePath: cleanPath,
        source: 'sandbox',
        size: extractedContent ? extractedContent.length : undefined,
      }
    : null;

  return (
    <div className="rounded-lg border border-[#E5E0D6] bg-white/75 overflow-hidden text-xs max-w-full font-sans">
      <button
        type="button"
        onClick={() => setIsOpen(!isOpen)}
        className="w-full flex items-center justify-between px-3 py-1.5 text-left text-[#3d3a35] hover:bg-[#FAF9F5] transition-colors focus:outline-none cursor-pointer"
      >
        <div className="flex items-center gap-2 min-w-0 pr-2">
          {toolCall.status === 'completed' ? (
            <Check className="w-3.5 h-3.5 text-[#8a8780] shrink-0" />
          ) : toolCall.status === 'error' ? (
            <AlertCircle className="w-3.5 h-3.5 text-[#b53333] shrink-0" />
          ) : (
            <Loader2 className="w-3.5 h-3.5 text-[#c96442] animate-spin shrink-0" />
          )}

          <span className="font-medium text-[#141413] truncate">
            {formatToolName(toolCall.name)}
          </span>

          {queryPreview && (
            <span className="text-[#8a8780] font-mono truncate text-[11px] max-w-[160px] sm:max-w-[280px]">
              {queryPreview}
            </span>
          )}
        </div>

        <div className="flex items-center gap-1.5 shrink-0 text-[#8a8780]">
          {fileArtifact && (
            <div
              className="flex items-center gap-1 mr-1"
              onClick={(e) => e.stopPropagation()}
            >
              {onOpenArtifact && (
                <button
                  type="button"
                  onClick={() => onOpenArtifact(fileArtifact)}
                  className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded text-[11px] font-medium bg-[#FAF9F5] hover:bg-[#EAE4D3] text-[#c96442] border border-[#E5E0D6] transition cursor-pointer"
                  title="Mở trong bảng Artifact"
                >
                  <Eye className="size-3" />
                  <span className="hidden sm:inline">Artifact</span>
                </button>
              )}
              <button
                type="button"
                onClick={() => downloadSandboxFile(apiBase || '', cleanPath, filename, threadId)}
                className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded text-[11px] font-medium bg-[#FAF9F5] hover:bg-[#EAE4D3] text-[#5b5950] border border-[#E5E0D6] transition cursor-pointer"
                title="Tải file về máy"
              >
                <Download className="size-3" />
                <span className="hidden sm:inline">Tải</span>
              </button>
            </div>
          )}
          {isOpen ? <ChevronDown className="w-3.5 h-3.5" /> : <ChevronRight className="w-3.5 h-3.5" />}
        </div>
      </button>

      {isOpen && (
        <div className="px-3 py-2 border-t border-[#E5E0D6] bg-[#FAF9F5] font-mono text-[11px] text-[#3d3a35] space-y-1.5">
          <div className="flex justify-between items-center text-[#8a8780] text-[10px] font-sans font-medium">
            <span>Request</span>
            <span className="font-mono">{toolCall.name || 'tool'}</span>
          </div>
          <pre className="p-2.5 bg-[#1e1e1c] text-[#ecebe4] rounded-lg overflow-x-auto whitespace-pre-wrap break-all leading-relaxed text-[10.5px]">
            {toolCall.input
              ? JSON.stringify(toolCall.input, null, 2)
              : toolCall.args || '(Streaming arguments...)'}
          </pre>
          {toolCall.output && (
            <>
              <div className="flex justify-between items-center text-[#8a8780] text-[10px] font-sans font-medium mt-1.5">
                <span>Response</span>
              </div>
              <pre className="p-2.5 bg-[#1e1e1c] text-[#d5cfc0] rounded-lg overflow-x-auto whitespace-pre-wrap break-all leading-relaxed text-[10.5px] max-h-56 overflow-y-auto">
                {toolCall.output}
              </pre>
            </>
          )}
        </div>
      )}
    </div>
  );
};

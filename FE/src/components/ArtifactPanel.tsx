/**
 * @license
 * SPDX-License-Identifier: Apache-2.0
 */

import React, { useState, useEffect, useMemo, useRef } from 'react';
import {
  X,
  Code2,
  Eye,
  Copy,
  Check,
  Download,
  Maximize2,
  Minimize2,
  Layers,
  Sparkle,
  Archive,
  Loader2,
  HardDrive,
} from 'lucide-react';
import { ArtifactItem } from '../types';
import MarkdownRenderer from './MarkdownRenderer';
import { downloadSandboxFile, downloadSandboxZip, fetchSandboxFileContent } from '../api/workspaceApi';

interface ArtifactPanelProps {
  artifact: ArtifactItem | null;
  allArtifacts: ArtifactItem[];
  onSelectArtifact: (art: ArtifactItem) => void;
  onClose: () => void;
  apiBase?: string;
  threadId?: string;
  onDownloadZip?: () => void;
}

export default function ArtifactPanel({
  artifact,
  allArtifacts,
  onSelectArtifact,
  onClose,
  apiBase = '',
  threadId,
  onDownloadZip,
}: ArtifactPanelProps) {
  const [viewMode, setViewMode] = useState<'preview' | 'code'>('preview');
  const [copied, setCopied] = useState(false);
  const [isFullscreen, setIsFullscreen] = useState(false);
  const [content, setContent] = useState<string>(artifact?.content || '');
  const [isLoadingContent, setIsLoadingContent] = useState(false);
  const prevArtifactIdRef = useRef<string | null>(null);

  const ext = useMemo(() => {
    const raw = (artifact?.language || artifact?.filePath || artifact?.title || '').toLowerCase();
    const clean = raw.split('/').pop() || raw;
    const parts = clean.split('.');
    return parts.length > 1 ? parts.pop() || '' : clean.replace(/^\./, '');
  }, [artifact?.language, artifact?.filePath, artifact?.title]);

  const isHtml = artifact?.type === 'html' || ext === 'html' || ext === 'htm';
  const isSvg = artifact?.type === 'svg' || ext === 'svg';
  const isMermaid = artifact?.type === 'mermaid' || ext === 'mermaid' || ext === 'mmd';
  const isMarkdown = artifact?.type === 'markdown' || ext === 'md' || ext === 'markdown';

  const canPreview = isHtml || isSvg || isMermaid || isMarkdown;

  useEffect(() => {
    if (!artifact) return;

    // Only reset viewMode when actually switching to a different artifact
    if (prevArtifactIdRef.current !== artifact.id) {
      prevArtifactIdRef.current = artifact.id;
      setViewMode(canPreview ? 'preview' : 'code');
    }

    if (artifact.content) {
      setContent(artifact.content);
      setIsLoadingContent(false);
    } else if (artifact.filePath) {
      // Lazy fetch sandbox file content if not already in memory
      setIsLoadingContent(true);
      fetchSandboxFileContent(apiBase, artifact.filePath, threadId)
        .then((res) => {
          if (res && typeof res.content === 'string') {
            setContent(res.content);
          }
        })
        .finally(() => {
          setIsLoadingContent(false);
        });
    } else {
      setContent('');
    }
  }, [artifact?.id, artifact?.filePath, artifact?.content, canPreview, apiBase, threadId]);

  if (!artifact) return null;

  const handleCopy = () => {
    navigator.clipboard.writeText(content);
    setCopied(true);
    setTimeout(() => setCopied(false), 1800);
  };

  const handleDownload = () => {
    if (artifact.filePath) {
      downloadSandboxFile(apiBase, artifact.filePath, artifact.title, threadId);
      return;
    }
    const extMap: Record<string, string> = {
      html: 'html',
      svg: 'svg',
      mermaid: 'mmd',
      markdown: 'md',
      code: artifact.language || 'txt',
    };
    const ext = extMap[artifact.type] || 'txt';
    const safeName =
      artifact.title
        .toLowerCase()
        .replace(/[^a-z0-9\-_]+/g, '-')
        .replace(/^-|-$/g, '') || 'claude-artifact';
    const blob = new Blob([content], { type: 'text/plain;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `${safeName}.${ext}`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const handleDownloadAllZip = () => {
    if (onDownloadZip) {
      onDownloadZip();
    } else {
      downloadSandboxZip(apiBase, threadId);
    }
  };

  const buildPreviewSrcDoc = () => {
    if (isHtml) {
      if (content.toLowerCase().includes('<html')) {
        return content;
      }
      return `<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<script src="https://cdn.tailwindcss.com"></script>
<style>body { font-family: system-ui, -apple-system, sans-serif; margin: 0; padding: 16px; background: #FAF9F5; color: #141413; }</style>
</head>
<body>
${content}
</body>
</html>`;
    }

    if (isMermaid) {
      return `<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8" />
<script type="module">
  import mermaid from 'https://cdn.jsdelivr.net/npm/mermaid@11/dist/mermaid.esm.min.mjs';
  mermaid.initialize({ startOnLoad: true, theme: 'neutral' });
</script>
<style>
  body { margin: 0; padding: 24px; background: #FAF9F5; display: flex; justify-content: center; align-items: center; min-height: 90vh; font-family: sans-serif; }
</style>
</head>
<body>
  <pre class="mermaid">
${content.replace(/</g, '&lt;').replace(/>/g, '&gt;')}
  </pre>
</body>
</html>`;
    }

    return '';
  };

  return (
    <aside
      className={`${
        isFullscreen
          ? 'fixed inset-0 z-50 w-full'
          : 'w-full lg:w-[46%] xl:w-[48%] shrink-0 border-l border-[#DCD4C2]'
      } flex flex-col bg-[#FAF9F5] h-full overflow-hidden transition-all font-sans`}
      id="claude-artifact-panel"
    >
      {/* Top Artifact Header */}
      <div className="flex items-center justify-between px-4 py-2.5 bg-[#F5F4ED] border-b border-[#E5E0D6] shrink-0 gap-2">
        <div className="flex items-center gap-2 min-w-0 flex-1">
          <span
            className={`flex size-7 shrink-0 items-center justify-center rounded-lg ${
              artifact.source === 'sandbox'
                ? 'bg-[#2c6e49]/15 text-[#2c6e49]'
                : 'bg-[#c96442]/15 text-[#c96442]'
            }`}
          >
            {artifact.source === 'sandbox' ? (
              <HardDrive className="size-3.5" />
            ) : (
              <Sparkle className="size-3.5 fill-[#c96442]" />
            )}
          </span>
          <div className="min-w-0 flex-1">
            <div className="text-xs font-medium text-[#141413] truncate flex items-center gap-1.5">
              <span>{artifact.title}</span>
              {artifact.source === 'sandbox' && (
                <span className="text-[9.5px] px-1.5 py-0.2 rounded bg-[#2c6e49]/10 text-[#2c6e49] font-medium shrink-0">
                  sandbox
                </span>
              )}
            </div>
            <div className="text-[10px] font-mono uppercase text-[#8a8780]">
              {artifact.type} {artifact.language ? `• ${artifact.language}` : ''}
              {artifact.filePath ? ` • ${artifact.filePath}` : ''}
            </div>
          </div>
        </div>

        {/* Version / Multiple Artifacts Switcher */}
        {allArtifacts.length > 1 && (
          <div className="flex items-center gap-1">
            <Layers className="size-3.5 text-[#8a8780]" />
            <select
              value={artifact.id}
              onChange={(e) => {
                const found = allArtifacts.find((a) => a.id === e.target.value);
                if (found) onSelectArtifact(found);
              }}
              className="text-xs bg-white border border-[#DCD4C2] rounded-lg px-2 py-1 text-[#141413] max-w-[140px] truncate"
            >
              {allArtifacts.map((a, idx) => (
                <option key={a.id} value={a.id}>
                  #{idx + 1}: {a.title} {a.source === 'sandbox' ? '(file)' : ''}
                </option>
              ))}
            </select>
          </div>
        )}

        {/* Preview / Code Segmented Toggle */}
        {canPreview && (
          <div className="flex items-center bg-[#EAE4D3] p-0.5 rounded-lg border border-[#DCD4C2] shrink-0">
            <button
              type="button"
              onClick={() => setViewMode('preview')}
              className={`flex items-center gap-1.5 px-3 py-1 rounded-md text-xs font-medium transition cursor-pointer ${
                viewMode === 'preview'
                  ? 'bg-white text-[#141413] shadow-xs font-semibold'
                  : 'text-[#5b5950] hover:text-[#141413] hover:bg-white/40'
              }`}
            >
              <Eye className="size-3.5" />
              <span>Preview</span>
            </button>
            <button
              type="button"
              onClick={() => setViewMode('code')}
              className={`flex items-center gap-1.5 px-3 py-1 rounded-md text-xs font-medium transition cursor-pointer ${
                viewMode === 'code'
                  ? 'bg-white text-[#141413] shadow-xs font-semibold'
                  : 'text-[#5b5950] hover:text-[#141413] hover:bg-white/40'
              }`}
            >
              <Code2 className="size-3.5" />
              <span>Code</span>
            </button>
          </div>
        )}

        <div className="flex items-center gap-1">
          <button
            type="button"
            onClick={() => setIsFullscreen((v) => !v)}
            className="p-1.5 rounded-lg text-[#5b5950] hover:text-[#141413] hover:bg-[#EAE4D3] transition cursor-pointer"
            title={isFullscreen ? 'Exit fullscreen' : 'Fullscreen'}
          >
            {isFullscreen ? <Minimize2 className="size-4" /> : <Maximize2 className="size-4" />}
          </button>
          <button
            type="button"
            onClick={onClose}
            className="p-1.5 rounded-lg text-[#5b5950] hover:text-[#141413] hover:bg-[#EAE4D3] transition cursor-pointer"
            title="Close Artifact"
          >
            <X className="size-4" />
          </button>
        </div>
      </div>

      {/* Main Content Area */}
      <div className="flex-1 overflow-auto relative bg-white">
        {isLoadingContent ? (
          <div className="w-full h-full flex flex-col items-center justify-center p-8 text-[#8a8780] gap-2">
            <Loader2 className="size-5 text-[#c96442] animate-spin" />
            <span className="text-xs">Đang tải nội dung file từ Sandbox...</span>
          </div>
        ) : viewMode === 'preview' && canPreview ? (
          isHtml || isMermaid ? (
            <iframe
              title={artifact.title}
              srcDoc={buildPreviewSrcDoc()}
              sandbox="allow-scripts"
              className="w-full h-full border-0 bg-[#FAF9F5]"
            />
          ) : isSvg ? (
            <div
              className="w-full h-full flex items-center justify-center p-6 bg-[#FAF9F5] overflow-auto"
              dangerouslySetInnerHTML={{ __html: content }}
            />
          ) : (
            <div className="p-6 max-w-3xl mx-auto">
              <MarkdownRenderer content={content} />
            </div>
          )
        ) : (
          <div className="min-h-full bg-[#191918] text-[#ecebe4] p-4 font-mono text-xs leading-relaxed overflow-x-auto">
            <pre className="m-0">
              <code>{content || '(File trống)'}</code>
            </pre>
          </div>
        )}
      </div>

      {/* Bottom Action Footer */}
      <div className="flex items-center justify-between px-4 py-2.5 bg-[#F5F4ED] border-t border-[#E5E0D6] shrink-0 text-xs">
        <span className="text-[11px] text-[#8a8780] font-mono">
          {content.split('\n').length} lines • {content.length} chars
          {artifact.size ? ` (${artifact.size} B)` : ''}
        </span>
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={handleCopy}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-white hover:bg-[#EAE4D3] border border-[#DCD4C2] text-[#141413] font-medium transition cursor-pointer"
          >
            {copied ? (
              <>
                <Check className="size-3.5 text-[#2c6e49]" />
                <span>Copied</span>
              </>
            ) : (
              <>
                <Copy className="size-3.5" />
                <span>Copy</span>
              </>
            )}
          </button>
          <button
            type="button"
            onClick={handleDownload}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-[#c96442] hover:bg-[#b1573a] text-white font-medium transition cursor-pointer"
            title="Tải file này về máy"
          >
            <Download className="size-3.5" />
            <span>Tải file</span>
          </button>
          <button
            type="button"
            onClick={handleDownloadAllZip}
            className="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg bg-white hover:bg-[#EAE4D3] border border-[#DCD4C2] text-[#3d3a35] font-medium transition cursor-pointer"
            title="Tải toàn bộ files trong Sandbox dưới dạng .ZIP"
          >
            <Archive className="size-3.5 text-[#c96442]" />
            <span className="hidden sm:inline">Tải tất cả (.zip)</span>
          </button>
        </div>
      </div>
    </aside>
  );
}

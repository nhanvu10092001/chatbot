/**
 * @license
 * SPDX-License-Identifier: Apache-2.0
 */

import React, { useState, useEffect } from 'react';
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
} from 'lucide-react';
import { ArtifactItem } from '../types';
import MarkdownRenderer from './MarkdownRenderer';

interface ArtifactPanelProps {
  artifact: ArtifactItem | null;
  allArtifacts: ArtifactItem[];
  onSelectArtifact: (art: ArtifactItem) => void;
  onClose: () => void;
}

export default function ArtifactPanel({
  artifact,
  allArtifacts,
  onSelectArtifact,
  onClose,
}: ArtifactPanelProps) {
  const [viewMode, setViewMode] = useState<'preview' | 'code'>('preview');
  const [copied, setCopied] = useState(false);
  const [isFullscreen, setIsFullscreen] = useState(false);

  const canPreview =
    artifact?.type === 'html' ||
    artifact?.type === 'svg' ||
    artifact?.type === 'mermaid' ||
    artifact?.type === 'markdown';

  useEffect(() => {
    if (artifact) {
      setViewMode(canPreview ? 'preview' : 'code');
    }
  }, [artifact?.id, artifact?.type, canPreview]);

  if (!artifact) return null;

  const handleCopy = () => {
    navigator.clipboard.writeText(artifact.content);
    setCopied(true);
    setTimeout(() => setCopied(false), 1800);
  };

  const handleDownload = () => {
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
    const blob = new Blob([artifact.content], { type: 'text/plain;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `${safeName}.${ext}`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const buildPreviewSrcDoc = () => {
    if (artifact.type === 'html') {
      if (artifact.content.toLowerCase().includes('<html')) {
        return artifact.content;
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
${artifact.content}
</body>
</html>`;
    }

    if (artifact.type === 'mermaid') {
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
${artifact.content.replace(/</g, '&lt;').replace(/>/g, '&gt;')}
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
          <span className="flex size-7 shrink-0 items-center justify-center rounded-lg bg-[#c96442]/15 text-[#c96442]">
            <Sparkle className="size-3.5 fill-[#c96442]" />
          </span>
          <div className="min-w-0 flex-1">
            <div className="text-xs font-medium text-[#141413] truncate">
              {artifact.title}
            </div>
            <div className="text-[10px] font-mono uppercase text-[#8a8780]">
              {artifact.type} {artifact.language ? `• ${artifact.language}` : ''}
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
                  #{idx + 1}: {a.title}
                </option>
              ))}
            </select>
          </div>
        )}

        {/* Preview / Code Segmented Toggle */}
        {canPreview && (
          <div className="flex items-center bg-[#EAE4D3] p-0.5 rounded-lg border border-[#DCD4C2]">
            <button
              type="button"
              onClick={() => setViewMode('preview')}
              className={`flex items-center gap-1 px-2.5 py-1 rounded-md text-xs font-medium transition cursor-pointer ${
                viewMode === 'preview'
                  ? 'bg-white text-[#141413] shadow-2xs'
                  : 'text-[#5b5950] hover:text-[#141413]'
              }`}
            >
              <Eye className="size-3.5" />
              <span>Preview</span>
            </button>
            <button
              type="button"
              onClick={() => setViewMode('code')}
              className={`flex items-center gap-1 px-2.5 py-1 rounded-md text-xs font-medium transition cursor-pointer ${
                viewMode === 'code'
                  ? 'bg-white text-[#141413] shadow-2xs'
                  : 'text-[#5b5950] hover:text-[#141413]'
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
        {viewMode === 'preview' && canPreview ? (
          artifact.type === 'html' || artifact.type === 'mermaid' ? (
            <iframe
              title={artifact.title}
              srcDoc={buildPreviewSrcDoc()}
              sandbox="allow-scripts"
              className="w-full h-full border-0 bg-[#FAF9F5]"
            />
          ) : artifact.type === 'svg' ? (
            <div
              className="w-full h-full flex items-center justify-center p-6 bg-[#FAF9F5] overflow-auto"
              dangerouslySetInnerHTML={{ __html: artifact.content }}
            />
          ) : (
            <div className="p-6 max-w-3xl mx-auto">
              <MarkdownRenderer content={artifact.content} />
            </div>
          )
        ) : (
          <div className="min-h-full bg-[#191918] text-[#ecebe4] p-4 font-mono text-xs leading-relaxed overflow-x-auto">
            <pre className="m-0">
              <code>{artifact.content}</code>
            </pre>
          </div>
        )}
      </div>

      {/* Bottom Action Footer */}
      <div className="flex items-center justify-between px-4 py-2.5 bg-[#F5F4ED] border-t border-[#E5E0D6] shrink-0 text-xs">
        <span className="text-[11px] text-[#8a8780] font-mono">
          {artifact.content.split('\n').length} lines • {artifact.content.length} chars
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
          >
            <Download className="size-3.5" />
            <span>Download</span>
          </button>
        </div>
      </div>
    </aside>
  );
}

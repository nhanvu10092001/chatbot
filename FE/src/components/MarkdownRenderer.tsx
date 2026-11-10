/**
 * @license
 * SPDX-License-Identifier: Apache-2.0
 */

import React, { useState, useMemo } from 'react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import remarkBreaks from 'remark-breaks';
import remarkMath from 'remark-math';
import rehypeKatex from 'rehype-katex';
import { Check, Copy, Sparkles, Code2, Eye, Layers } from 'lucide-react';
import { Citation, ArtifactItem } from '../types';
import { withAuthUrl } from '../authClient';

interface MarkdownRendererProps {
  content: string;
  citations?: Citation[];
  onCitationClick?: (citation: Citation) => void;
  onOpenArtifact?: (artifact: ArtifactItem) => void;
  apiBase?: string;
}

/**
 * Extracts <artifact ...>...</artifact> blocks from assistant prose,
 * replacing them with markdown placeholders or rendering them as interactive cards.
 */
export function extractArtifactsFromContent(content: string): {
  cleanedContent: string;
  artifacts: ArtifactItem[];
} {
  const artifacts: ArtifactItem[] = [];
  if (!content || !content.includes('<artifact')) {
    return { cleanedContent: content, artifacts };
  }

  // Match closed <artifact ...>...</artifact>
  const closedRegex = /<artifact\s+([^>]+)>([\s\S]*?)<\/artifact>/gi;
  let idx = 0;

  let cleaned = content.replace(closedRegex, (_fullMatch, attrStr: string, innerCode: string) => {
    idx += 1;
    const idMatch = attrStr.match(/id=["']([^"']+)["']/i);
    const typeMatch = attrStr.match(/type=["']([^"']+)["']/i);
    const titleMatch = attrStr.match(/title=["']([^"']+)["']/i);
    const langMatch = attrStr.match(/language=["']([^"']+)["']/i);

    const art: ArtifactItem = {
      id: idMatch ? idMatch[1] : `artifact-${idx}`,
      type: (typeMatch ? typeMatch[1].toLowerCase() : 'code') as ArtifactItem['type'],
      title: titleMatch ? titleMatch[1] : `Artifact ${idx}`,
      language: langMatch ? langMatch[1] : typeMatch ? typeMatch[1].toLowerCase() : 'text',
      content: innerCode.trim(),
    };
    artifacts.push(art);
    return `\n\n\`\`\`claude-artifact\n${JSON.stringify(art)}\n\`\`\`\n\n`;
  });

  // Also handle an unclosed streaming <artifact ...> at the end
  const openIdx = cleaned.indexOf('<artifact ');
  if (openIdx !== -1 && cleaned.indexOf('</artifact>', openIdx) === -1) {
    const tagEnd = cleaned.indexOf('>', openIdx);
    if (tagEnd !== -1) {
      const attrStr = cleaned.slice(openIdx + 10, tagEnd);
      const innerCode = cleaned.slice(tagEnd + 1);
      idx += 1;
      const idMatch = attrStr.match(/id=["']([^"']+)["']/i);
      const typeMatch = attrStr.match(/type=["']([^"']+)["']/i);
      const titleMatch = attrStr.match(/title=["']([^"']+)["']/i);
      const langMatch = attrStr.match(/language=["']([^"']+)["']/i);

      const art: ArtifactItem = {
        id: idMatch ? idMatch[1] : `streaming-artifact-${idx}`,
        type: (typeMatch ? typeMatch[1].toLowerCase() : 'code') as ArtifactItem['type'],
        title: titleMatch ? `${titleMatch[1]} (Streaming…)` : `Artifact ${idx}`,
        language: langMatch ? langMatch[1] : 'text',
        content: innerCode.trim(),
      };
      artifacts.push(art);
      cleaned =
        cleaned.slice(0, openIdx) +
        `\n\n\`\`\`claude-artifact\n${JSON.stringify(art)}\n\`\`\`\n\n`;
    }
  }

  return { cleanedContent: cleaned, artifacts };
}

export default function MarkdownRenderer({
  content,
  citations,
  onCitationClick,
  onOpenArtifact,
  apiBase = '',
}: MarkdownRendererProps) {
  const { citationsMap, citationsList } = useMemo(() => {
    const map = new Map<string | number, Citation>();
    const list: Citation[] = Array.isArray(citations) ? citations : [];

    list.forEach((c, index) => {
      // Map by numeric id & string id
      if (c.id !== undefined && c.id !== null) {
        map.set(Number(c.id), c);
        map.set(String(c.id), c);
      }
      // Map by chunk_id
      if (c.chunk_id !== undefined && c.chunk_id !== null) {
        map.set(`chunk-${c.chunk_id}`, c);
        if (!map.has(Number(c.chunk_id))) {
          map.set(Number(c.chunk_id), c);
        }
      }
      // Sequential index fallback (e.g. 1st citation -> [1], 2nd -> [2])
      const seqIndex = index + 1;
      if (!map.has(seqIndex)) {
        map.set(seqIndex, c);
      }
      map.set(`idx-${seqIndex}`, c);
    });

    return { citationsMap: map, citationsList: list };
  }, [citations]);

  const { cleanedContent } = useMemo(() => extractArtifactsFromContent(content), [content]);

  const renderWithCitations = (children: React.ReactNode): React.ReactNode => {
    if (citationsList.length === 0 && !onCitationClick) return children;

    const processNode = (node: React.ReactNode, keyPrefix: string): React.ReactNode => {
      if (typeof node === 'string') {
        const parts = node.split(/(\[\d+\])/g);
        if (parts.length === 1) return node;

        return parts.map((part, idx) => {
          const match = part.match(/^\[(\d+)\]$/);
          if (match) {
            const citId = parseInt(match[1], 10);
            const cit =
              citationsMap.get(citId) ||
              citationsMap.get(String(citId)) ||
              citationsList.find((c) => Number(c.id) === citId) ||
              citationsList.find((c) => Number(c.chunk_id) === citId) ||
              (citId >= 1 && citId <= citationsList.length ? citationsList[citId - 1] : undefined) ||
              (citationsList.length > 0 ? citationsList[0] : undefined);

            const resolvedCitation: Citation = cit || {
              id: citId,
              filename: 'Source Document',
              chunk_id: citId,
              score: 1.0,
              content: `Source passage reference [${citId}].`,
            };

            return (
              <button
                key={`${keyPrefix}-cit-${citId}-${idx}`}
                type="button"
                onClick={(e) => {
                  e.stopPropagation();
                  if (onCitationClick) {
                    onCitationClick(resolvedCitation);
                  }
                }}
                title={
                  cit
                    ? `${cit.filename || 'Source'} (Score: ${typeof cit.score === 'number' ? (cit.score * 100).toFixed(0) : '100'}%) - Click to inspect source`
                    : `Source [${citId}] - Click to inspect`
                }
                className="inline-flex items-center justify-center font-sans text-[10.5px] font-semibold px-1.5 py-0.5 mx-0.5 rounded bg-[#EAE4D3] dark:bg-zinc-800 text-[#3d3a35] dark:text-zinc-200 hover:bg-[#c96442] hover:text-white dark:hover:bg-[#c96442] dark:hover:text-white transition-all cursor-pointer align-baseline shadow-2xs border border-[#DCD4C2] dark:border-zinc-700 active:scale-95"
              >
                {citId}
              </button>
            );
          }
          return part;
        });
      }

      if (React.isValidElement(node) && node.props && (node.props as any).children) {
        const props = node.props as any;
        if (node.type === 'code' || node.type === 'pre') return node;
        return React.cloneElement(node, {
          ...props,
          children: React.Children.map(props.children, (child, cIdx) =>
            processNode(child, `${keyPrefix}-${cIdx}`)
          ),
        });
      }

      return node;
    };

    return React.Children.map(children, (child, idx) => processNode(child, `c-${idx}`));
  };

  return (
    <div className="markdown-body text-[var(--text-primary)] font-serif text-[16px] leading-[1.68] space-y-3.5 max-w-none">
      <ReactMarkdown
        remarkPlugins={[remarkGfm, remarkMath, remarkBreaks]}
        rehypePlugins={[rehypeKatex]}
        components={{
          p: ({ children }) => (
            <p className="mb-3.5 last:mb-0 break-words">{renderWithCitations(children)}</p>
          ),

          a: ({ href, children }) => {
            const rawHref =
              href && href.startsWith('/api/') && apiBase ? `${apiBase}${href}` : href;
            const resolvedHref =
              rawHref && (rawHref.startsWith('/api/') || rawHref.includes('/api/files/'))
                ? withAuthUrl(rawHref)
                : rawHref;
            return (
              <a
                href={resolvedHref}
                target="_blank"
                rel="noopener noreferrer"
                className="text-[#c96442] hover:text-[#b1573a] underline underline-offset-3 decoration-[#c96442]/50 font-medium transition"
              >
                {children}
              </a>
            );
          },

          img: ({ src, alt }) => {
            const rawSrc =
              src && src.startsWith('/api/') && apiBase ? `${apiBase}${src}` : src;
            const resolvedSrc =
              rawSrc && (rawSrc.startsWith('/api/') || rawSrc.includes('/api/files/'))
                ? withAuthUrl(rawSrc)
                : rawSrc;
            return (
              <span className="inline-block my-2.5 max-w-sm rounded-xl overflow-hidden border border-[#E5E0D6] bg-white shadow-2xs font-sans">
                <a
                  href={resolvedSrc}
                  target="_blank"
                  rel="noopener noreferrer"
                  title="Click to open full image"
                >
                  <img
                    src={resolvedSrc}
                    alt={alt || 'Storage image'}
                    className="max-h-64 w-auto object-contain mx-auto block"
                    loading="lazy"
                  />
                </a>
                {alt && (
                  <span className="block px-3 py-1.5 text-[11px] text-[#5b5950] bg-[#FAF9F5] border-t border-[#E5E0D6] truncate">
                    {alt}
                  </span>
                )}
              </span>
            );
          },

          ul: ({ children }) => <ul className="list-disc pl-6 mb-3.5 space-y-1.5">{children}</ul>,
          ol: ({ children }) => (
            <ol className="list-decimal pl-6 mb-3.5 space-y-1.5">{children}</ol>
          ),
          li: ({ children }) => <li className="mb-0.5 pl-0.5">{renderWithCitations(children)}</li>,

          h1: ({ children }) => (
            <h1 className="font-serif text-[22px] font-medium text-[var(--text-primary)] mt-5 mb-2 first:mt-0 tracking-[-0.01em] leading-snug">
              {renderWithCitations(children)}
            </h1>
          ),
          h2: ({ children }) => (
            <h2 className="font-serif text-[19px] font-medium text-[var(--text-primary)] mt-4 mb-2 first:mt-0 tracking-[-0.01em] leading-snug">
              {renderWithCitations(children)}
            </h2>
          ),
          h3: ({ children }) => (
            <h3 className="font-serif text-[17px] font-medium text-[var(--text-primary)] mt-3.5 mb-1.5 first:mt-0 leading-snug">
              {renderWithCitations(children)}
            </h3>
          ),

          blockquote: ({ children }) => (
            <blockquote className="border-l-2 border-[#c96442] pl-4 py-0.5 my-3.5 text-[var(--text-secondary)] italic">
              {renderWithCitations(children)}
            </blockquote>
          ),

          pre: ({ children }) => <div className="my-3.5">{children}</div>,

          code: ({ inline, className, children, ...props }: any) => {
            const match = /language-([\w-]+)/.exec(className || '');
            const language = match ? match[1] : '';
            const codeString = String(children).replace(/\n$/, '');

            if (!inline && language === 'claude-artifact') {
              try {
                const parsedArtifact = JSON.parse(codeString) as ArtifactItem;
                return (
                  <ArtifactInlineCard
                    artifact={parsedArtifact}
                    onOpenArtifact={onOpenArtifact}
                  />
                );
              } catch {
                // fallback
              }
            }

            if (!inline && language) {
              return (
                <CodeBlock
                  language={language}
                  code={codeString}
                  onOpenArtifact={onOpenArtifact}
                />
              );
            }

            if (!inline && codeString.includes('\n')) {
              return (
                <CodeBlock
                  language="text"
                  code={codeString}
                  onOpenArtifact={onOpenArtifact}
                />
              );
            }

            return (
              <code
                className="bg-[#E5E0D6]/75 dark:bg-zinc-800 text-[var(--text-primary)] px-1.5 py-0.5 rounded-md font-mono text-[13.5px]"
                {...props}
              >
                {children}
              </code>
            );
          },

          table: ({ children }) => (
            <div className="overflow-x-auto my-4 border border-[var(--border-main)] rounded-xl bg-[var(--bg-card)]/90 font-sans">
              <table className="min-w-full divide-y divide-[var(--border-main)] text-left text-xs text-[var(--text-primary)]">
                {children}
              </table>
            </div>
          ),
          thead: ({ children }) => <thead className="bg-[var(--bg-sidebar)]/60">{children}</thead>,
          tbody: ({ children }) => (
            <tbody className="divide-y divide-[var(--border-main)] bg-transparent">
              {children}
            </tbody>
          ),
          tr: ({ children }) => <tr>{children}</tr>,
          th: ({ children }) => (
            <th className="px-4 py-2.5 font-medium text-[var(--text-primary)]">
              {renderWithCitations(children)}
            </th>
          ),
          td: ({ children }) => <td className="px-4 py-2">{renderWithCitations(children)}</td>,
        }}
      >
        {cleanedContent}
      </ReactMarkdown>
    </div>
  );
}

function ArtifactInlineCard({
  artifact,
  onOpenArtifact,
}: {
  artifact: ArtifactItem;
  onOpenArtifact?: (artifact: ArtifactItem) => void;
}) {
  return (
    <div
      onClick={() => onOpenArtifact?.(artifact)}
      className="my-3 p-3.5 rounded-2xl border border-[#E5E0D6] dark:border-zinc-700 bg-white dark:bg-zinc-900 hover:border-[#c96442] shadow-xs flex items-center justify-between gap-3 cursor-pointer transition-all font-sans group"
    >
      <div className="flex items-center gap-3 min-w-0">
        <div className="w-10 h-10 rounded-xl bg-[#c96442]/12 text-[#c96442] flex items-center justify-center shrink-0 group-hover:bg-[#c96442] group-hover:text-white transition-colors">
          <Sparkles className="w-5 h-5" />
        </div>
        <div className="min-w-0">
          <div className="text-sm font-medium text-[var(--text-primary)] truncate">
            {artifact.title}
          </div>
          <div className="text-[11px] text-[var(--text-secondary)] flex items-center gap-1.5">
            <span className="uppercase font-mono">{artifact.type}</span>
            <span>•</span>
            <span>Click to open in Claude Artifacts panel</span>
          </div>
        </div>
      </div>

      <span className="px-3 py-1.5 rounded-xl bg-[#F5F4ED] dark:bg-zinc-800 text-xs font-medium text-[#c96442] flex items-center gap-1.5 shrink-0">
        <Eye className="w-3.5 h-3.5" />
        <span>Open Artifact</span>
      </span>
    </div>
  );
}

function CodeBlock({
  language,
  code,
  onOpenArtifact,
}: {
  language: string;
  code: string;
  onOpenArtifact?: (artifact: ArtifactItem) => void;
}) {
  const [copied, setCopied] = useState(false);

  const handleCopy = () => {
    navigator.clipboard.writeText(code);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  const lineCount = code.split('\n').length;
  const isRenderableType = ['html', 'svg', 'mermaid', 'markdown', 'md'].includes(
    language.toLowerCase()
  );
  const canOpenAsArtifact = onOpenArtifact && (isRenderableType || lineCount >= 6);

  const handleOpenInArtifact = () => {
    if (!onOpenArtifact) return;
    const lower = language.toLowerCase();
    let type: ArtifactItem['type'] = 'code';
    if (lower === 'html') type = 'html';
    else if (lower === 'svg') type = 'svg';
    else if (lower === 'mermaid') type = 'mermaid';
    else if (lower === 'markdown' || lower === 'md') type = 'markdown';

    onOpenArtifact({
      id: `code-${Date.now()}`,
      title: `${language.toUpperCase()} Snippet (${lineCount} lines)`,
      type,
      language,
      content: code,
    });
  };

  return (
    <div className="overflow-hidden rounded-xl border border-[#30302e] bg-[#191918] shadow-xs relative group text-xs font-mono">
      <div className="flex items-center justify-between px-4 py-2 bg-[#252422] border-b border-[#30302e] text-[#b0aea5] font-sans">
        <div className="flex items-center gap-2">
          <Code2 className="w-3.5 h-3.5 text-[#c96442]" />
          <span className="text-[11px] font-mono lowercase">{language}</span>
          <span className="text-[10px] text-[#8a8780]">({lineCount} lines)</span>
        </div>

        <div className="flex items-center gap-1.5">
          {canOpenAsArtifact && (
            <button
              type="button"
              onClick={handleOpenInArtifact}
              className="flex items-center gap-1 text-xs text-[#d97757] hover:text-white transition py-0.5 px-2 rounded-md bg-[#c96442]/15 hover:bg-[#c96442] cursor-pointer"
              title="Open in Split-Screen Claude Artifact Viewer"
            >
              <Layers className="w-3.5 h-3.5" />
              <span>{isRenderableType ? 'Preview Artifact' : 'Open in Artifact'}</span>
            </button>
          )}

          <button
            type="button"
            onClick={handleCopy}
            className="flex items-center gap-1.5 text-xs text-[#b0aea5] hover:text-white transition py-0.5 px-2 rounded-md hover:bg-white/10 cursor-pointer"
          >
            {copied ? (
              <>
                <Check className="w-3.5 h-3.5 text-[#d97757]" />
                <span className="text-[#d97757] font-medium">Copied</span>
              </>
            ) : (
              <>
                <Copy className="w-3.5 h-3.5" />
                <span>Copy</span>
              </>
            )}
          </button>
        </div>
      </div>
      <div className="p-4 overflow-x-auto bg-[#191918] text-[#ecebe4] text-[13px] leading-relaxed">
        <pre className="!bg-transparent !p-0 !m-0 !border-0 !shadow-none">
          <code>{code}</code>
        </pre>
      </div>
    </div>
  );
}

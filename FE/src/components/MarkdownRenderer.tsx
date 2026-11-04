/**
 * @license
 * SPDX-License-Identifier: Apache-2.0
 */

import React, { useState } from 'react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import remarkBreaks from 'remark-breaks';
import remarkMath from 'remark-math';
import rehypeKatex from 'rehype-katex';
import { Check, Copy } from 'lucide-react';
import { Citation } from '../types';

interface MarkdownRendererProps {
  content: string;
  citations?: Citation[];
  onCitationClick?: (citation: Citation) => void;
  apiBase?: string;
}

export default function MarkdownRenderer({
  content,
  citations,
  onCitationClick,
  apiBase = '',
}: MarkdownRendererProps) {
  const citationsMap = new Map<number, Citation>();
  if (citations && citations.length > 0) {
    citations.forEach((c) => citationsMap.set(c.id, c));
  }

  const renderWithCitations = (children: React.ReactNode): React.ReactNode => {
    if (citationsMap.size === 0) return children;

    const processNode = (node: React.ReactNode, keyPrefix: string): React.ReactNode => {
      if (typeof node === 'string') {
        const parts = node.split(/(\[\d+\])/g);
        if (parts.length === 1) return node;

        return parts.map((part, idx) => {
          const match = part.match(/^\[(\d+)\]$/);
          if (match) {
            const citId = parseInt(match[1], 10);
            const cit = citationsMap.get(citId);
            return (
              <button
                key={`${keyPrefix}-cit-${citId}-${idx}`}
                type="button"
                onClick={(e) => {
                  e.stopPropagation();
                  if (cit && onCitationClick) {
                    onCitationClick(cit);
                  }
                }}
                title={
                  cit
                    ? `${cit.filename} (Score: ${(cit.score * 100).toFixed(0)}%) - Click to inspect source`
                    : `Source [${citId}]`
                }
                className={`inline-flex items-center justify-center font-mono text-[10px] font-bold px-1.5 py-0.5 mx-0.5 rounded cursor-pointer transition transform hover:scale-105 active:scale-95 shadow-2xs ${
                  cit
                    ? 'bg-indigo-100 text-indigo-700 hover:bg-indigo-200 border border-indigo-200/80'
                    : 'bg-slate-100 text-slate-600 hover:bg-slate-200 border border-slate-200'
                }`}
              >
                [{citId}]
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
    <div className="markdown-body text-slate-800 leading-relaxed text-sm space-y-3 prose prose-slate max-w-none">
      <ReactMarkdown
        remarkPlugins={[remarkGfm, remarkMath, remarkBreaks]}
        rehypePlugins={[rehypeKatex]}
        components={{
          // Styled paragraph with citations
          p: ({ children }) => (
            <p className="mb-3 last:mb-0 break-words">{renderWithCitations(children)}</p>
          ),

          // Styled links
          a: ({ href, children }) => {
            const resolvedHref =
              href && href.startsWith('/api/') && apiBase ? `${apiBase}${href}` : href;
            return (
              <a
                href={resolvedHref}
                target="_blank"
                rel="noopener noreferrer"
                className="text-indigo-600 hover:text-indigo-500 underline font-medium transition"
              >
                {children}
              </a>
            );
          },

          // Inline / gallery images from storage (/api/files/{file_id}/content)
          img: ({ src, alt }) => {
            const resolvedSrc =
              src && src.startsWith('/api/') && apiBase ? `${apiBase}${src}` : src;
            return (
              <span className="inline-block my-2 max-w-sm rounded-xl overflow-hidden border border-slate-200 bg-slate-50 shadow-xs">
                <a href={resolvedSrc} target="_blank" rel="noopener noreferrer" title="Click to open full image">
                  <img
                    src={resolvedSrc}
                    alt={alt || 'Storage image'}
                    className="max-h-64 w-auto object-contain mx-auto block"
                    loading="lazy"
                  />
                </a>
                {alt && (
                  <span className="block px-3 py-1.5 text-[11px] text-slate-600 bg-white border-t border-slate-100 font-medium truncate">
                    {alt}
                  </span>
                )}
              </span>
            );
          },

          // Styled list items with citations
          ul: ({ children }) => <ul className="list-disc pl-5 mb-3 space-y-1">{children}</ul>,
          ol: ({ children }) => <ol className="list-decimal pl-5 mb-3 space-y-1">{children}</ol>,
          li: ({ children }) => <li className="mb-0.5">{renderWithCitations(children)}</li>,

          // Styled headers
          h1: ({ children }) => (
            <h1 className="text-xl font-semibold text-slate-950 mt-4 mb-2 first:mt-0">
              {children}
            </h1>
          ),
          h2: ({ children }) => (
            <h2 className="text-lg font-semibold text-slate-950 mt-3 mb-2 first:mt-0">
              {children}
            </h2>
          ),
          h3: ({ children }) => (
            <h3 className="text-md font-semibold text-slate-950 mt-2 mb-1 first:mt-0">
              {children}
            </h3>
          ),

          // Styled blockquotes
          blockquote: ({ children }) => (
            <blockquote className="border-l-4 border-indigo-600 bg-slate-50 pl-3 py-1 pr-1 my-3 rounded-r text-slate-600 italic">
              {children}
            </blockquote>
          ),

          // Custom preformatted code blocks
          pre: ({ children }) => {
            return (
              <div className="my-4 overflow-hidden rounded-xl border border-slate-200 bg-slate-50 shadow-sm">
                {children}
              </div>
            );
          },

          // Code block rendering with language header and copy button
          code: ({ inline, className, children, ...props }: any) => {
            const match = /language-(\w+)/.exec(className || '');
            const language = match ? match[1] : '';
            const codeString = String(children).replace(/\n$/, '');

            if (!inline && language) {
              return <CodeBlock language={language} code={codeString} />;
            }

            if (!inline && codeString.includes('\n')) {
              return <CodeBlock language="code" code={codeString} />;
            }

            return (
              <code
                className="bg-slate-100 text-indigo-600 px-1.5 py-0.5 border border-slate-200/50 rounded font-mono text-xs"
                {...props}
              >
                {children}
              </code>
            );
          },

          // Styled tables
          table: ({ children }) => (
            <div className="overflow-x-auto my-4 border border-slate-200 rounded-xl shadow-sm">
              <table className="min-w-full divide-y divide-slate-200 text-left text-xs text-slate-600">
                {children}
              </table>
            </div>
          ),
          thead: ({ children }) => <thead className="bg-slate-50">{children}</thead>,
          tbody: ({ children }) => (
            <tbody className="divide-y divide-slate-200 bg-transparent">{children}</tbody>
          ),
          tr: ({ children }) => <tr>{children}</tr>,
          th: ({ children }) => (
            <th className="px-4 py-2 font-semibold text-slate-800">{children}</th>
          ),
          td: ({ children }) => <td className="px-4 py-2">{children}</td>,
        }}
      >
        {content}
      </ReactMarkdown>
    </div>
  );
}

function CodeBlock({ language, code }: { language: string; code: string }) {
  const [copied, setCopied] = useState(false);

  const handleCopy = () => {
    navigator.clipboard.writeText(code);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  return (
    <div className="relative group text-xs font-mono">
      <div className="flex items-center justify-between px-4 py-2 bg-slate-100/80 border-b border-slate-200/60 text-slate-500">
        <span className="font-semibold uppercase tracking-wider">{language}</span>
        <button
          onClick={handleCopy}
          className="flex items-center gap-1.5 text-xs text-slate-500 hover:text-slate-800 transition py-0.5 px-2 rounded-md hover:bg-slate-200/60 cursor-pointer"
        >
          {copied ? (
            <>
              <Check className="w-3.5 h-3.5 text-emerald-600" />
              <span className="text-emerald-600 font-medium">Copied</span>
            </>
          ) : (
            <>
              <Copy className="w-3.5 h-3.5" />
              <span>Copy</span>
            </>
          )}
        </button>
      </div>
      <div className="p-4 overflow-x-auto bg-slate-50 text-slate-900 leading-relaxed">
        <pre className="!bg-transparent !p-0 !m-0 !border-0 !shadow-none">
          <code>{code}</code>
        </pre>
      </div>
    </div>
  );
}

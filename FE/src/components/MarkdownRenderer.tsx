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
                className="inline-flex items-center justify-center font-sans text-[10.5px] font-medium px-1.5 py-0.2 mx-0.5 rounded bg-[#E5E0D6] text-[#3d3a35] hover:bg-[#c96442] hover:text-white transition cursor-pointer align-baseline"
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
    <div className="markdown-body text-[#1a1a18] font-serif text-[16px] leading-[1.68] space-y-3.5 max-w-none">
      <ReactMarkdown
        remarkPlugins={[remarkGfm, remarkMath, remarkBreaks]}
        rehypePlugins={[rehypeKatex]}
        components={{
          p: ({ children }) => (
            <p className="mb-3.5 last:mb-0 break-words">{renderWithCitations(children)}</p>
          ),

          a: ({ href, children }) => {
            const resolvedHref =
              href && href.startsWith('/api/') && apiBase ? `${apiBase}${href}` : href;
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
            const resolvedSrc =
              src && src.startsWith('/api/') && apiBase ? `${apiBase}${src}` : src;
            return (
              <span className="inline-block my-2.5 max-w-sm rounded-xl overflow-hidden border border-[#E5E0D6] bg-white shadow-2xs font-sans">
                <a href={resolvedSrc} target="_blank" rel="noopener noreferrer" title="Click to open full image">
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
          ol: ({ children }) => <ol className="list-decimal pl-6 mb-3.5 space-y-1.5">{children}</ol>,
          li: ({ children }) => <li className="mb-0.5 pl-0.5">{renderWithCitations(children)}</li>,

          h1: ({ children }) => (
            <h1 className="font-serif text-[22px] font-medium text-[#141413] mt-5 mb-2 first:mt-0 tracking-[-0.01em] leading-snug">
              {children}
            </h1>
          ),
          h2: ({ children }) => (
            <h2 className="font-serif text-[19px] font-medium text-[#141413] mt-4 mb-2 first:mt-0 tracking-[-0.01em] leading-snug">
              {children}
            </h2>
          ),
          h3: ({ children }) => (
            <h3 className="font-serif text-[17px] font-medium text-[#141413] mt-3.5 mb-1.5 first:mt-0 leading-snug">
              {children}
            </h3>
          ),

          blockquote: ({ children }) => (
            <blockquote className="border-l-2 border-[#c96442] pl-4 py-0.5 my-3.5 text-[#5b5950] italic">
              {children}
            </blockquote>
          ),

          pre: ({ children }) => {
            return (
              <div className="my-4 overflow-hidden rounded-xl border border-[#30302e] bg-[#191918] shadow-xs font-mono">
                {children}
              </div>
            );
          },

          code: ({ inline, className, children, ...props }: any) => {
            const match = /language-(\w+)/.exec(className || '');
            const language = match ? match[1] : '';
            const codeString = String(children).replace(/\n$/, '');

            if (!inline && language) {
              return <CodeBlock language={language} code={codeString} />;
            }

            if (!inline && codeString.includes('\n')) {
              return <CodeBlock language="text" code={codeString} />;
            }

            return (
              <code
                className="bg-[#E5E0D6]/75 text-[#141413] px-1.5 py-0.5 rounded-md font-mono text-[13.5px]"
                {...props}
              >
                {children}
              </code>
            );
          },

          table: ({ children }) => (
            <div className="overflow-x-auto my-4 border border-[#E5E0D6] rounded-xl bg-white/80 font-sans">
              <table className="min-w-full divide-y divide-[#E5E0D6] text-left text-xs text-[#3d3a35]">
                {children}
              </table>
            </div>
          ),
          thead: ({ children }) => <thead className="bg-[#EAE4D3]/60">{children}</thead>,
          tbody: ({ children }) => (
            <tbody className="divide-y divide-[#E5E0D6] bg-transparent">{children}</tbody>
          ),
          tr: ({ children }) => <tr>{children}</tr>,
          th: ({ children }) => (
            <th className="px-4 py-2.5 font-medium text-[#141413]">{children}</th>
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
      <div className="flex items-center justify-between px-4 py-2 bg-[#252422] border-b border-[#30302e] text-[#b0aea5] font-sans">
        <span className="text-[11px] font-mono lowercase">{language}</span>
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
      <div className="p-4 overflow-x-auto bg-[#191918] text-[#ecebe4] text-[13px] leading-relaxed">
        <pre className="!bg-transparent !p-0 !m-0 !border-0 !shadow-none">
          <code>{code}</code>
        </pre>
      </div>
    </div>
  );
}

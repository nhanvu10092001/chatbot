/**
 * @license
 * SPDX-License-Identifier: Apache-2.0
 */

import React from 'react';
import {
  Sparkle,
  Calendar as CalendarIcon,
  Layers,
  GraduationCap,
  Code as CodeIcon,
  PenLine,
} from 'lucide-react';
import { ChatAttachment } from '../../types';
import ChatComposer, { ChatComposerProps } from './ChatComposer';

const CLAUDE_MODE_TABS = [
  {
    label: 'Morning Briefing',
    Icon: CalendarIcon,
    prompt:
      'Tạo cho tôi bản tin Daily Briefing hôm nay tại TP.HCM (thời gian, thời tiết 3 ngày tới, danh sách công việc đang chờ và các ghi nhớ cá nhân).',
  },
  {
    label: 'Interactive Artifact',
    Icon: Layers,
    prompt:
      'Create an interactive HTML/CSS/JS Pomodoro Timer & Daily Task Tracker dashboard as a Claude Artifact so I can preview it live.',
  },
  {
    label: 'Research Web',
    Icon: GraduationCap,
    prompt:
      'Tìm kiếm trên web các xu hướng mới nhất về AI Agent và Model Context Protocol (MCP), sau đó tóm tắt ngắn gọn cho tôi.',
  },
  {
    label: 'Code & RAG',
    Icon: CodeIcon,
    prompt:
      'List all indexed files in my storage along with their UUIDv7 file IDs, types, and summaries.',
  },
  {
    label: 'Write & Tasks',
    Icon: PenLine,
    prompt:
      'Nhớ giúp tôi là tôi thích lập trình Python/FastAPI và đang xây dựng dự án Daily AI Agent. Đồng thời liệt kê các công việc hiện tại của tôi.',
  },
];

interface ChatEmptyStateProps extends Omit<ChatComposerProps, 'isEmptyStateView'> {
  onSendMessage: (
    text: string,
    attachments?: ChatAttachment[],
    selectedFileIds?: string[]
  ) => void;
  threadFilesSlot?: React.ReactNode;
}

export default function ChatEmptyState({
  onSendMessage,
  selectedFileIds,
  threadFilesSlot,
  ...composerProps
}: ChatEmptyStateProps) {
  return (
    <div className="flex grow flex-col items-center justify-center px-4 pb-14 overflow-y-auto">
      <div className="mx-auto flex w-full max-w-2xl lg:max-w-3xl flex-col items-stretch gap-5">
        {/* Signature Claude Greeting */}
        <p className="flex items-center justify-center gap-3 font-serif text-3xl text-[var(--text-primary)] sm:text-4xl tracking-[-0.015em] text-center">
          <Sparkle className="size-7 fill-[#c96442] text-[#c96442] shrink-0" />
          <span>How can I help you today?</span>
        </p>

        {/* Centered Claude Composer + Optional Inline Thread Files Panel */}
        <div>
          {threadFilesSlot}
          <ChatComposer
            isEmptyStateView={true}
            selectedFileIds={selectedFileIds}
            {...composerProps}
          />
        </div>

        {/* Claude Mode / Starter Pills */}
        <div className="flex flex-wrap items-center justify-center gap-2 pt-0.5">
          {CLAUDE_MODE_TABS.map(({ label, Icon, prompt }) => (
            <button
              key={label}
              type="button"
              onClick={() =>
                onSendMessage(
                  prompt,
                  undefined,
                  selectedFileIds.length > 0 ? selectedFileIds : undefined
                )
              }
              className="flex h-8 items-center gap-1.5 rounded-lg border border-[var(--border-main)] bg-transparent px-3 text-sm whitespace-nowrap text-[var(--text-secondary)] hover:text-[var(--text-primary)] transition-colors hover:bg-[var(--bg-card)]/80 cursor-pointer"
            >
              <Icon className="size-3.5 text-[#8a8780]" />
              <span className="font-serif">{label}</span>
            </button>
          ))}
        </div>
      </div>
    </div>
  );
}

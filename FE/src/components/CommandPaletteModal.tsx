import React, { useState, useEffect } from 'react';
import {
  Search,
  MessageSquare,
  Plus,
  Sparkles,
  FolderKanban,
  ShieldCheck,
  Brain,
  Database,
  Cpu,
  Sun,
  Moon,
  X,
} from 'lucide-react';
import { ChatSession, UpstreamModelItem, SkillItem, ProjectItem } from '../types';

interface CommandPaletteModalProps {
  isOpen: boolean;
  onClose: () => void;
  sessions: ChatSession[];
  models: UpstreamModelItem[];
  skills: SkillItem[];
  projects: ProjectItem[];
  onSelectSession: (id: string) => void;
  onNewChat: () => void;
  onSelectModel: (modelId: string) => void;
  onToggleSkill: (skillId: string) => void;
  onSelectProject: (projectId: string | null) => void;
  onOpenAdmin: () => void;
  onOpenMemoryTasks: () => void;
  onOpenStorage: () => void;
  onOpenSkills: () => void;
  onOpenProjects: () => void;
  onToggleTheme: () => void;
  theme: 'light' | 'dark';
}

export const CommandPaletteModal: React.FC<CommandPaletteModalProps> = ({
  isOpen,
  onClose,
  sessions,
  models,
  skills,
  projects,
  onSelectSession,
  onNewChat,
  onSelectModel,
  onToggleSkill,
  onSelectProject,
  onOpenAdmin,
  onOpenMemoryTasks,
  onOpenStorage,
  onOpenSkills,
  onOpenProjects,
  onToggleTheme,
  theme,
}) => {
  const [query, setQuery] = useState('');

  useEffect(() => {
    if (isOpen) setQuery('');
  }, [isOpen]);

  if (!isOpen) return null;

  const q = query.trim().toLowerCase();

  const matchingSessions = sessions
    .filter((s) => !q || s.title.toLowerCase().includes(q))
    .slice(0, 5);

  const matchingModels = models
    .filter((m) => {
      const label = (m.display_name || m.name || m.id || '').toLowerCase();
      const id = (m.id || '').toLowerCase();
      return !q || label.includes(q) || id.includes(q);
    })
    .slice(0, 5);

  const matchingSkills = skills
    .filter((sk) => !q || sk.name.toLowerCase().includes(q) || sk.slug.toLowerCase().includes(q))
    .slice(0, 4);

  const runAndClose = (fn: () => void) => {
    fn();
    onClose();
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-start justify-center bg-black/50 backdrop-blur-xs pt-20 p-4"
      onClick={onClose}
    >
      <div
        onClick={(e) => e.stopPropagation()}
        className="bg-[var(--bg-primary)] border border-[var(--border-main)] rounded-2xl shadow-2xl w-full max-w-xl overflow-hidden animate-in fade-in zoom-in-95 duration-150"
      >
        {/* Search Input */}
        <div className="px-4 py-3 border-b border-[var(--border-main)] flex items-center gap-3 bg-[var(--bg-sidebar)]/50">
          <Search size={16} className="text-[var(--accent-warm)] shrink-0" />
          <input
            type="text"
            autoFocus
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Type a command, search chats, switch models, or invoke /skills..."
            className="w-full bg-transparent text-sm text-[var(--text-primary)] placeholder-[var(--text-secondary)] focus:outline-hidden"
          />
          <button
            onClick={onClose}
            className="p-1 rounded-md text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
          >
            <X size={15} />
          </button>
        </div>

        {/* Results */}
        <div className="max-h-[65vh] overflow-y-auto p-2 space-y-3">
          {/* Quick Actions */}
          <div>
            <div className="px-2.5 py-1 text-[10px] font-semibold uppercase tracking-wider text-[var(--text-secondary)]">
              Quick Actions
            </div>
            <div className="grid grid-cols-2 gap-1">
              <button
                onClick={() => runAndClose(onNewChat)}
                className="flex items-center gap-2.5 px-3 py-2 rounded-xl text-xs text-[var(--text-primary)] hover:bg-[var(--bg-hover)] text-left"
              >
                <Plus size={14} className="text-[var(--accent-warm)]" />
                <span>Start New Chat</span>
              </button>
              <button
                onClick={() => runAndClose(onOpenAdmin)}
                className="flex items-center gap-2.5 px-3 py-2 rounded-xl text-xs text-[var(--text-primary)] hover:bg-[var(--bg-hover)] text-left"
              >
                <ShieldCheck size={14} className="text-[var(--accent-warm)]" />
                <span>Admin Console & API Keys</span>
              </button>
              <button
                onClick={() => runAndClose(onOpenSkills)}
                className="flex items-center gap-2.5 px-3 py-2 rounded-xl text-xs text-[var(--text-primary)] hover:bg-[var(--bg-hover)] text-left"
              >
                <Sparkles size={14} className="text-[var(--accent-warm)]" />
                <span>Skills & Slash Commands</span>
              </button>
              <button
                onClick={() => runAndClose(onOpenProjects)}
                className="flex items-center gap-2.5 px-3 py-2 rounded-xl text-xs text-[var(--text-primary)] hover:bg-[var(--bg-hover)] text-left"
              >
                <FolderKanban size={14} className="text-[var(--accent-warm)]" />
                <span>Claude Projects</span>
              </button>
              <button
                onClick={() => runAndClose(onOpenMemoryTasks)}
                className="flex items-center gap-2.5 px-3 py-2 rounded-xl text-xs text-[var(--text-primary)] hover:bg-[var(--bg-hover)] text-left"
              >
                <Brain size={14} className="text-[var(--accent-warm)]" />
                <span>Personal Memory & Tasks</span>
              </button>
              <button
                onClick={() => runAndClose(onOpenStorage)}
                className="flex items-center gap-2.5 px-3 py-2 rounded-xl text-xs text-[var(--text-primary)] hover:bg-[var(--bg-hover)] text-left"
              >
                <Database size={14} className="text-[var(--accent-warm)]" />
                <span>Knowledge Base Storage</span>
              </button>
              <button
                onClick={() => runAndClose(onToggleTheme)}
                className="flex items-center gap-2.5 px-3 py-2 rounded-xl text-xs text-[var(--text-primary)] hover:bg-[var(--bg-hover)] text-left"
              >
                {theme === 'light' ? (
                  <Moon size={14} className="text-[var(--accent-warm)]" />
                ) : (
                  <Sun size={14} className="text-[var(--accent-warm)]" />
                )}
                <span>Toggle {theme === 'light' ? 'Dark' : 'Light'} Mode</span>
              </button>
            </div>
          </div>

          {/* Models */}
          {matchingModels.length > 0 && (
            <div>
              <div className="px-2.5 py-1 text-[10px] font-semibold uppercase tracking-wider text-[var(--text-secondary)]">
                Switch Model (`host.docker.internal:8080`)
              </div>
              <div className="space-y-0.5">
                {matchingModels.map((m) => (
                  <button
                    key={m.id}
                    onClick={() => runAndClose(() => onSelectModel(m.id))}
                    className="w-full flex items-center justify-between px-3 py-2 rounded-xl text-xs text-[var(--text-primary)] hover:bg-[var(--bg-hover)] text-left"
                  >
                    <div className="flex items-center gap-2">
                      <Cpu size={13} className="text-[var(--accent-warm)]" />
                      <span className="font-medium">{m.display_name || m.name || m.id}</span>
                    </div>
                    <span className="text-[10px] font-mono text-[var(--text-secondary)]">{m.id}</span>
                  </button>
                ))}
              </div>
            </div>
          )}

          {/* Skills */}
          {matchingSkills.length > 0 && (
            <div>
              <div className="px-2.5 py-1 text-[10px] font-semibold uppercase tracking-wider text-[var(--text-secondary)]">
                Toggle Skill Persona
              </div>
              <div className="space-y-0.5">
                {matchingSkills.map((sk) => (
                  <button
                    key={sk.id}
                    onClick={() => runAndClose(() => onToggleSkill(sk.id))}
                    className="w-full flex items-center justify-between px-3 py-2 rounded-xl text-xs text-[var(--text-primary)] hover:bg-[var(--bg-hover)] text-left"
                  >
                    <div className="flex items-center gap-2">
                      <Sparkles size={13} className="text-[var(--accent-warm)]" />
                      <span>{sk.name}</span>
                    </div>
                    <span className="text-[10px] font-mono text-[var(--accent-warm)]">/{sk.slug}</span>
                  </button>
                ))}
              </div>
            </div>
          )}

          {/* Recent Conversations */}
          {matchingSessions.length > 0 && (
            <div>
              <div className="px-2.5 py-1 text-[10px] font-semibold uppercase tracking-wider text-[var(--text-secondary)]">
                Recent Conversations
              </div>
              <div className="space-y-0.5">
                {matchingSessions.map((s) => (
                  <button
                    key={s.id}
                    onClick={() => runAndClose(() => onSelectSession(s.id))}
                    className="w-full flex items-center gap-2.5 px-3 py-2 rounded-xl text-xs text-[var(--text-primary)] hover:bg-[var(--bg-hover)] text-left"
                  >
                    <MessageSquare size={13} className="text-[var(--text-secondary)] shrink-0" />
                    <span className="truncate">{s.title}</span>
                  </button>
                ))}
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
};

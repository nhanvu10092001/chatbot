import React, { useState } from 'react';
import {
  X,
  Sparkles,
  Plus,
  Trash2,
  Check,
  Terminal,
  BookOpen,
  Code2,
  BarChart3,
  FileSearch,
  Feather,
  CalendarCheck,
  RefreshCw,
} from 'lucide-react';
import { SkillItem } from '../types';

interface SkillsModalProps {
  isOpen: boolean;
  onClose: () => void;
  apiKey?: string;
  skills: SkillItem[];
  activeSkillIds: string[];
  onToggleSkill: (skillId: string) => void;
  onSkillsUpdated: () => void;
}

const ICON_MAP: Record<string, React.ReactNode> = {
  Compass: <BookOpen size={15} />,
  Cpu: <Code2 size={15} />,
  BarChart3: <BarChart3 size={15} />,
  ShieldCheck: <FileSearch size={15} />,
  Feather: <Feather size={15} />,
  CalendarCheck: <CalendarCheck size={15} />,
  Sparkles: <Sparkles size={15} />,
};

export const SkillsModal: React.FC<SkillsModalProps> = ({
  isOpen,
  onClose,
  apiKey = '',
  skills,
  activeSkillIds,
  onToggleSkill,
  onSkillsUpdated,
}) => {
  const [selectedSkill, setSelectedSkill] = useState<SkillItem | null>(skills[0] || null);
  const [showCreateForm, setShowCreateForm] = useState(false);
  const [newName, setNewName] = useState('');
  const [newSlug, setNewSlug] = useState('');
  const [newDescription, setNewDescription] = useState('');
  const [newCategory, setNewCategory] = useState('Custom');
  const [newSystemPrompt, setNewSystemPrompt] = useState('');
  const [saving, setSaving] = useState(false);

  if (!isOpen) return null;

  const headers: Record<string, string> = {
    'Content-Type': 'application/json',
    ...(apiKey ? { 'X-API-Key': apiKey } : {}),
  };

  const handleCreateSkill = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newName.trim() || !newSystemPrompt.trim()) return;
    setSaving(true);
    try {
      const res = await fetch('/api/skills', {
        method: 'POST',
        headers,
        body: JSON.stringify({
          name: newName.trim(),
          slug:
            newSlug.trim() ||
            newName
              .trim()
              .toLowerCase()
              .replace(/[^a-z0-9]+/g, '-'),
          description: newDescription.trim() || 'Custom workspace skill',
          icon: 'Sparkles',
          category: newCategory.trim() || 'Custom',
          system_prompt: newSystemPrompt.trim(),
        }),
      });
      if (res.ok) {
        setNewName('');
        setNewSlug('');
        setNewDescription('');
        setNewSystemPrompt('');
        setShowCreateForm(false);
        onSkillsUpdated();
      }
    } finally {
      setSaving(false);
    }
  };

  const handleDeleteSkill = async (skillId: string) => {
    const res = await fetch(`/api/skills/${skillId}`, {
      method: 'DELETE',
      headers,
    });
    if (res.ok) {
      if (selectedSkill?.id === skillId) {
        setSelectedSkill(skills[0] || null);
      }
      onSkillsUpdated();
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 backdrop-blur-xs p-4">
      <div className="bg-[var(--bg-primary)] border border-[var(--border-main)] rounded-2xl shadow-2xl w-full max-w-4xl h-[82vh] flex flex-col overflow-hidden animate-in fade-in zoom-in-95 duration-200">
        {/* Header */}
        <div className="px-6 py-4 border-b border-[var(--border-main)] flex items-center justify-between bg-[var(--bg-sidebar)]/60">
          <div className="flex items-center gap-3">
            <div className="w-9 h-9 rounded-xl bg-[var(--accent-warm)]/15 text-[var(--accent-warm)] flex items-center justify-center">
              <Sparkles size={18} />
            </div>
            <div>
              <h2 className="font-serif text-lg font-medium text-[var(--text-primary)]">
                Claude Skills & Slash Commands
              </h2>
              <p className="text-xs text-[var(--text-secondary)]">
                Activate specialized expert personas or type <code className="font-mono text-[var(--accent-warm)]">/slug</code> directly inside the composer
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2">
            <button
              onClick={() => setShowCreateForm(!showCreateForm)}
              className="flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-[var(--accent-warm)] text-white text-xs font-medium hover:opacity-95 transition-opacity"
            >
              <Plus size={14} />
              <span>{showCreateForm ? 'Browse Skills' : 'New Custom Skill'}</span>
            </button>
            <button
              onClick={onClose}
              className="p-2 rounded-lg text-[var(--text-secondary)] hover:text-[var(--text-primary)] hover:bg-[var(--bg-hover)] transition-colors"
            >
              <X size={18} />
            </button>
          </div>
        </div>

        {/* Body */}
        {showCreateForm ? (
          <form onSubmit={handleCreateSkill} className="flex-1 overflow-y-auto p-6 space-y-4">
            <div className="flex items-center justify-between">
              <h3 className="font-serif text-base font-medium text-[var(--text-primary)]">
                Create Custom Skill (`SKILL.md` Persona)
              </h3>
              <button
                type="button"
                onClick={() => setShowCreateForm(false)}
                className="text-xs text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
              >
                Cancel
              </button>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
              <div>
                <label className="block text-[11px] font-medium text-[var(--text-secondary)] mb-1">
                  Skill Name
                </label>
                <input
                  type="text"
                  value={newName}
                  onChange={(e) => setNewName(e.target.value)}
                  placeholder="e.g. SQL Query Optimizer"
                  required
                  className="w-full px-3 py-2 rounded-xl bg-[var(--bg-input)] border border-[var(--border-main)] text-xs text-[var(--text-primary)] focus:outline-hidden focus:border-[var(--accent-warm)]"
                />
              </div>
              <div>
                <label className="block text-[11px] font-medium text-[var(--text-secondary)] mb-1">
                  Slash Command (`/slug`)
                </label>
                <input
                  type="text"
                  value={newSlug}
                  onChange={(e) => setNewSlug(e.target.value)}
                  placeholder="sql-optimizer"
                  className="w-full px-3 py-2 rounded-xl bg-[var(--bg-input)] border border-[var(--border-main)] text-xs font-mono text-[var(--text-primary)] focus:outline-hidden focus:border-[var(--accent-warm)]"
                />
              </div>
              <div>
                <label className="block text-[11px] font-medium text-[var(--text-secondary)] mb-1">
                  Category
                </label>
                <input
                  type="text"
                  value={newCategory}
                  onChange={(e) => setNewCategory(e.target.value)}
                  placeholder="Engineering / Analytics / Legal"
                  className="w-full px-3 py-2 rounded-xl bg-[var(--bg-input)] border border-[var(--border-main)] text-xs text-[var(--text-primary)] focus:outline-hidden focus:border-[var(--accent-warm)]"
                />
              </div>
            </div>

            <div>
              <label className="block text-[11px] font-medium text-[var(--text-secondary)] mb-1">
                Short Description
              </label>
              <input
                type="text"
                value={newDescription}
                onChange={(e) => setNewDescription(e.target.value)}
                placeholder="One-line summary shown in the slash menu..."
                className="w-full px-3 py-2 rounded-xl bg-[var(--bg-input)] border border-[var(--border-main)] text-xs text-[var(--text-primary)] focus:outline-hidden focus:border-[var(--accent-warm)]"
              />
            </div>

            <div>
              <label className="block text-[11px] font-medium text-[var(--text-secondary)] mb-1">
                Skill System Prompt / Instructions (Markdown)
              </label>
              <textarea
                rows={10}
                value={newSystemPrompt}
                onChange={(e) => setNewSystemPrompt(e.target.value)}
                placeholder="Write the detailed instructions, output format, and domain rules Claude should follow when this skill is active..."
                required
                className="w-full px-3.5 py-2.5 rounded-xl bg-[var(--bg-input)] border border-[var(--border-main)] text-xs font-mono text-[var(--text-primary)] focus:outline-hidden focus:border-[var(--accent-warm)]"
              />
            </div>

            <div className="flex justify-end gap-2 pt-2">
              <button
                type="button"
                onClick={() => setShowCreateForm(false)}
                className="px-4 py-2 rounded-xl border border-[var(--border-main)] text-xs text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={saving}
                className="flex items-center gap-1.5 px-5 py-2 rounded-xl bg-[var(--accent-warm)] text-white text-xs font-medium hover:opacity-95"
              >
                {saving ? <RefreshCw size={14} className="animate-spin" /> : <Plus size={14} />}
                <span>Save Custom Skill</span>
              </button>
            </div>
          </form>
        ) : (
          <div className="flex-1 flex overflow-hidden">
            {/* Left List */}
            <div className="w-1/2 border-r border-[var(--border-main)] overflow-y-auto p-4 space-y-2">
              {skills.map((skill) => {
                const isActive = activeSkillIds.includes(skill.id) || activeSkillIds.includes(skill.slug);
                const isSelected = selectedSkill?.id === skill.id;
                return (
                  <div
                    key={skill.id}
                    onClick={() => setSelectedSkill(skill)}
                    className={`p-3 rounded-xl border transition-all cursor-pointer flex items-start justify-between gap-3 ${
                      isSelected
                        ? 'border-[var(--accent-warm)] bg-[var(--accent-warm)]/8'
                        : 'border-[var(--border-main)] bg-[var(--bg-card)] hover:bg-[var(--bg-hover)]/60'
                    }`}
                  >
                    <div className="flex items-start gap-2.5 min-w-0">
                      <div
                        className={`w-8 h-8 rounded-lg flex items-center justify-center shrink-0 mt-0.5 ${
                          isActive
                            ? 'bg-[var(--accent-warm)] text-white'
                            : 'bg-[var(--bg-sidebar)] text-[var(--text-secondary)]'
                        }`}
                      >
                        {ICON_MAP[skill.icon] || <Sparkles size={15} />}
                      </div>
                      <div className="min-w-0">
                        <div className="flex items-center gap-2 flex-wrap">
                          <span className="text-xs font-medium text-[var(--text-primary)]">
                            {skill.name}
                          </span>
                          <span className="text-[10px] font-mono px-1.5 py-0.5 rounded-md bg-[var(--bg-sidebar)] text-[var(--accent-warm)]">
                            /{skill.slug}
                          </span>
                          {!skill.is_builtin && (
                            <span className="text-[10px] px-1.5 py-0.5 rounded-md bg-amber-500/15 text-amber-600 dark:text-amber-400">
                              Custom
                            </span>
                          )}
                        </div>
                        <p className="text-[11px] text-[var(--text-secondary)] line-clamp-2 mt-1">
                          {skill.description}
                        </p>
                      </div>
                    </div>

                    <button
                      onClick={(e) => {
                        e.stopPropagation();
                        onToggleSkill(skill.id);
                      }}
                      className={`px-2.5 py-1 rounded-lg text-[11px] font-medium shrink-0 transition-colors flex items-center gap-1 ${
                        isActive
                          ? 'bg-[var(--accent-warm)] text-white'
                          : 'border border-[var(--border-main)] text-[var(--text-secondary)] hover:text-[var(--text-primary)]'
                      }`}
                    >
                      {isActive && <Check size={12} />}
                      <span>{isActive ? 'Active' : 'Use'}</span>
                    </button>
                  </div>
                );
              })}
            </div>

            {/* Right Detail */}
            <div className="w-1/2 overflow-y-auto p-6 bg-[var(--bg-card)]/40">
              {selectedSkill ? (
                <div className="space-y-4">
                  <div className="flex items-start justify-between gap-3">
                    <div>
                      <div className="flex items-center gap-2">
                        <h3 className="font-serif text-lg font-medium text-[var(--text-primary)]">
                          {selectedSkill.name}
                        </h3>
                        <span className="text-xs font-mono px-2 py-0.5 rounded-md bg-[var(--bg-sidebar)] text-[var(--accent-warm)]">
                          /{selectedSkill.slug}
                        </span>
                      </div>
                      <p className="text-xs text-[var(--text-secondary)] mt-1">
                        {selectedSkill.description}
                      </p>
                    </div>

                    <div className="flex items-center gap-2">
                      {!selectedSkill.is_builtin && (
                        <button
                          onClick={() => handleDeleteSkill(selectedSkill.id)}
                          className="p-2 rounded-lg text-[var(--text-secondary)] hover:text-red-500 hover:bg-red-500/10 transition-colors"
                          title="Delete custom skill"
                        >
                          <Trash2 size={15} />
                        </button>
                      )}
                      <button
                        onClick={() => onToggleSkill(selectedSkill.id)}
                        className={`px-3.5 py-1.5 rounded-xl text-xs font-medium transition-colors ${
                          activeSkillIds.includes(selectedSkill.id)
                            ? 'bg-[var(--accent-warm)] text-white'
                            : 'border border-[var(--border-main)] text-[var(--text-primary)] hover:bg-[var(--bg-hover)]'
                        }`}
                      >
                        {activeSkillIds.includes(selectedSkill.id)
                          ? 'Active in Conversation'
                          : 'Activate Skill'}
                      </button>
                    </div>
                  </div>

                  <div className="p-4 rounded-xl bg-[var(--bg-sidebar)]/70 border border-[var(--border-main)]">
                    <div className="flex items-center gap-1.5 text-[11px] font-medium text-[var(--text-secondary)] mb-2">
                      <Terminal size={13} />
                      <span>SKILL SYSTEM INSTRUCTIONS (`SKILL.md`)</span>
                    </div>
                    <pre className="text-xs font-mono text-[var(--text-primary)] whitespace-pre-wrap leading-relaxed max-h-[45vh] overflow-y-auto">
                      {selectedSkill.system_prompt}
                    </pre>
                  </div>
                </div>
              ) : (
                <div className="h-full flex items-center justify-center text-xs text-[var(--text-secondary)]">
                  Select a skill on the left to inspect its instructions.
                </div>
              )}
            </div>
          </div>
        )}
      </div>
    </div>
  );
};

import React, { useState, useEffect } from 'react';
import {
  X,
  FolderKanban,
  Plus,
  Trash2,
  Check,
  FileText,
  Sparkles,
  RefreshCw,
} from 'lucide-react';
import { ProjectItem, StorageFileItem } from '../types';

interface ProjectsModalProps {
  isOpen: boolean;
  onClose: () => void;
  apiKey?: string;
  projects: ProjectItem[];
  activeProjectId: string | null;
  onSelectProject: (projectId: string | null) => void;
  onProjectsUpdated: () => void;
}

const PROJECT_COLORS = [
  '#C96442',
  '#2E6F40',
  '#3B82F6',
  '#8B5CF6',
  '#D97706',
  '#EC4899',
];

export const ProjectsModal: React.FC<ProjectsModalProps> = ({
  isOpen,
  onClose,
  apiKey = '',
  projects,
  activeProjectId,
  onSelectProject,
  onProjectsUpdated,
}) => {
  const [selectedProject, setSelectedProject] = useState<ProjectItem | null>(null);
  const [isCreating, setIsCreating] = useState(false);
  const [name, setName] = useState('');
  const [description, setDescription] = useState('');
  const [instructions, setInstructions] = useState('');
  const [color, setColor] = useState(PROJECT_COLORS[0]);
  const [fileIds, setFileIds] = useState<string[]>([]);
  const [storageFiles, setStorageFiles] = useState<StorageFileItem[]>([]);
  const [saving, setSaving] = useState(false);

  const headers: Record<string, string> = {
    'Content-Type': 'application/json',
    ...(apiKey ? { 'X-API-Key': apiKey } : {}),
  };

  useEffect(() => {
    if (!isOpen) return;
    fetch('/api/files', { headers })
      .then((res) => (res.ok ? res.json() : []))
      .then((data) => setStorageFiles(Array.isArray(data) ? data : data.files || []))
      .catch(() => {});
  }, [isOpen]);

  useEffect(() => {
    if (selectedProject && !isCreating) {
      setName(selectedProject.name);
      setDescription(selectedProject.description);
      setInstructions(selectedProject.instructions);
      setColor(selectedProject.color || PROJECT_COLORS[0]);
      setFileIds(selectedProject.file_ids || []);
    }
  }, [selectedProject, isCreating]);

  if (!isOpen) return null;

  const startNewProject = () => {
    setSelectedProject(null);
    setIsCreating(true);
    setName('');
    setDescription('');
    setInstructions('');
    setColor(PROJECT_COLORS[0]);
    setFileIds([]);
  };

  const toggleFileScope = (fileId: string) => {
    setFileIds((prev) =>
      prev.includes(fileId) ? prev.filter((id) => id !== fileId) : [...prev, fileId]
    );
  };

  const handleSaveProject = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!name.trim()) return;
    setSaving(true);
    try {
      if (isCreating || !selectedProject) {
        const res = await fetch('/api/projects', {
          method: 'POST',
          headers,
          body: JSON.stringify({
            name: name.trim(),
            description: description.trim(),
            icon: 'FolderKanban',
            color,
            instructions: instructions.trim(),
            file_ids: fileIds,
          }),
        });
        if (res.ok) {
          const created = await res.json();
          setIsCreating(false);
          setSelectedProject(created);
          onProjectsUpdated();
        }
      } else {
        const res = await fetch(`/api/projects/${selectedProject.id}`, {
          method: 'PUT',
          headers,
          body: JSON.stringify({
            name: name.trim(),
            description: description.trim(),
            icon: 'FolderKanban',
            color,
            instructions: instructions.trim(),
            file_ids: fileIds,
          }),
        });
        if (res.ok) {
          const updated = await res.json();
          setSelectedProject(updated);
          onProjectsUpdated();
        }
      }
    } finally {
      setSaving(false);
    }
  };

  const handleDeleteProject = async (projectId: string) => {
    const res = await fetch(`/api/projects/${projectId}`, {
      method: 'DELETE',
      headers,
    });
    if (res.ok) {
      if (activeProjectId === projectId) onSelectProject(null);
      setSelectedProject(null);
      onProjectsUpdated();
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 backdrop-blur-xs p-4">
      <div className="bg-[var(--bg-primary)] border border-[var(--border-main)] rounded-2xl shadow-2xl w-full max-w-4xl h-[82vh] flex flex-col overflow-hidden animate-in fade-in zoom-in-95 duration-200">
        {/* Header */}
        <div className="px-6 py-4 border-b border-[var(--border-main)] flex items-center justify-between bg-[var(--bg-sidebar)]/60">
          <div className="flex items-center gap-3">
            <div className="w-9 h-9 rounded-xl bg-[var(--accent-warm)]/15 text-[var(--accent-warm)] flex items-center justify-center">
              <FolderKanban size={18} />
            </div>
            <div>
              <h2 className="font-serif text-lg font-medium text-[var(--text-primary)]">
                Claude Projects (Workspaces)
              </h2>
              <p className="text-xs text-[var(--text-secondary)]">
                Ground conversations in custom project instructions and scoped Knowledge Base files
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2">
            <button
              onClick={startNewProject}
              className="flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-[var(--accent-warm)] text-white text-xs font-medium hover:opacity-95 transition-opacity"
            >
              <Plus size={14} />
              <span>New Project</span>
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
        <div className="flex-1 flex overflow-hidden">
          {/* Left project list */}
          <div className="w-2/5 border-r border-[var(--border-main)] overflow-y-auto p-4 space-y-2">
            <button
              onClick={() => onSelectProject(null)}
              className={`w-full text-left p-3 rounded-xl border transition-all flex items-center justify-between ${
                activeProjectId === null
                  ? 'border-[var(--accent-warm)] bg-[var(--accent-warm)]/8'
                  : 'border-[var(--border-main)] bg-[var(--bg-card)] hover:bg-[var(--bg-hover)]/50'
              }`}
            >
              <span className="text-xs font-medium text-[var(--text-primary)]">
                No Active Project (Global Workspace)
              </span>
              {activeProjectId === null && (
                <span className="text-[10px] px-2 py-0.5 rounded-full bg-[var(--accent-warm)] text-white">
                  Default
                </span>
              )}
            </button>

            {projects.length === 0 ? (
              <div className="py-12 text-center text-xs text-[var(--text-secondary)]">
                No projects created yet. Click <strong>New Project</strong> to create a dedicated workspace.
              </div>
            ) : (
              projects.map((proj) => {
                const isActive = activeProjectId === proj.id;
                const isSelected = selectedProject?.id === proj.id && !isCreating;
                return (
                  <div
                    key={proj.id}
                    onClick={() => {
                      setIsCreating(false);
                      setSelectedProject(proj);
                    }}
                    className={`p-3 rounded-xl border transition-all cursor-pointer space-y-1.5 ${
                      isSelected
                        ? 'border-[var(--accent-warm)] bg-[var(--accent-warm)]/10'
                        : 'border-[var(--border-main)] bg-[var(--bg-card)] hover:bg-[var(--bg-hover)]/60'
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <div className="flex items-center gap-2 min-w-0">
                        <span
                          className="w-2.5 h-2.5 rounded-full shrink-0"
                          style={{ backgroundColor: proj.color || '#C96442' }}
                        />
                        <span className="text-xs font-medium text-[var(--text-primary)] truncate">
                          {proj.name}
                        </span>
                      </div>

                      <div className="flex items-center gap-1">
                        <button
                          onClick={(e) => {
                            e.stopPropagation();
                            onSelectProject(isActive ? null : proj.id);
                          }}
                          className={`px-2 py-0.5 rounded-md text-[10px] font-medium transition-colors ${
                            isActive
                              ? 'bg-[var(--accent-warm)] text-white'
                              : 'border border-[var(--border-main)] text-[var(--text-secondary)] hover:text-[var(--text-primary)]'
                          }`}
                        >
                          {isActive ? 'Active' : 'Use'}
                        </button>
                      </div>
                    </div>

                    {proj.description && (
                      <p className="text-[11px] text-[var(--text-secondary)] line-clamp-2">
                        {proj.description}
                      </p>
                    )}

                    <div className="flex items-center gap-3 text-[10px] text-[var(--text-secondary)]">
                      <span>{proj.file_ids?.length || 0} scoped files</span>
                      {proj.instructions && <span>• Custom instructions</span>}
                    </div>
                  </div>
                );
              })
            )}
          </div>

          {/* Right project editor */}
          <div className="w-3/5 overflow-y-auto p-6 bg-[var(--bg-card)]/40">
            {isCreating || selectedProject ? (
              <form onSubmit={handleSaveProject} className="space-y-4">
                <div className="flex items-center justify-between">
                  <h3 className="font-serif text-base font-medium text-[var(--text-primary)]">
                    {isCreating ? 'Create New Claude Project' : `Edit Project: ${selectedProject?.name}`}
                  </h3>
                  {selectedProject && !isCreating && (
                    <button
                      type="button"
                      onClick={() => handleDeleteProject(selectedProject.id)}
                      className="flex items-center gap-1 text-xs text-red-500 hover:underline"
                    >
                      <Trash2 size={13} />
                      <span>Delete</span>
                    </button>
                  )}
                </div>

                <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
                  <div className="md:col-span-2">
                    <label className="block text-[11px] font-medium text-[var(--text-secondary)] mb-1">
                      Project Name
                    </label>
                    <input
                      type="text"
                      value={name}
                      onChange={(e) => setName(e.target.value)}
                      placeholder="e.g. Q4 Financial Audit & Forecasting"
                      required
                      className="w-full px-3 py-2 rounded-xl bg-[var(--bg-input)] border border-[var(--border-main)] text-xs text-[var(--text-primary)] focus:outline-hidden focus:border-[var(--accent-warm)]"
                    />
                  </div>
                  <div>
                    <label className="block text-[11px] font-medium text-[var(--text-secondary)] mb-1">
                      Badge Color
                    </label>
                    <div className="flex items-center gap-2 pt-1.5">
                      {PROJECT_COLORS.map((c) => (
                        <button
                          key={c}
                          type="button"
                          onClick={() => setColor(c)}
                          className={`w-5 h-5 rounded-full transition-transform ${
                            color === c ? 'scale-125 ring-2 ring-[var(--text-primary)]' : ''
                          }`}
                          style={{ backgroundColor: c }}
                        />
                      ))}
                    </div>
                  </div>
                </div>

                <div>
                  <label className="block text-[11px] font-medium text-[var(--text-secondary)] mb-1">
                    Description
                  </label>
                  <input
                    type="text"
                    value={description}
                    onChange={(e) => setDescription(e.target.value)}
                    placeholder="Brief overview of this project workspace..."
                    className="w-full px-3 py-2 rounded-xl bg-[var(--bg-input)] border border-[var(--border-main)] text-xs text-[var(--text-primary)] focus:outline-hidden focus:border-[var(--accent-warm)]"
                  />
                </div>

                <div>
                  <label className="flex items-center gap-1.5 text-[11px] font-medium text-[var(--text-secondary)] mb-1">
                    <Sparkles size={12} className="text-[var(--accent-warm)]" />
                    <span>Project Custom Instructions (Injected into every chat in this Project)</span>
                  </label>
                  <textarea
                    rows={5}
                    value={instructions}
                    onChange={(e) => setInstructions(e.target.value)}
                    placeholder="Define domain terminology, formatting rules, coding conventions, or persona guidelines for this project..."
                    className="w-full px-3 py-2 rounded-xl bg-[var(--bg-input)] border border-[var(--border-main)] text-xs text-[var(--text-primary)] focus:outline-hidden focus:border-[var(--accent-warm)]"
                  />
                </div>

                <div>
                  <label className="flex items-center justify-between text-[11px] font-medium text-[var(--text-secondary)] mb-1.5">
                    <span>Project Knowledge Base Files (UUIDv7 Document Scope)</span>
                    <span className="text-[var(--accent-warm)]">{fileIds.length} selected</span>
                  </label>
                  <div className="max-h-40 overflow-y-auto rounded-xl border border-[var(--border-main)] bg-[var(--bg-input)] divide-y divide-[var(--border-main)]">
                    {storageFiles.length === 0 ? (
                      <div className="p-3 text-center text-[11px] text-[var(--text-secondary)]">
                        No uploaded Knowledge Base documents found. Upload documents via Storage Manager first.
                      </div>
                    ) : (
                      storageFiles.map((f) => {
                        const checked = fileIds.includes(f.id);
                        return (
                          <div
                            key={f.id}
                            onClick={() => toggleFileScope(f.id)}
                            className="px-3 py-2 flex items-center justify-between text-xs cursor-pointer hover:bg-[var(--bg-hover)]/50"
                          >
                            <div className="flex items-center gap-2 min-w-0">
                              <FileText size={13} className="text-[var(--text-secondary)] shrink-0" />
                              <span className="truncate text-[var(--text-primary)]">{f.filename}</span>
                            </div>
                            <div
                              className={`w-4 h-4 rounded flex items-center justify-center ${
                                checked
                                  ? 'bg-[var(--accent-warm)] text-white'
                                  : 'border border-[var(--border-main)]'
                              }`}
                            >
                              {checked && <Check size={10} />}
                            </div>
                          </div>
                        );
                      })
                    )}
                  </div>
                </div>

                <div className="flex justify-end gap-2 pt-2">
                  <button
                    type="submit"
                    disabled={saving}
                    className="flex items-center gap-1.5 px-4 py-2 rounded-xl bg-[var(--accent-warm)] text-white text-xs font-medium hover:opacity-95"
                  >
                    {saving ? <RefreshCw size={13} className="animate-spin" /> : <Check size={13} />}
                    <span>{isCreating ? 'Create Project' : 'Save Project'}</span>
                  </button>
                </div>
              </form>
            ) : (
              <div className="h-full flex flex-col items-center justify-center text-center p-6 text-xs text-[var(--text-secondary)]">
                <FolderKanban size={28} className="text-[var(--accent-warm)] mb-2 opacity-80" />
                <p>Select a Project on the left to edit its Custom Instructions and Knowledge Base files, or click <strong>New Project</strong>.</p>
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
};

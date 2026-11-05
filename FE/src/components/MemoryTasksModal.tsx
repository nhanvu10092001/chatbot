/**
 * @license
 * SPDX-License-Identifier: Apache-2.0
 */

import React, { useState, useEffect } from 'react';
import {
  X,
  Brain,
  CheckSquare,
  Plus,
  Trash2,
  Search,
  CheckCircle2,
  Circle,
  Clock,
  Star,
} from 'lucide-react';
import { UserMemoryItem, DailyTaskItem } from '../types';

interface MemoryTasksModalProps {
  isOpen: boolean;
  onClose: () => void;
  apiBase: string;
}

export default function MemoryTasksModal({
  isOpen,
  onClose,
  apiBase,
}: MemoryTasksModalProps) {
  const [activeTab, setActiveTab] = useState<'memories' | 'tasks'>('memories');
  const [memories, setMemories] = useState<UserMemoryItem[]>([]);
  const [tasks, setTasks] = useState<DailyTaskItem[]>([]);
  const [searchQuery, setSearchQuery] = useState('');

  // New Memory State
  const [newMemoryContent, setNewMemoryContent] = useState('');
  const [newMemoryCategory, setNewMemoryCategory] = useState('preference');
  const [newMemoryImportance, setNewMemoryImportance] = useState(3);

  // New Task State
  const [newTaskTitle, setNewTaskTitle] = useState('');
  const [newTaskPriority, setNewTaskPriority] = useState<'low' | 'medium' | 'high'>('medium');
  const [newTaskDue, setNewTaskDue] = useState('');

  const fetchMemoriesAndTasks = async () => {
    try {
      const [mRes, tRes] = await Promise.all([
        fetch(`${apiBase}/api/memories`),
        fetch(`${apiBase}/api/tasks`),
      ]);
      if (mRes.ok) {
        const md = await mRes.json();
        setMemories(md.memories || []);
      }
      if (tRes.ok) {
        const td = await tRes.json();
        setTasks(td.tasks || []);
      }
    } catch (e) {
      console.error('Error loading memories/tasks:', e);
    }
  };

  useEffect(() => {
    if (isOpen) {
      fetchMemoriesAndTasks();
    }
  }, [isOpen]);

  if (!isOpen) return null;

  const handleAddMemory = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newMemoryContent.trim()) return;
    await fetch(`${apiBase}/api/memories`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        content: newMemoryContent.trim(),
        category: newMemoryCategory,
        importance: newMemoryImportance,
      }),
    });
    setNewMemoryContent('');
    fetchMemoriesAndTasks();
  };

  const handleDeleteMemory = async (id: string) => {
    await fetch(`${apiBase}/api/memories/${id}`, { method: 'DELETE' });
    fetchMemoriesAndTasks();
  };

  const handleAddTask = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newTaskTitle.trim()) return;
    await fetch(`${apiBase}/api/tasks`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        title: newTaskTitle.trim(),
        priority: newTaskPriority,
        status: 'todo',
        due_date: newTaskDue.trim() || undefined,
      }),
    });
    setNewTaskTitle('');
    setNewTaskDue('');
    fetchMemoriesAndTasks();
  };

  const handleToggleTaskStatus = async (task: DailyTaskItem) => {
    const nextStatus = task.status === 'done' ? 'todo' : 'done';
    await fetch(`${apiBase}/api/tasks/${task.id}`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ status: nextStatus, priority: task.priority }),
    });
    fetchMemoriesAndTasks();
  };

  const handleDeleteTask = async (id: string) => {
    await fetch(`${apiBase}/api/tasks/${id}`, { method: 'DELETE' });
    fetchMemoriesAndTasks();
  };

  const filteredMemories = memories.filter((m) =>
    !searchQuery.trim()
      ? true
      : m.content.toLowerCase().includes(searchQuery.toLowerCase()) ||
        m.category.toLowerCase().includes(searchQuery.toLowerCase())
  );

  const filteredTasks = tasks.filter((t) =>
    !searchQuery.trim()
      ? true
      : t.title.toLowerCase().includes(searchQuery.toLowerCase())
  );

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-[#141413]/35 backdrop-blur-[2px] font-sans">
      <div
        className="relative w-full max-w-3xl bg-[#FAF9F5] border border-[#DCD4C2] rounded-2xl shadow-[0_16px_48px_rgba(20,20,19,0.18)] overflow-hidden flex flex-col h-[82vh] text-[#141413]"
        id="memory-tasks-modal"
      >
        {/* Header */}
        <div className="flex items-center justify-between px-6 py-4 bg-[#F5F4ED] border-b border-[#E5E0D6]">
          <div className="flex items-center gap-2.5">
            <Brain className="size-5 text-[#c96442]" />
            <div>
              <h2 className="font-serif text-lg font-medium text-[#141413]">
                Claude Personal Memory &amp; Daily Tasks
              </h2>
              <p className="text-xs text-[#5b5950]">
                Persistent facts Claude remembers across conversations and your personal task board
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="p-1.5 rounded-lg text-[#5b5950] hover:text-[#141413] hover:bg-[#EAE4D3] transition cursor-pointer"
          >
            <X className="size-5" />
          </button>
        </div>

        {/* Sub-bar: Tabs + Search */}
        <div className="flex flex-wrap items-center justify-between gap-3 px-6 py-3 bg-[#F5F4ED]/60 border-b border-[#E5E0D6]">
          <div className="flex items-center gap-1.5">
            <button
              type="button"
              onClick={() => setActiveTab('memories')}
              className={`flex items-center gap-1.5 px-3.5 py-1.5 rounded-xl text-xs font-medium transition cursor-pointer ${
                activeTab === 'memories'
                  ? 'bg-[#c96442] text-white'
                  : 'text-[#5b5950] hover:bg-[#EAE4D3]'
              }`}
            >
              <Brain className="size-3.5" />
              <span>Memories ({memories.length})</span>
            </button>
            <button
              type="button"
              onClick={() => setActiveTab('tasks')}
              className={`flex items-center gap-1.5 px-3.5 py-1.5 rounded-xl text-xs font-medium transition cursor-pointer ${
                activeTab === 'tasks'
                  ? 'bg-[#c96442] text-white'
                  : 'text-[#5b5950] hover:bg-[#EAE4D3]'
              }`}
            >
              <CheckSquare className="size-3.5" />
              <span>Daily Tasks ({tasks.length})</span>
            </button>
          </div>

          <div className="flex items-center gap-2 px-3 py-1.5 bg-white border border-[#DCD4C2] rounded-xl w-full sm:w-64">
            <Search className="size-3.5 text-[#8a8780]" />
            <input
              type="text"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Filter memories or tasks..."
              className="w-full text-xs bg-transparent focus:outline-none text-[#141413]"
            />
          </div>
        </div>

        {/* Content */}
        <div className="flex-1 overflow-y-auto p-6 space-y-5">
          {activeTab === 'memories' ? (
            <>
              {/* Add Memory Form */}
              <form
                onSubmit={handleAddMemory}
                className="flex flex-col sm:flex-row gap-2 bg-white p-3.5 rounded-2xl border border-[#E5E0D6]"
              >
                <input
                  type="text"
                  value={newMemoryContent}
                  onChange={(e) => setNewMemoryContent(e.target.value)}
                  placeholder="Add a durable fact or preference for Claude to remember..."
                  className="flex-1 px-3 py-2 rounded-xl bg-[#F5F4ED] border border-[#E5E0D6] text-xs focus:outline-none focus:border-[#c96442]"
                />
                <select
                  value={newMemoryCategory}
                  onChange={(e) => setNewMemoryCategory(e.target.value)}
                  className="px-3 py-2 rounded-xl bg-[#F5F4ED] border border-[#E5E0D6] text-xs"
                >
                  <option value="preference">Preference</option>
                  <option value="fact">Fact</option>
                  <option value="project">Project</option>
                  <option value="contact">Contact</option>
                  <option value="note">Note</option>
                </select>
                <select
                  value={newMemoryImportance}
                  onChange={(e) => setNewMemoryImportance(Number(e.target.value))}
                  className="px-2.5 py-2 rounded-xl bg-[#F5F4ED] border border-[#E5E0D6] text-xs"
                  title="Importance (1-5)"
                >
                  {[5, 4, 3, 2, 1].map((n) => (
                    <option key={n} value={n}>
                      Priority {n}★
                    </option>
                  ))}
                </select>
                <button
                  type="submit"
                  className="inline-flex items-center justify-center gap-1.5 px-4 py-2 rounded-xl bg-[#c96442] hover:bg-[#b1573a] text-white text-xs font-medium cursor-pointer shrink-0"
                >
                  <Plus className="size-3.5" />
                  <span>Remember</span>
                </button>
              </form>

              {filteredMemories.length === 0 ? (
                <div className="text-center py-12 text-xs text-[#8a8780]">
                  No saved memories yet. Tell Claude "Remember that I prefer..." in chat or add one above.
                </div>
              ) : (
                <div className="space-y-2.5">
                  {filteredMemories.map((m) => (
                    <div
                      key={m.id}
                      className="flex items-start justify-between gap-3 p-3.5 rounded-2xl bg-white border border-[#E5E0D6] hover:border-[#DCD4C2] transition"
                    >
                      <div className="space-y-1 flex-1">
                        <div className="flex items-center gap-2">
                          <span className="px-2 py-0.5 rounded-full bg-[#EAE4D3] text-[#3d3a35] text-[10px] font-mono uppercase">
                            {m.category}
                          </span>
                          <span className="inline-flex items-center text-[10px] text-[#c96442]">
                            {Array.from({ length: m.importance || 3 }).map((_, i) => (
                              <Star key={i} className="size-2.5 fill-[#c96442]" />
                            ))}
                          </span>
                        </div>
                        <p className="text-sm text-[#141413] leading-relaxed">{m.content}</p>
                      </div>
                      <button
                        type="button"
                        onClick={() => handleDeleteMemory(m.id)}
                        className="p-1.5 rounded-lg text-[#8a8780] hover:text-[#b53333] hover:bg-[#b53333]/10 transition cursor-pointer"
                        title="Delete memory"
                      >
                        <Trash2 className="size-4" />
                      </button>
                    </div>
                  ))}
                </div>
              )}
            </>
          ) : (
            <>
              {/* Add Task Form */}
              <form
                onSubmit={handleAddTask}
                className="flex flex-col sm:flex-row gap-2 bg-white p-3.5 rounded-2xl border border-[#E5E0D6]"
              >
                <input
                  type="text"
                  value={newTaskTitle}
                  onChange={(e) => setNewTaskTitle(e.target.value)}
                  placeholder="Add a personal daily task or reminder..."
                  className="flex-1 px-3 py-2 rounded-xl bg-[#F5F4ED] border border-[#E5E0D6] text-xs focus:outline-none focus:border-[#c96442]"
                />
                <select
                  value={newTaskPriority}
                  onChange={(e) => setNewTaskPriority(e.target.value as any)}
                  className="px-3 py-2 rounded-xl bg-[#F5F4ED] border border-[#E5E0D6] text-xs"
                >
                  <option value="high">High Priority</option>
                  <option value="medium">Medium Priority</option>
                  <option value="low">Low Priority</option>
                </select>
                <input
                  type="text"
                  value={newTaskDue}
                  onChange={(e) => setNewTaskDue(e.target.value)}
                  placeholder="Due date (optional)"
                  className="px-3 py-2 rounded-xl bg-[#F5F4ED] border border-[#E5E0D6] text-xs w-full sm:w-36"
                />
                <button
                  type="submit"
                  className="inline-flex items-center justify-center gap-1.5 px-4 py-2 rounded-xl bg-[#c96442] hover:bg-[#b1573a] text-white text-xs font-medium cursor-pointer shrink-0"
                >
                  <Plus className="size-3.5" />
                  <span>Add Task</span>
                </button>
              </form>

              {filteredTasks.length === 0 ? (
                <div className="text-center py-12 text-xs text-[#8a8780]">
                  No daily tasks yet.
                </div>
              ) : (
                <div className="space-y-2">
                  {filteredTasks.map((t) => {
                    const isDone = t.status === 'done';
                    return (
                      <div
                        key={t.id}
                        className={`flex items-center justify-between gap-3 p-3.5 rounded-2xl border transition ${
                          isDone
                            ? 'bg-[#F5F4ED]/60 border-[#E5E0D6] opacity-65'
                            : 'bg-white border-[#E5E0D6]'
                        }`}
                      >
                        <div className="flex items-center gap-3 min-w-0 flex-1">
                          <button
                            type="button"
                            onClick={() => handleToggleTaskStatus(t)}
                            className="text-[#c96442] hover:scale-110 transition cursor-pointer shrink-0"
                          >
                            {isDone ? (
                              <CheckCircle2 className="size-5 fill-[#c96442] text-white" />
                            ) : (
                              <Circle className="size-5 text-[#8a8780]" />
                            )}
                          </button>
                          <div className="min-w-0 flex-1">
                            <div
                              className={`text-sm font-medium ${
                                isDone ? 'line-through text-[#8a8780]' : 'text-[#141413]'
                              }`}
                            >
                              {t.title}
                            </div>
                            <div className="flex items-center gap-2 text-[11px] text-[#8a8780] mt-0.5">
                              <span
                                className={`px-1.5 py-0.2 rounded font-mono uppercase text-[9.5px] ${
                                  t.priority === 'high'
                                    ? 'bg-[#b53333]/12 text-[#b53333]'
                                    : t.priority === 'medium'
                                      ? 'bg-[#c96442]/15 text-[#c96442]'
                                      : 'bg-[#EAE4D3] text-[#5b5950]'
                                }`}
                              >
                                {t.priority}
                              </span>
                              {t.due_date && (
                                <span className="inline-flex items-center gap-1">
                                  <Clock className="size-3" />
                                  {t.due_date}
                                </span>
                              )}
                            </div>
                          </div>
                        </div>

                        <button
                          type="button"
                          onClick={() => handleDeleteTask(t.id)}
                          className="p-1.5 rounded-lg text-[#8a8780] hover:text-[#b53333] hover:bg-[#b53333]/10 transition cursor-pointer"
                        >
                          <Trash2 className="size-4" />
                        </button>
                      </div>
                    );
                  })}
                </div>
              )}
            </>
          )}
        </div>
      </div>
    </div>
  );
}

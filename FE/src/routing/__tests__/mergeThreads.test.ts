import { describe, expect, it } from 'vitest';
import type { ChatSession, Message } from '../../types';
import {
  mergeServerAndLocalThreads,
  normalizeThreadsPayload,
  type RawChatThread,
} from '../mergeThreads';

const defaults = { modelId: 'default-model', systemInstruction: 'SYS', temperature: 0.7 };

const msg = (id: string, timestamp: number, role: Message['role'] = 'user'): Message => ({
  id,
  role,
  content: id,
  timestamp,
});

const local = (overrides: Partial<ChatSession> & { id: string }): ChatSession => ({
  title: 'local',
  messages: [],
  createdAt: 1,
  ...overrides,
});

describe('normalizeThreadsPayload', () => {
  it('unwraps the backend { threads: [...] } shape', () => {
    expect(normalizeThreadsPayload({ threads: [{ id: 'a' }] })).toEqual([{ id: 'a' }]);
  });

  it('accepts an empty list (distinct from a failed fetch)', () => {
    expect(normalizeThreadsPayload({ threads: [] })).toEqual([]);
    expect(normalizeThreadsPayload([])).toEqual([]);
  });

  it('accepts a bare array', () => {
    expect(normalizeThreadsPayload([{ id: 'a' }])).toEqual([{ id: 'a' }]);
  });

  it('returns null for unexpected payloads', () => {
    expect(normalizeThreadsPayload(null)).toBeNull();
    expect(normalizeThreadsPayload({})).toBeNull();
    expect(normalizeThreadsPayload({ threads: 'nope' })).toBeNull();
    expect(normalizeThreadsPayload('x')).toBeNull();
  });

  it('drops entries without a usable id', () => {
    expect(normalizeThreadsPayload({ threads: [{ id: '' }, { title: 'x' }, null, { id: 'ok' }] })).toEqual([
      { id: 'ok' },
    ]);
  });
});

describe('mergeServerAndLocalThreads', () => {
  it('returns local sessions unchanged when the server fetch failed', () => {
    const l = [local({ id: 'a' })];
    expect(mergeServerAndLocalThreads(null, l, defaults)).toBe(l);
  });

  it('uses server content and fills defaults for threads unknown locally', () => {
    const server: RawChatThread[] = [
      { id: 's1', title: 'From server', isStarred: true, projectId: 'p1', messages: [msg('m1', 5)], updatedAt: 10 },
    ];
    const [s] = mergeServerAndLocalThreads(server, [], defaults);
    expect(s).toMatchObject({
      id: 's1',
      title: 'From server',
      starred: true,
      projectId: 'p1',
      modelId: 'default-model',
      systemInstruction: 'SYS',
      temperature: 0.7,
      createdAt: 10,
    });
    expect(s.messages.map((m) => m.id)).toEqual(['m1']);
  });

  it('server wins for title/starred/project/messages; local keeps fields the server does not store', () => {
    const server: RawChatThread[] = [
      { id: 'a', title: 'Renamed elsewhere', starred: false, projectId: null, messages: [msg('m1', 1)], updatedAt: 100 },
    ];
    const l = [
      local({
        id: 'a',
        title: 'Old',
        starred: true,
        projectId: 'p',
        messages: [msg('x', 1)],
        modelId: 'my-model',
        thinkingMode: true,
        responseStyle: 'concise',
        activeSkillIds: ['s'],
        systemInstruction: 'custom',
        temperature: 0.2,
        createdAt: 42,
      }),
    ];
    const [m] = mergeServerAndLocalThreads(server, l, defaults);
    expect(m).toMatchObject({
      title: 'Renamed elsewhere',
      starred: false,
      projectId: undefined,
      modelId: 'my-model',
      thinkingMode: true,
      responseStyle: 'concise',
      activeSkillIds: ['s'],
      systemInstruction: 'custom',
      temperature: 0.2,
      createdAt: 42,
    });
    expect(m.messages.map((x) => x.id)).toEqual(['m1']);
  });

  it('keeps local messages when the server copy is a lagging prefix (failed sync)', () => {
    const server: RawChatThread[] = [{ id: 'a', messages: [msg('m1', 1)], updatedAt: 10 }];
    const l = [local({ id: 'a', messages: [msg('m1', 1), msg('m2', 20, 'model')] })];
    const [m] = mergeServerAndLocalThreads(server, l, defaults);
    expect(m.messages.map((x) => x.id)).toEqual(['m1', 'm2']);
  });

  it('does NOT resurrect messages deleted on another device (server newer than local)', () => {
    const server: RawChatThread[] = [{ id: 'a', messages: [msg('m1', 1)], updatedAt: 50 }];
    const l = [local({ id: 'a', messages: [msg('m1', 1), msg('m2', 20)] })];
    const [m] = mergeServerAndLocalThreads(server, l, defaults);
    expect(m.messages.map((x) => x.id)).toEqual(['m1']);
  });

  it('server wins when histories diverge (not a prefix)', () => {
    const server: RawChatThread[] = [{ id: 'a', messages: [msg('e1', 1)], updatedAt: 1 }];
    const l = [local({ id: 'a', messages: [msg('m1', 1), msg('m2', 99)] })];
    const [m] = mergeServerAndLocalThreads(server, l, defaults);
    expect(m.messages.map((x) => x.id)).toEqual(['e1']);
  });

  it('keeps local-only threads, de-duplicates ids and orders by most recent activity', () => {
    const server: RawChatThread[] = [
      { id: 'srv-new', updatedAt: 300 },
      { id: 'srv-old', updatedAt: 100 },
      { id: 'srv-new', updatedAt: 1 }, // duplicate id from server is ignored
    ];
    const l = [
      local({ id: 'local-mid', createdAt: 200 }),
      local({ id: 'local-old', createdAt: 5 }),
      local({ id: 'local-mid', createdAt: 999 }), // duplicate local id is ignored
    ];
    const merged = mergeServerAndLocalThreads(server, l, defaults);
    expect(merged.map((s) => s.id)).toEqual(['srv-new', 'local-mid', 'srv-old', 'local-old']);
  });

  it('handles non-array server messages', () => {
    const [m] = mergeServerAndLocalThreads([{ id: 'a', messages: 'bad' }], [], defaults);
    expect(m.messages).toEqual([]);
  });
});

/**
 * @license
 * SPDX-License-Identifier: Apache-2.0
 */

import type { ChatSession, Message } from '../types';

/** Thread shape returned by `GET /api/chat/threads` (fields are loosely typed on purpose). */
export interface RawChatThread {
  id: string;
  title?: string | null;
  starred?: boolean | null;
  isStarred?: boolean | null;
  projectId?: string | null;
  modelId?: string | null;
  systemInstruction?: string | null;
  temperature?: number | null;
  messages?: unknown;
  createdAt?: number | null;
  updatedAt?: number | null;
}

export interface ThreadDefaults {
  modelId: string;
  systemInstruction: string;
  temperature: number;
}

/**
 * Normalize the `/api/chat/threads` payload. The backend returns `{ threads: [...] }`;
 * a bare array is also accepted. Anything else is treated as a failed fetch (`null`).
 */
export function normalizeThreadsPayload(data: unknown): RawChatThread[] | null {
  const list = Array.isArray(data)
    ? data
    : data && typeof data === 'object' && Array.isArray((data as { threads?: unknown }).threads)
      ? (data as { threads: unknown[] }).threads
      : null;
  if (!list) return null;
  return list.filter(
    (t): t is RawChatThread =>
      Boolean(t) && typeof t === 'object' && typeof (t as RawChatThread).id === 'string' && (t as RawChatThread).id.trim() !== ''
  );
}

function lastTimestamp(messages: Message[]): number {
  for (let i = messages.length - 1; i >= 0; i--) {
    const ts = messages[i]?.timestamp;
    if (typeof ts === 'number' && Number.isFinite(ts)) return ts;
  }
  return 0;
}

/** True if `prefix` message ids are exactly the first N ids of `full`. */
function isIdPrefix(prefix: Message[], full: Message[]): boolean {
  if (prefix.length > full.length) return false;
  for (let i = 0; i < prefix.length; i++) {
    if (prefix[i]?.id !== full[i]?.id) return false;
  }
  return true;
}

/**
 * Merge the server thread list with the locally cached sessions.
 *
 *  - Server is authoritative for `title`, `starred`, `projectId` and (normally) `messages`.
 *  - Fields the backend does not persist (model, system instruction, temperature, thinking
 *    mode, style, skills, createdAt, ...) are kept from the local copy when present.
 *  - If the local copy strictly extends the server messages (same ids as a prefix) and its
 *    newest message is newer than the server `updatedAt`, the server copy is lagging
 *    (e.g. a failed end-of-stream sync) and the local messages are kept.
 *  - Threads that exist only locally (never synced) are kept. They are NOT pushed to the
 *    server here, so threads deleted on another device are not resurrected server-side.
 *  - Result is ordered by most recent activity (server `updatedAt`, or for local-only
 *    threads their newest message / creation time).
 *  - `server === null` (fetch failed) → local sessions are returned unchanged.
 */
export function mergeServerAndLocalThreads(
  server: RawChatThread[] | null,
  local: ChatSession[],
  defaults: ThreadDefaults
): ChatSession[] {
  if (server === null) return local;

  const localById = new Map(local.map((s) => [s.id, s]));
  const seen = new Set<string>();
  const merged: Array<{ session: ChatSession; activity: number; order: number }> = [];

  for (const t of server) {
    if (seen.has(t.id)) continue;
    seen.add(t.id);

    const localCopy = localById.get(t.id);
    const serverMessages: Message[] = Array.isArray(t.messages) ? (t.messages as Message[]) : [];
    const serverUpdatedAt = typeof t.updatedAt === 'number' ? t.updatedAt : 0;

    let messages = serverMessages;
    if (
      localCopy &&
      localCopy.messages.length > serverMessages.length &&
      isIdPrefix(serverMessages, localCopy.messages) &&
      lastTimestamp(localCopy.messages) > serverUpdatedAt
    ) {
      messages = localCopy.messages;
    }

    merged.push({
      order: merged.length,
      activity: Math.max(serverUpdatedAt, messages === serverMessages ? 0 : lastTimestamp(messages)),
      session: {
        ...localCopy,
        id: t.id,
        title: t.title || localCopy?.title || 'Conversation',
        starred: Boolean(t.starred ?? t.isStarred),
        projectId: t.projectId || undefined,
        modelId: localCopy?.modelId || t.modelId || defaults.modelId,
        systemInstruction:
          localCopy?.systemInstruction || t.systemInstruction || defaults.systemInstruction,
        temperature: localCopy?.temperature ?? t.temperature ?? defaults.temperature,
        messages,
        createdAt: localCopy?.createdAt || t.createdAt || t.updatedAt || Date.now(),
      },
    });
  }

  for (const s of local) {
    if (!seen.has(s.id)) {
      seen.add(s.id);
      merged.push({
        order: merged.length,
        activity: Math.max(typeof s.createdAt === 'number' ? s.createdAt : 0, lastTimestamp(s.messages || [])),
        session: s,
      });
    }
  }

  // Most recent activity first; ties keep their original (server) order.
  merged.sort((a, b) => b.activity - a.activity || a.order - b.order);
  return merged.map((m) => m.session);
}

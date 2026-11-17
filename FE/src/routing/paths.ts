/**
 * @license
 * SPDX-License-Identifier: Apache-2.0
 */

import { generatePath } from 'react-router';

/**
 * Canonical client-side route patterns.
 *
 * The URL is the single source of truth for which chat thread is open:
 *   - `/`                   → new (empty) chat, no active thread
 *   - `/threads/:threadId`  → the thread with that id (if it belongs to the user)
 */
export const ROUTES = {
  home: '/',
  thread: '/threads/:threadId',
} as const;

/** Build the URL for a thread. `generatePath` percent-encodes the id safely. */
export function threadPath(threadId: string): string {
  return generatePath(ROUTES.thread, { threadId });
}

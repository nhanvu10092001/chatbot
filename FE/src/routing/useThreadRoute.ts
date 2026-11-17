/**
 * @license
 * SPDX-License-Identifier: Apache-2.0
 */

import { useCallback, useEffect, useMemo, useRef } from 'react';
import { useLocation, useMatch, useNavigate } from 'react-router';
import { ROUTES, threadPath } from './paths';

/** Lifecycle of the user's thread list. */
export type ThreadsLoadStatus = 'idle' | 'loading' | 'ready';

export interface UseThreadRouteOptions {
  /** Ids of all threads currently known to the client for the signed-in user. */
  sessionIds: readonly string[];
  /** Whether the thread list has finished loading. Redirects only happen when `ready`. */
  status: ThreadsLoadStatus;
  /** Called once per unknown thread id that the user landed on (e.g. to show a toast). */
  onMissingThread?: (threadId: string) => void;
}

export interface NavigateThreadOptions {
  replace?: boolean;
}

export interface UseThreadRouteResult {
  /** Raw `:threadId` from the URL (may be unknown / not yet loaded). */
  routeThreadId: string | null;
  /** `routeThreadId` only if it refers to a known thread, otherwise `null`. */
  activeSessionId: string | null;
  /** True while the URL points at a thread but the thread list is not loaded yet. */
  isResolvingThread: boolean;
  goToThread: (threadId: string, options?: NavigateThreadOptions) => void;
  goHome: (options?: NavigateThreadOptions) => void;
  /** Record that a thread was deleted in this tab so landing on it later does not toast. */
  markThreadDeleted: (threadId: string) => void;
}

/**
 * Binds the active chat thread to the URL (`/threads/:threadId`).
 *
 * Design rules:
 *  - The URL is the single source of truth; there is no separate "active id" state.
 *  - An id that is not in the user's thread list is never treated as active, so it can
 *    never be used to call thread-scoped APIs.
 *  - Unknown ids are redirected to `/` (history `replace`) only once the list is `ready`,
 *    so deep links are not dropped while threads are still loading.
 */
export function useThreadRoute({
  sessionIds,
  status,
  onMissingThread,
}: UseThreadRouteOptions): UseThreadRouteResult {
  const navigate = useNavigate();
  const { pathname } = useLocation();
  const match = useMatch(ROUTES.thread);
  const routeThreadId = match?.params.threadId ?? null;

  const knownIds = useMemo(() => new Set(sessionIds), [sessionIds]);

  const activeSessionId = routeThreadId !== null && knownIds.has(routeThreadId) ? routeThreadId : null;
  const isResolvingThread = routeThreadId !== null && status !== 'ready';

  const routeThreadIdRef = useRef(routeThreadId);
  routeThreadIdRef.current = routeThreadId;
  const pathnameRef = useRef(pathname);
  pathnameRef.current = pathname;

  const onMissingThreadRef = useRef(onMissingThread);
  onMissingThreadRef.current = onMissingThread;

  const locallyDeletedRef = useRef<Set<string>>(new Set());
  const lastReportedMissingRef = useRef<string | null>(null);

  useEffect(() => {
    if (status !== 'ready' || routeThreadId === null || knownIds.has(routeThreadId)) {
      return;
    }
    navigate(ROUTES.home, { replace: true });
    if (
      !locallyDeletedRef.current.has(routeThreadId) &&
      lastReportedMissingRef.current !== routeThreadId
    ) {
      lastReportedMissingRef.current = routeThreadId;
      onMissingThreadRef.current?.(routeThreadId);
    }
  }, [status, routeThreadId, knownIds, navigate]);

  // Allow the same unknown id to be reported again after the user has left it.
  useEffect(() => {
    if (routeThreadId === null) {
      lastReportedMissingRef.current = null;
    }
  }, [routeThreadId]);

  const goToThread = useCallback(
    (threadId: string, options?: NavigateThreadOptions) => {
      if (!threadId || threadId === routeThreadIdRef.current) return;
      navigate(threadPath(threadId), { replace: Boolean(options?.replace) });
    },
    [navigate]
  );

  const goHome = useCallback(
    (options?: NavigateThreadOptions) => {
      if (pathnameRef.current === ROUTES.home) return;
      navigate(ROUTES.home, { replace: Boolean(options?.replace) });
    },
    [navigate]
  );

  const markThreadDeleted = useCallback((threadId: string) => {
    locallyDeletedRef.current.add(threadId);
  }, []);

  return {
    routeThreadId,
    activeSessionId,
    isResolvingThread,
    goToThread,
    goHome,
    markThreadDeleted,
  };
}

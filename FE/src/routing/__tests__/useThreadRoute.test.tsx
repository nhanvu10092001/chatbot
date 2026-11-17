import { StrictMode, useEffect, useState } from 'react';
import { act, cleanup, render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it } from 'vitest';
import { createMemoryRouter, Outlet, RouterProvider } from 'react-router';
import { buildRoutes } from '../routes';
import { useThreadRoute, type ThreadsLoadStatus, type UseThreadRouteResult } from '../useThreadRoute';

afterEach(cleanup);

function setup(opts: {
  path: string;
  ids?: string[];
  status?: ThreadsLoadStatus;
  strict?: boolean;
}) {
  const api: {
    setIds: (ids: string[]) => void;
    setStatus: (s: ThreadsLoadStatus) => void;
    route: UseThreadRouteResult;
  } = {} as never;
  const missing: string[] = [];
  let mounts = 0;

  function Layout() {
    const [ids, setIds] = useState<string[]>(opts.ids ?? []);
    const [status, setStatus] = useState<ThreadsLoadStatus>(opts.status ?? 'ready');
    api.setIds = setIds;
    api.setStatus = setStatus;
    api.route = useThreadRoute({
      sessionIds: ids,
      status,
      onMissingThread: (id) => missing.push(id),
    });
    useEffect(() => {
      mounts++;
    }, []);
    return (
      <>
        <Outlet />
        <div data-testid="active">{api.route.activeSessionId ?? 'none'}</div>
        <div data-testid="resolving">{String(api.route.isResolvingThread)}</div>
      </>
    );
  }

  const router = createMemoryRouter(buildRoutes(Layout), { initialEntries: [opts.path] });
  const tree = <RouterProvider router={router} />;
  render(opts.strict ? <StrictMode>{tree}</StrictMode> : tree);

  return {
    router,
    api,
    missing,
    mounts: () => mounts,
    path: () => router.state.location.pathname,
    active: () => screen.getByTestId('active').textContent,
    resolving: () => screen.getByTestId('resolving').textContent,
  };
}

describe('useThreadRoute', () => {
  it('opens a deep-linked thread that belongs to the user', () => {
    const t = setup({ path: '/threads/a', ids: ['a', 'b'] });
    expect(t.active()).toBe('a');
    expect(t.resolving()).toBe('false');
    expect(t.missing).toEqual([]);
  });

  it('`/` has no active thread', () => {
    const t = setup({ path: '/', ids: ['a'] });
    expect(t.active()).toBe('none');
    expect(t.path()).toBe('/');
  });

  it('keeps a deep link while threads are loading, then resolves it', async () => {
    const t = setup({ path: '/threads/a', ids: [], status: 'loading' });
    expect(t.path()).toBe('/threads/a');
    expect(t.active()).toBe('none');
    expect(t.resolving()).toBe('true');
    expect(t.missing).toEqual([]);

    await act(async () => {
      t.api.setIds(['a']);
      t.api.setStatus('ready');
    });
    expect(t.path()).toBe('/threads/a');
    expect(t.active()).toBe('a');
    expect(t.resolving()).toBe('false');
  });

  it('does not redirect while idle (signed out / auth check), preserving the deep link', () => {
    const t = setup({ path: '/threads/a', ids: [], status: 'idle' });
    expect(t.path()).toBe('/threads/a');
    expect(t.missing).toEqual([]);
  });

  it('redirects an unknown / foreign thread id to `/` with REPLACE and reports it once', async () => {
    const t = setup({ path: '/threads/zzz', ids: ['a'] });
    await act(async () => {});
    expect(t.path()).toBe('/');
    expect(t.router.state.historyAction).toBe('REPLACE');
    expect(t.active()).toBe('none');
    expect(t.missing).toEqual(['zzz']);
  });

  it('reports a missing thread only once under StrictMode', async () => {
    const t = setup({ path: '/threads/zzz', ids: ['a'], strict: true });
    await act(async () => {});
    expect(t.path()).toBe('/');
    expect(t.missing).toEqual(['zzz']);
  });

  it('a thread deleted in this tab redirects home without a "missing" report', async () => {
    const t = setup({ path: '/threads/a', ids: ['a', 'b'] });
    await act(async () => {
      t.api.route.markThreadDeleted('a');
      t.api.setIds(['b']);
    });
    expect(t.path()).toBe('/');
    expect(t.missing).toEqual([]);
  });

  it('goToThread pushes a history entry; Back/Forward switch the active thread', async () => {
    const t = setup({ path: '/threads/a', ids: ['a', 'b'] });
    await act(async () => t.api.route.goToThread('b'));
    expect(t.path()).toBe('/threads/b');
    expect(t.router.state.historyAction).toBe('PUSH');
    expect(t.active()).toBe('b');

    await act(async () => {
      await t.router.navigate(-1);
    });
    expect(t.active()).toBe('a');
    expect(t.router.state.historyAction).toBe('POP');

    await act(async () => {
      await t.router.navigate(1);
    });
    expect(t.active()).toBe('b');
  });

  it('goToThread to the current thread does not create a history entry', async () => {
    const t = setup({ path: '/threads/a', ids: ['a'] });
    const keyBefore = t.router.state.location.key;
    await act(async () => t.api.route.goToThread('a'));
    expect(t.router.state.location.key).toBe(keyBefore);
  });

  it('goToThread with replace uses REPLACE', async () => {
    const t = setup({ path: '/threads/a', ids: ['a', 'b'] });
    await act(async () => t.api.route.goToThread('b', { replace: true }));
    expect(t.path()).toBe('/threads/b');
    expect(t.router.state.historyAction).toBe('REPLACE');
  });

  it('goHome navigates to `/` and is a no-op when already there', async () => {
    const t = setup({ path: '/threads/a', ids: ['a'] });
    await act(async () => t.api.route.goHome());
    expect(t.path()).toBe('/');
    expect(t.active()).toBe('none');
    const keyBefore = t.router.state.location.key;
    await act(async () => t.api.route.goHome());
    expect(t.router.state.location.key).toBe(keyBefore);
  });

  it('round-trips ids with characters that need encoding', async () => {
    const weird = 'a b/c?d';
    const t = setup({ path: '/', ids: [weird] });
    await act(async () => t.api.route.goToThread(weird));
    expect(t.active()).toBe(weird);
    expect(t.missing).toEqual([]);
  });

  it('a newly created thread is never flagged missing when ids update before the URL', async () => {
    const t = setup({ path: '/', ids: ['a'] });
    await act(async () => {
      t.api.setIds(['new', 'a']); // same order as App: sessions first, then navigate
      t.api.route.goToThread('new');
    });
    expect(t.path()).toBe('/threads/new');
    expect(t.active()).toBe('new');
    expect(t.missing).toEqual([]);
  });
});

describe('route table', () => {
  it('redirects unknown paths to `/`', async () => {
    const t = setup({ path: '/some/unknown/path', ids: [] });
    await act(async () => {});
    expect(t.path()).toBe('/');
  });

  it('never remounts the app layout when switching threads (state/WebSocket survive)', async () => {
    const t = setup({ path: '/', ids: ['a', 'b'] });
    await act(async () => t.api.route.goToThread('a'));
    await act(async () => t.api.route.goToThread('b'));
    await act(async () => t.api.route.goHome());
    await act(async () => {
      await t.router.navigate(-1);
    });
    expect(t.active()).toBe('b');
    expect(t.mounts()).toBe(1);
  });
});

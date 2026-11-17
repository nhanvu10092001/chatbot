import { act, cleanup, fireEvent, render } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { createMemoryRouter, RouterProvider } from 'react-router';
import Sidebar from '../../components/Sidebar';
import type { ChatSession } from '../../types';

afterEach(cleanup);

const sessions: ChatSession[] = [
  { id: 'thread-1', title: 'First thread', messages: [], createdAt: 2 },
  { id: 'thread-2', title: 'Second thread', messages: [], createdAt: 1 },
];

function renderSidebar(overrides: { isMobileOpen?: boolean; onToggleMobile?: () => void } = {}) {
  const onDeleteSession = vi.fn();
  const onToggleMobile = overrides.onToggleMobile ?? vi.fn();
  const router = createMemoryRouter(
    [
      {
        path: '*',
        element: (
          <Sidebar
            sessions={sessions}
            activeSessionId="thread-1"
            onNewSession={vi.fn()}
            onDeleteSession={onDeleteSession}
            onRenameSession={vi.fn()}
            onToggleStarSession={vi.fn()}
            onOpenSettings={vi.fn()}
            isMobileOpen={overrides.isMobileOpen ?? false}
            onToggleMobile={onToggleMobile}
            documents={[]}
            isUploading={false}
            onUploadFile={vi.fn()}
            onRefreshDocuments={vi.fn()}
            onOpenStorageModal={vi.fn()}
            selectedFileIds={[]}
            onToggleSelectFile={vi.fn()}
            apiBase=""
          />
        ),
      },
    ],
    { initialEntries: ['/threads/thread-1'] }
  );
  const utils = render(<RouterProvider router={router} />);
  return { ...utils, router, onDeleteSession, onToggleMobile };
}

describe('Sidebar thread links', () => {
  it('renders each thread as a real link to /threads/:id', () => {
    const { container } = renderSidebar();
    const first = container.querySelector('a[href="/threads/thread-1"]');
    const second = container.querySelector('a[href="/threads/thread-2"]');
    expect(first).not.toBeNull();
    expect(second).not.toBeNull();
    expect(first?.getAttribute('aria-current')).toBe('page');
    expect(second?.getAttribute('aria-current')).toBeNull();
  });

  it('does not nest interactive controls inside the link (valid HTML)', () => {
    const { container } = renderSidebar();
    container.querySelectorAll('a[href^="/threads/"]').forEach((a) => {
      expect(a.querySelector('button, a, input')).toBeNull();
    });
  });

  it('plain click navigates client-side', async () => {
    const { container, router } = renderSidebar();
    const link = container.querySelector('a[href="/threads/thread-2"]')!;
    await act(async () => {
      fireEvent.click(link, { button: 0 });
    });
    expect(router.state.location.pathname).toBe('/threads/thread-2');
  });

  it('modifier click is left to the browser (new tab) and does not navigate in-app', async () => {
    const { container, router } = renderSidebar();
    const link = container.querySelector('a[href="/threads/thread-2"]')!;
    await act(async () => {
      fireEvent.click(link, { button: 0, metaKey: true });
    });
    expect(router.state.location.pathname).toBe('/threads/thread-1');
  });

  it('closes the mobile drawer on plain click only', async () => {
    const onToggleMobile = vi.fn();
    const { container } = renderSidebar({ isMobileOpen: true, onToggleMobile });
    const links = container.querySelectorAll('a[href="/threads/thread-2"]');
    const link = links[links.length - 1];
    await act(async () => {
      fireEvent.click(link, { button: 0, ctrlKey: true });
    });
    expect(onToggleMobile).not.toHaveBeenCalled();
    await act(async () => {
      fireEvent.click(link, { button: 0 });
    });
    expect(onToggleMobile).toHaveBeenCalledTimes(1);
  });

  it('delete button deletes without navigating to the thread', async () => {
    const { container, router, onDeleteSession } = renderSidebar();
    const del = container.querySelector('#delete-btn-thread-2') as HTMLButtonElement;
    await act(async () => {
      fireEvent.click(del);
    });
    expect(onDeleteSession).toHaveBeenCalledWith('thread-2');
    expect(router.state.location.pathname).toBe('/threads/thread-1');
  });
});

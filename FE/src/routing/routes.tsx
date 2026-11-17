/**
 * @license
 * SPDX-License-Identifier: Apache-2.0
 */

import type { ComponentType } from 'react';
import { Navigate, type RouteObject } from 'react-router';
import RouteErrorFallback from './RouteErrorFallback';

/**
 * Route table.
 *
 * The layout component (App) is the single parent route; children render `null` and the
 * layout renders an `<Outlet />`. Do NOT render the app from sibling routes: React would
 * remount it when moving between `/` and `/threads/:id`, dropping state, the WebSocket and
 * any in-flight streams.
 */
export function buildRoutes(Layout: ComponentType): RouteObject[] {
  return [
    {
      path: '/',
      Component: Layout,
      errorElement: <RouteErrorFallback />,
      children: [
        { index: true, element: null },
        { path: 'threads/:threadId', element: null },
        { path: '*', element: <Navigate to="/" replace /> },
      ],
    },
  ];
}

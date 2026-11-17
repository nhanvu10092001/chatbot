/**
 * @license
 * SPDX-License-Identifier: Apache-2.0
 */

import { createBrowserRouter } from 'react-router';
import App from '../App';
import { buildRoutes } from './routes';

export const router = createBrowserRouter(buildRoutes(App));

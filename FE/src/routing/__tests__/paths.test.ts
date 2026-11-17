import { describe, expect, it } from 'vitest';
import { matchPath } from 'react-router';
import { ROUTES, threadPath } from '../paths';

describe('threadPath', () => {
  it('builds /threads/:id for a UUID', () => {
    expect(threadPath('0192f3a4-7b8c-7def-8123-456789abcdef')).toBe(
      '/threads/0192f3a4-7b8c-7def-8123-456789abcdef'
    );
  });

  it('percent-encodes unsafe characters and round-trips through the route pattern', () => {
    const weird = 'a b/c?d#e%f';
    const path = threadPath(weird);
    expect(path).not.toContain(' ');
    expect(path.split('/').length).toBe(3); // the "/" inside the id must be encoded
    // The router decodes the segment back to the original id (see useThreadRoute round-trip test).
    expect(decodeURIComponent(path.slice('/threads/'.length))).toBe(weird);
    expect(matchPath(ROUTES.thread, path)).not.toBeNull();
  });

  it('does not match the home route', () => {
    expect(matchPath(ROUTES.thread, ROUTES.home)).toBeNull();
  });
});

// @vitest-environment node
import { existsSync } from 'node:fs'
import { join } from 'node:path'
import { expect, test } from 'vitest'
import { ANONYMOUS_GATES } from '@helpers/gates'
import { OLD_UNIVERSE_TABS, universe_access } from '@helpers/universe_pages'

const PAGES = join(__dirname, '../../src/pages')

test('signed out, only Locations is open', () => {
    expect(Object.values(universe_access(ANONYMOUS_GATES)).some(Boolean)).toBe(false)
})

test('each page opens with its own right (#4246)', () => {
    const access = universe_access({ ...ANONYMOUS_GATES, user_id: 1, gate_source: 'features', features: ['structures.timers.view', 'intel.standings'] })
    expect(access.timers).toBe(true)
    expect(access.affiliations).toBe(true)
})

test('every old tab has a page now (#4246)', () => {
    for (const path of Object.values(OLD_UNIVERSE_TABS))
        expect(existsSync(join(PAGES, `${path.slice(0, -1)}.astro`)) || existsSync(join(PAGES, path, 'index.astro')), path).toBe(true)
})

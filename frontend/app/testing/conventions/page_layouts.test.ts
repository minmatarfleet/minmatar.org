// @vitest-environment node
import { globSync, readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { expect, test } from 'vitest'

/** Every page of these sections is on PageLayout (#4007), so its title, tabs and buttons are where every other page has them. */
const PAGES = resolve(__dirname, '../../src/pages')
const SECTIONS = ['structures', 'industry', 'market', 'ships']

// The order summary is being taken out, and the 3D view fills the screen.
const NOT_MOVED = ['industry/orders/summary.astro', 'ships/fittings/render/[fitting_id].astro']

const OLD_LAYOUT = /@components\/page\/(PageWide|PageDefault|PageLanding|PageHeading)\.astro/

test.each(SECTIONS)('no page in %s has a layout or a header of its own', (section) => {
    const files = globSync(`${section}{.astro,/**/*.astro}`, { cwd: PAGES })
    expect(files.length).toBeGreaterThan(0)
    const old = files.filter((file) => !NOT_MOVED.includes(file) && OLD_LAYOUT.test(readFileSync(resolve(PAGES, file), 'utf8')))
    expect(old).toEqual([])
})

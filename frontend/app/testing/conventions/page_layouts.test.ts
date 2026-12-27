// @vitest-environment node
import { globSync, readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { expect, test } from 'vitest'

/** Every page of these sections is on PageLayout (#4007), so its title, tabs and buttons are where every other page has them. */
const PAGES = resolve(__dirname, '../../src/pages')
const SECTIONS = ['structures', 'industry', 'market', 'ships', 'alliance/tribes', 'alliance/corporations']

// The 3D view, the corporation slideshow and the quiz fill the screen.
const NOT_MOVED = [
    'ships/fittings/render/[fitting_id].astro',
    'alliance/corporations.astro',
    'alliance/corporations/quiz/index.astro',
    'alliance/corporations/quiz/result.astro',
]

const OLD_LAYOUT = /@components\/page\/(PageWide|PageDefault|PageLanding|PageHeading)\.astro/

test('no page of the moved sections has a layout or a header of its own', () => {
    const files = SECTIONS.flatMap((section) => {
        const pages = globSync(`${section}{.astro,/**/*.astro}`, { cwd: PAGES })
        expect(pages.length, section).toBeGreaterThan(0)
        return pages
    })
    const old = files.filter((file) => !NOT_MOVED.includes(file) && OLD_LAYOUT.test(readFileSync(resolve(PAGES, file), 'utf8')))
    expect(old).toEqual([])
})

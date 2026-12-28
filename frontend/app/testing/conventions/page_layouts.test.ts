// @vitest-environment node
import { existsSync, globSync, readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { expect, test } from 'vitest'

/** Every page is on PageLayout (#4007), so its title, tabs and buttons are where every other page has them. */
const SRC = resolve(__dirname, '../../src')

// PageLanding is only the full-width column. These bring their own header, or fill the screen.
const OWN_HEADER = [
    // The Admin screens share this one.
    'components/blocks/admin/AdminPage.astro',
    'pages/manage/kit.astro',
    // The monthly reports.
    'components/blocks/amamake-market/AmamakeMarketReportLanding.astro',
    'components/blocks/newsletter/NewsletterLanding.astro',
    'components/blocks/warzone/WarzoneReportLanding.astro',
    // The corporation slideshow, the quiz and the 3D views fill the screen.
    'pages/alliance/corporations.astro',
    'pages/alliance/corporations/quiz/index.astro',
    'pages/alliance/corporations/quiz/result.astro',
    'pages/celestials.astro',
    'pages/ships/fittings/render/[fitting_id].astro',
    // Only its members-only gate, which has the page's title.
    'pages/alliance/propaganda/[post_id].astro',
    'pages/403.astro',
    'pages/404.astro',
    'pages/500.astro',
]

const files = globSync('**/*.astro', { cwd: SRC })
const importing = (names: string) => {
    const pattern = new RegExp(`@components/page/(partials/)?(${names})\\.astro`)
    return files.filter((file) => pattern.test(readFileSync(resolve(SRC, file), 'utf8')))
}

test('no page has a layout of its own but the ones that fill the screen', () => {
    expect(importing('PageLanding').sort()).toEqual([...OWN_HEADER].sort())
})

// The front page of Our story lays the header out over its cover.
test('only PageLayout and Our story draw the page header', () => {
    expect(importing('PageHeading').sort()).toEqual(['components/page/PageLayout.astro', 'pages/alliance/story.astro'])
})

test('the old layouts are gone', () => {
    for (const name of ['PageWide', 'PageDefault', 'PageAside', 'PageActions', 'partials/PageHeader'])
        expect(existsSync(resolve(SRC, `components/page/${name}.astro`)), name).toBe(false)
})

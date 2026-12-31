// The fittings list (#3802): open on a list, search across everything, open a fit.
// The list names each hull from the SDE, so these need the snapshot.

import { readFile } from 'node:fs/promises'

import { assert, test } from '../harness.mjs'

const shot = async (page, name) => {
    if (process.env.E2E_SHOTS) await page.screenshot({ path: `${process.env.E2E_SHOTS}/${name}.png` })
}

const SDE = { needs_sde: true }

const cards = (page) => page.locator('.fitting-card:visible')
const no_overflow = async (page) => {
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)
    assert.ok(overflow <= 0, `the page is ${overflow}px too wide`)
}

for (const width of ['desktop', 'phone']) {
    test(`the first visit opens on Solo, the next on the last pick @${width}`, async ({ visit }) => {
        const { page } = await visit('member', '/ships/fittings/', { width, expect_status: 200 })
        assert.equal(await (await page.locator('.section-tab.is-active').textContent()).trim(), 'Solo')
        await no_overflow(page)
        await shot(page, `fittings-first-visit-${width}`)
        await page.locator('.section-tab', { hasText: 'Small gang' }).click()
        await page.getByRole('heading', { name: 'Rail Links Brutix' }).waitFor()
        assert.equal(await cards(page).count(), 1)
        await no_overflow(page)

        await page.goto(new URL('/ships/fittings/', page.url()).href)
        await page.getByRole('heading', { name: 'Rail Links Brutix' }).waitFor()
        assert.equal(await (await page.locator('.section-tab.is-active').textContent()).trim(), 'Small gang')
    }, SDE)

    test(`a search looks in every area and stays in the link @${width}`, async ({ visit }) => {
        const { page } = await visit('member', '/ships/fittings/?area=pve', { width, expect_status: 200 })
        await page.getByText('No fits here yet.').waitFor()
        const search = page.getByRole('searchbox', { name: 'Search every fit' })
        await search.fill('battlecruiser BRUTIX')
        await page.getByRole('heading', { name: 'Rail Links Brutix' }).waitFor()
        assert.equal(await cards(page).count(), 1)
        assert.equal(await cards(page).locator('b').first().innerText(), 'battlecruiser')
        assert.equal(await page.getByText('No fits here yet.').isVisible(), false)
        assert.equal(new URL(page.url()).searchParams.get('q'), 'battlecruiser BRUTIX')
        await no_overflow(page)

        await search.fill('no such ship')
        await page.getByText('No fits match “no such ship”.').waitFor()
        await search.fill('')
        await page.getByText('No fits here yet.').waitFor()
        assert.equal(new URL(page.url()).searchParams.has('q'), false)
    }, SDE)

    test(`the fits shown, or all of them, download as one file @${width}`, async ({ visit }) => {
        const { page } = await visit('member', '/ships/fittings/?area=small_gang', { width, expect_status: 200 })
        const download = async (name) => {
            await page.getByRole('button', { name: 'Download' }).click()
            await no_overflow(page)
            const [file] = await Promise.all([page.waitForEvent('download'), page.getByRole('link', { name }).click()])
            assert.match(file.suggestedFilename(), /^minmatar-fleet-fits-\d{8}\.xml$/)
            return await readFile(await file.path(), 'utf8')
        }
        const fits_in = (xml) => [...xml.matchAll(/<fitting name="([^"]*)"/g)].map(([, name]) => name)

        const shown = await download('Shown here (1)')
        assert.ok(fits_in(shown)[0].includes('Rail Links Brutix'), shown)
        assert.match(shown, /<shipType value="Brutix Navy Issue" \/>/)
        assert.ok(fits_in(await download(/^Every fit/)).length > fits_in(shown).length)

        const search = page.getByRole('searchbox', { name: 'Search every fit' })
        await search.fill('rifter')
        await page.getByRole('heading', { name: 'Rail Links Brutix' }).waitFor({ state: 'hidden' })
        const found = fits_in(await download(/^Shown here/))
        assert.ok(found.length > 0 && found.every((name) => name.includes('Rifter')), found.join())

        await search.fill('no such ship')
        await page.getByText('No fits match “no such ship”.').waitFor()
        await page.getByRole('button', { name: 'Download' }).click()
        await page.getByRole('link', { name: /^Every fit/ }).waitFor()
        assert.equal(await page.getByRole('link', { name: /^Shown here/ }).count(), 0)
        await no_overflow(page)
    }, SDE)

    test(`four areas are tabs and the rest are in More @${width}`, async ({ visit }) => {
        const { page } = await visit('member', '/ships/fittings/?area=small_gang', { width, expect_status: 200 })
        const row = () => page.locator('.section-tab:visible').allInnerTexts().then((labels) => labels.map((label) => label.trim().toLowerCase()))
        const more = page.getByRole('button', { name: 'More sections' })
        await more.click()
        await page.locator('.section-tabs-more-menu a:visible').first().waitFor()
        assert.deepEqual(await row(), ['solo', 'small gang', 'fleets', 'capitals'])
        const listed = (await page.locator('.section-tabs-more-menu a:visible').allInnerTexts()).map((label) => label.trim())
        assert.deepEqual(listed.slice(0, 5), ['Faction warfare', 'Industry', 'Exploration', 'PVE', 'Structures'])
        await no_overflow(page)

        await page.locator('.section-tabs-more-menu a:visible', { hasText: 'Faction warfare' }).click()
        await page.waitForURL(/area=faction_warfare/)
        await more.waitFor()
        const open = await row()
        assert.equal(open.at(-1), 'faction warfare')
        assert.deepEqual(open.slice(0, -1), width === 'phone' ? ['solo', 'small gang'] : ['solo', 'small gang', 'fleets', 'capitals'])
        await no_overflow(page)
    }, SDE)

    test(`the whole card opens the fit over the list @${width}`, async ({ visit }) => {
        const { page } = await visit('member', '/ships/fittings/?area=small_gang', { width, expect_status: 200 })
        assert.equal(await page.getByText('View', { exact: true }).count(), 0)
        // The ship's picture and the far edge are both the link.
        const card = cards(page).first()
        const box = await card.boundingBox()
        for (const x of [20, box.width - 4]) {
            const name = await page.evaluate(([left, top]) => document.elementFromPoint(left, top).closest('a')?.textContent, [box.x + x, box.y + box.height / 2])
            assert.equal(name, 'Rail Links Brutix Navy Issue')
        }
        await card.click({ position: { x: 20, y: box.height / 2 } })
        const viewer = page.locator('dialog.fitting-view')
        await viewer.getByRole('tab', { name: 'Overview' }).waitFor()
        // Its page is an icon, sized for a thumb, beside the X.
        const full_page = viewer.getByRole('link', { name: 'Open full page' })
        assert.equal((await full_page.innerText()).trim(), '')
        assert.match(await full_page.getAttribute('href'), /\/ships\/fittings\//)
        // Both in one read: the phone's drawer may still be sliding up.
        const [icon, close] = await full_page.evaluate((link) => [link, link.closest('dialog').querySelector('.fitting-view__close')]
            .map((el) => { const { x, y, width, height } = el.getBoundingClientRect(); return { x, y, width, height } }))
        assert.ok(icon.x + icon.width <= close.x && Math.abs(icon.y + icon.height / 2 - close.y - close.height / 2) <= 1, 'the icon is not beside the X')
        if (width === 'phone') assert.ok(Math.round(icon.width) >= 44 && Math.round(icon.height) >= 44, `the icon is ${icon.width} x ${icon.height}`)
        assert.equal(new URL(page.url()).pathname, '/ships/fittings/')
    }, SDE)
}

test('after a search the first click opens the fit, and closing it stays on the list', async ({ visit }) => {
    const { page } = await visit('member', '/ships/fittings/?area=small_gang', { expect_status: 200 })
    await page.getByRole('searchbox', { name: 'Search every fit' }).fill('brutix')
    await page.waitForURL(/q=brutix/)
    let loads = 0
    page.on('request', (request) => { if (new URL(request.url()).pathname === '/ships/fittings/') loads++ })
    const viewer = page.locator('dialog.fitting-view')
    for (const leave of [() => viewer.getByRole('button', { name: 'Close' }).click(), () => page.goBack()]) {
        await cards(page).first().getByRole('link').click()
        await viewer.getByRole('tab', { name: 'Overview' }).waitFor()
        // The list loading again would have closed it by now.
        await page.waitForTimeout(1500)
        assert.ok(await viewer.isVisible(), 'the fit closed itself')
        await leave()
        await viewer.waitFor({ state: 'hidden' })
        await page.waitForURL((url) => url.hash === '')
        assert.equal(new URL(page.url()).searchParams.get('q'), 'brutix')
    }
    await page.waitForTimeout(500)
    assert.equal(loads, 0, 'the list loaded again')
}, SDE)

for (const [screen, viewport] of Object.entries({ desktop: { width: 1440, height: 900 }, tablet: { width: 1000, height: 900 }, phone: { width: 390, height: 844 } })) {
    test(`the search lines up with the cards @${screen}`, async ({ visit }) => {
        const { page } = await visit('member', '/ships/fittings/?q=brutix', { width: 'desktop', expect_status: 200 })
        await page.setViewportSize(viewport)
        await page.getByRole('heading', { name: 'Rail Links Brutix' }).waitFor()
        // The search is as wide as one of four cards. On a phone the whole line, with its filter button, is as wide as the list.
        const [search, card] = await page.evaluate((pair) => pair.map((selector) => {
            const { left, right } = document.querySelector(selector).getBoundingClientRect()
            return { left, right }
        }), screen === 'phone' ? ['.filter-line', '.fitting-browser__list'] : ['.filter-line .search-field', '.fitting-card:not([hidden])'])
        const shape = await page.evaluate(() => {
            const { width, height } = document.querySelector('.fitting-card:not([hidden])').getBoundingClientRect()
            return { columns: getComputedStyle(document.querySelector('.fitting-browser__list')).gridTemplateColumns.split(' ').length, ratio: (width / height).toFixed(1) }
        })
        assert.deepEqual(shape, { desktop: { columns: 4, ratio: '1.5' }, tablet: { columns: 3, ratio: '1.5' }, phone: { columns: 2, ratio: '1.3' } }[screen])
        assert.ok(Math.abs(search.left - card.left) <= 1, JSON.stringify({ search, card }))
        // A tablet has three cards a row, and the search stays a quarter.
        assert.ok(screen === 'tablet' || Math.abs(search.right - card.right) <= 1, JSON.stringify({ search, card }))
        await no_overflow(page)
        await shot(page, `fittings-search-${screen}`)
    }, SDE)
}

test('no tab looks open during a search @desktop', async ({ visit }) => {
    const { page } = await visit('member', '/ships/fittings/?area=small_gang', { width: 'desktop', expect_status: 200 })
    const look = (name) => page.locator('.section-tab', { hasText: name }).evaluate((tab) => {
        const { color, borderBottomColor } = getComputedStyle(tab)
        return `${color} ${borderBottomColor}`
    })
    assert.notEqual(await look('Small gang'), await look('Solo'))
    await page.getByRole('searchbox', { name: 'Search every fit' }).fill('rifter')
    await page.getByRole('heading', { name: 'Rail Links Brutix' }).waitFor({ state: 'hidden' })
    assert.equal(await look('Small gang'), await look('Solo'))
    assert.equal(await page.locator('.section-tab[aria-current]').count(), 0)
}, SDE)

test('the label for the new player box on a phone stays hidden on a desktop @desktop', async ({ visit }) => {
    const { page } = await visit('member', '/ships/fittings/?area=pve', { width: 'desktop', expect_status: 200 })
    // The production build loads the label's own style after the list's; the dev server doesn't.
    const moved = await page.evaluate(() => {
        const styles = [...document.querySelectorAll('style')].filter((style) => /\.ship-outline-label\[data-astro/.test(style.textContent))
        styles.forEach((style) => document.head.append(style))
        return styles.length
    })
    assert.ok(moved > 0, 'no style of the label found to move')
    const label = page.locator('.fitting-browser__group > .ship-outline-label')
    // Its own style, because an empty area hides the whole list.
    assert.equal(await label.evaluate((element) => getComputedStyle(element).display), 'none')
}, SDE)

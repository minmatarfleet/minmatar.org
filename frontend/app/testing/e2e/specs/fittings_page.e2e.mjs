// The fittings list (#3802): pick what you do once, search across everything, open a fit.
// The list names each hull from the SDE, so these need the snapshot.

import { readFile } from 'node:fs/promises'

import { assert, test } from '../harness.mjs'

const SDE = { needs_sde: true }

const cards = (page) => page.locator('.fitting-card:visible')
const no_overflow = async (page) => {
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)
    assert.ok(overflow <= 0, `the page is ${overflow}px too wide`)
}

for (const width of ['desktop', 'phone']) {
    test(`the first visit asks what you do, the next opens there @${width}`, async ({ visit }) => {
        const { page } = await visit('member', '/ships/fittings/', { width, expect_status: 200 })
        assert.equal(await cards(page).count(), 0)
        await no_overflow(page)
        await page.getByRole('link', { name: 'Small gang' }).click()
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
        if (width === 'phone') await page.getByRole('button', { name: 'Search every fit' }).click()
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

        if (width === 'phone') await page.getByRole('button', { name: 'Search every fit' }).click()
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

    test(`View opens the fit over the list @${width}`, async ({ visit }) => {
        const { page } = await visit('member', '/ships/fittings/?area=small_gang', { width, expect_status: 200 })
        // On a phone the whole row is the link.
        if (width === 'phone') await cards(page).locator('img').click({ force: true })
        else await page.getByRole('link', { name: 'View Rail Links Brutix' }).click()
        const viewer = page.locator('dialog.fitting-view')
        await viewer.getByRole('tab', { name: 'Fitting' }).waitFor()
        // Its page is an icon, sized for a thumb, beside the X.
        const full_page = viewer.getByRole('link', { name: 'Open full page' })
        assert.equal((await full_page.innerText()).trim(), '')
        assert.match(await full_page.getAttribute('href'), /\/ships\/fittings\//)
        const [icon, close] = [await full_page.boundingBox(), await viewer.getByRole('button', { name: 'Close' }).boundingBox()]
        assert.ok(icon.x + icon.width <= close.x && Math.abs(icon.y + icon.height / 2 - close.y - close.height / 2) <= 1, 'the icon is not beside the X')
        if (width === 'phone') assert.ok(icon.width >= 44 && icon.height >= 44, `the icon is ${icon.width} x ${icon.height}`)
        assert.equal(new URL(page.url()).pathname, '/ships/fittings/')
    }, SDE)
}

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

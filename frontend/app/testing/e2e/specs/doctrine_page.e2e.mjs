// The doctrine list (DoctrinesList) and a doctrine's page (DoctrineDetails): the
// search, the ship that opens its fit, and the row of doctrines at the bottom.

import { assert, test } from '../harness.mjs'

const SDE = { needs_sde: true }

// By name: the seed doesn't promise a doctrine its number.
async function open_ac_rifters(visit, width) {
    const { page } = await visit('member', '/ships/doctrines/', { width, expect_status: 200 })
    await page.locator('.doctrine-tile', { hasText: 'AC Rifters' }).getByRole('link').click()
    await page.getByRole('heading', { name: 'AC Rifters', level: 1 }).waitFor()
    return page
}

for (const width of ['desktop', 'phone']) {
    test(`a doctrine is found by its ship @${width}`, async ({ visit }) => {
        const { page } = await visit('member', '/ships/doctrines/', { width, expect_status: 200 })
        const doctrine = page.locator('.doctrine-tile', { hasText: 'AC Rifters' })
        await doctrine.waitFor()
        const search = page.getByRole('searchbox', { name: 'Find a doctrine or a ship' })
        await search.fill('no such ship')
        await page.getByText('No doctrine or ship by that name.').waitFor()
        assert.equal(await doctrine.isVisible(), false)
        await search.fill('rifter')
        await doctrine.getByRole('link').click()
        await page.getByRole('heading', { name: 'AC Rifters', level: 1 }).waitFor()
    }, SDE)

    test(`a card opens the fit over the doctrine and Back closes it @${width}`, async ({ visit }) => {
        const page = await open_ac_rifters(visit, width)
        const card = page.locator('.doctrine-ship').first()
        const box = await card.boundingBox()
        assert.ok(box && box.x + box.width <= page.viewportSize().width + 1, 'a card overflows the page')

        const doctrine_url = page.url()
        await card.getByRole('heading').click()
        const fit = page.getByRole('dialog', { name: 'AC Rifter' })
        await fit.locator('.fitting-ring__stage').waitFor()
        assert.ok(await fit.getByRole('button', { name: 'Copy fit', exact: true }).isVisible())
        await page.goBack()
        await fit.waitFor({ state: 'hidden' })
        assert.equal(page.url(), doctrine_url)
    }, SDE)

    test(`the row of doctrines rests on the bottom of the window, over nothing @${width}`, async ({ visit }) => {
        const page = await open_ac_rifters(visit, width)
        const row = page.getByRole('navigation', { name: 'Other doctrines' })
        await page.evaluate(() => window.scrollTo(0, document.documentElement.scrollHeight))
        const box = await row.boundingBox()
        assert.equal(Math.round(box.y + box.height), page.viewportSize().height)
        const ships = await page.locator('.doctrine-details').boundingBox()
        assert.ok(ships.y + ships.height <= box.y, 'the row covers the end of the page')
        assert.equal(await row.locator('[aria-current="page"]').innerText().then((name) => name.trim().toLowerCase()), 'ac rifters')
    }, SDE)
}

test('a click in the middle of a ship opens its fit: no Copy in the way', async ({ visit }) => {
    const page = await open_ac_rifters(visit, 'desktop')
    const card = page.locator('.doctrine-ship').first()
    await card.hover()
    assert.equal(await card.getByRole('button').count(), 0)
    await card.locator('.doctrine-ship__picture').click()
    await page.getByRole('dialog', { name: 'AC Rifter' }).getByRole('tab', { name: 'Purchase' }).waitFor()
}, SDE)

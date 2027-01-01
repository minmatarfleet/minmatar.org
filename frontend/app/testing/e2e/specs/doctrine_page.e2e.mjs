// The doctrine list (DoctrinesList) and a doctrine's page (DoctrineDetails): the
// search, the ship that opens its fit, and the row of doctrines at the bottom.

import { assert, test } from '../harness.mjs'

const SDE = { needs_sde: true }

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
        const { page } = await visit('member', '/ships/doctrines/1/', { width, expect_status: 200 })
        const card = page.locator('.doctrine-ship').first()
        const box = await card.boundingBox()
        assert.ok(box && box.x + box.width <= page.viewportSize().width + 1, 'a card overflows the page')

        const doctrine_url = page.url()
        await card.getByRole('heading').click()
        const fit = page.getByRole('dialog', { name: 'AC Rifter' })
        await fit.getByRole('heading', { name: 'High', exact: true }).waitFor()
        assert.ok(await fit.getByRole('button', { name: 'Copy fit', exact: true }).isVisible())
        await page.goBack()
        await fit.waitFor({ state: 'hidden' })
        assert.equal(page.url(), doctrine_url)
    }, SDE)

    test(`the row of doctrines rests on the bottom of the window, over nothing @${width}`, async ({ visit }) => {
        const { page } = await visit('member', '/ships/doctrines/1/', { width, expect_status: 200 })
        const row = page.getByRole('navigation', { name: 'Other doctrines' })
        await page.evaluate(() => window.scrollTo(0, document.documentElement.scrollHeight))
        const box = await row.boundingBox()
        assert.equal(Math.round(box.y + box.height), page.viewportSize().height)
        const ships = await page.locator('.doctrine-details').boundingBox()
        assert.ok(ships.y + ships.height <= box.y, 'the row covers the end of the page')
        assert.equal(await row.locator('[aria-current="page"]').innerText().then((name) => name.trim().toLowerCase()), 'ac rifters')
    }, SDE)
}

test('hovering a ship on a desktop offers Copy', async ({ visit }) => {
    const { page } = await visit('member', '/ships/doctrines/1/', { width: 'desktop', expect_status: 200 })
    const card = page.locator('.doctrine-ship').first()
    await card.hover()
    const copy = card.getByRole('button', { name: /^Copy fit/ })
    assert.equal(await copy.evaluate((button) => getComputedStyle(button).opacity), '1')
    await page.evaluate(() => { navigator.clipboard.writeText = async () => {} })
    await copy.click()
    await page.locator('.toasts').getByText(/ copied$/).waitFor()
    assert.equal(await copy.innerText(), 'Copy')
}, SDE)

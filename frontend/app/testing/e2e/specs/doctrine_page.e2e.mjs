// The doctrine list (DoctrinesList) and a doctrine's page (DoctrineDetails): the
// tab of each place, the ship that opens its fit, and the row of doctrines at the bottom.

import { assert, test } from '../harness.mjs'

const SDE = { needs_sde: true }

// By name: the seed doesn't promise a doctrine its number.
async function open_ac_rifters(visit, width) {
    const { page } = await visit('member', '/ships/doctrines/?tab=home', { width, expect_status: 200 })
    await page.locator('.doctrine-tile', { hasText: 'AC Rifters' }).getByRole('link').click()
    await page.getByRole('heading', { name: 'AC Rifters', level: 1 }).waitFor()
    return page
}

for (const width of ['desktop', 'phone']) {
    test(`the list opens on the deployment, and the address keeps the other tab @${width}`, async ({ visit }) => {
        const { page } = await visit('member', '/ships/doctrines/', { width, expect_status: 200 })
        const tabs = page.getByRole('navigation', { name: 'Doctrines by place' })
        const open = () => tabs.locator('[aria-current="page"]').textContent().then((name) => name.trim())
        const names = () => page.locator('.doctrine-tile h2').allTextContents()
        assert.equal(await open(), 'Assah')
        const deployed = await names()
        assert.ok(deployed.includes('Tackle Slashers') && !deployed.includes('AC Rifters'), JSON.stringify(deployed))

        await tabs.getByRole('link', { name: 'Home' }).click()
        await page.waitForURL('**/ships/doctrines/?tab=home')
        await page.locator('.doctrine-tile', { hasText: 'AC Rifters' }).waitFor()
        assert.equal(await open(), 'Home')
        assert.ok((await names()).includes('Tackle Slashers'), 'flown from both, so in both tabs')
        await page.reload()
        assert.equal(await open(), 'Home')

        // Cards are one size, but the last of an odd number on a phone is as wide as the list.
        const { widths, list } = await page.evaluate(() => ({
            widths: [...document.querySelectorAll('.doctrine-tile')].map((tile) => Math.round(tile.getBoundingClientRect().width)),
            list: Math.round(document.querySelector('.doctrines').getBoundingClientRect().width),
        }))
        const last_is_wide = width === 'phone' && widths.length % 2 === 1
        const same = last_is_wide ? widths.slice(0, -1) : widths
        assert.ok(same.every((tile) => Math.abs(tile - same[0]) <= 1), JSON.stringify(widths))
        assert.ok(Math.abs(same[0] * (width === 'phone' ? 2 : 3) - list) < 30, JSON.stringify({ widths, list }))
        if (last_is_wide) assert.equal(widths.at(-1), list)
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

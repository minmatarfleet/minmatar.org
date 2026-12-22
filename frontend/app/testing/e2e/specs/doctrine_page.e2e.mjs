// The doctrine page's ship cards (DoctrineShipCard): the card opens the fit
// over the page, and Copy is beside it on phones too.

import { assert, test } from '../harness.mjs'

const SDE = { needs_sde: true }

for (const width of ['desktop', 'phone']) {
    test(`a card opens the fit over the doctrine and Back closes it @${width}`, async ({ visit }) => {
        const { page } = await visit('member', '/ships/doctrines/1/', { width, expect_status: 200 })
        const card = page.locator('.doctrine-ship').first()
        const box = await card.boundingBox()
        assert.ok(box && box.x + box.width <= page.viewportSize().width + 1, 'a card overflows the page')
        assert.ok(await card.getByRole('button', { name: /^Copy fit/ }).isVisible())

        const doctrine_url = page.url()
        await card.locator('.doctrine-ship__link').click()
        const fit = page.getByRole('dialog', { name: 'AC Rifter' })
        await fit.getByRole('heading', { name: 'High slots' }).waitFor()
        assert.ok(await fit.getByRole('button', { name: 'Copy fit' }).isVisible())
        await page.goBack()
        await fit.waitFor({ state: 'hidden' })
        assert.equal(page.url(), doctrine_url)
    }, SDE)
}

// The logo row of Our corporations (#3760): it jumps between the slides, and on
// a corporation's page it links to the others. MegaCorp (23456) and the
// associates are always in the seeded data.

import { assert, test } from '../harness.mjs'

const LIST = '/alliance/corporations/'
const PAGE = '/alliance/corporations/megacorp/'

const row = (page) => page.getByRole('navigation', { name: 'Jump to a corporation' })
const heading = (page, name) => page.locator('.swiper-slide-active[data-hash]').getByRole('heading', { name })

async function no_sideways_scroll(page) {
    const { scroll, client } = await page.evaluate(() => ({
        scroll: document.documentElement.scrollWidth,
        client: document.documentElement.clientWidth,
    }))
    assert.ok(scroll <= client, `the page scrolls sideways: ${scroll} > ${client}`)
}

for (const width of ['desktop', 'phone'])
    test(`a logo jumps to its slide (${width})`, async ({ visit }) => {
        const { page } = await visit('member', LIST, { width, expect_status: 200 })
        await page.locator('.swiper-slide-active[data-hash]').waitFor()

        const associates = row(page).getByRole('button', { name: 'Associates' })
        await associates.click()
        await heading(page, 'Minmatar Fleet Associates').waitFor()
        await page.waitForURL(/#Minmatar_Fleet_Associates$/)
        assert.equal(await associates.getAttribute('aria-pressed'), 'true')

        const megacorp = row(page).getByRole('button', { name: 'MegaCorp' })
        await megacorp.click()
        await heading(page, 'MegaCorp').waitFor()
        assert.equal(await megacorp.getAttribute('aria-pressed'), 'true')
        assert.equal(await associates.getAttribute('aria-pressed'), 'false')
        await no_sideways_scroll(page)

        // On phones Learn more is under the row and follows the slide.
        await page.getByRole('link', { name: 'Learn more' }).filter({ visible: true }).click()
        await page.waitForURL(`**${PAGE}`)
    })

test('the arrows wrap around, and a shared link opens its slide', async ({ visit }) => {
    const { page } = await visit('anonymous', `${LIST}#Minmatar_Fleet_Associates`, { expect_status: 200 })
    await heading(page, 'Minmatar Fleet Associates').waitFor()
    await page.getByRole('button', { name: 'Next slide' }).click()
    assert.equal(await row(page).locator('[aria-pressed]').first().getAttribute('aria-pressed'), 'true')
    await page.getByRole('button', { name: 'Previous slide' }).click()
    await heading(page, 'Minmatar Fleet Associates').waitFor()
})

for (const width of ['desktop', 'phone'])
    test(`a corporation's page has the row, with itself marked (${width})`, async ({ visit }) => {
        const { page } = await visit('member', PAGE, { width, expect_status: 200 })
        const current = row(page).locator('[aria-current="page"]')
        assert.equal(await current.count(), 1)
        assert.match(await current.getAttribute('href'), /megacorp/)
        assert.ok(await current.isVisible())
        await no_sideways_scroll(page)
    })

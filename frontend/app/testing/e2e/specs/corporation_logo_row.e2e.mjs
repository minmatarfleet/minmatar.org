// The logo row of Our corporations (#3760): it jumps between the slides, and in
// the bottom bar of a corporation's page it links to the others, for a pilot
// who came from Our corporations. MegaCorp (23456) and the
// associates are always in the seeded data.

import { assert, test } from '../harness.mjs'

const LIST = '/alliance/corporations/'
const PAGE = '/alliance/corporations/megacorp/'

const row = (page) => page.getByRole('navigation', { name: 'Jump to a corporation' })
const switcher = (page) => page.locator('#page-bar').getByRole('navigation', { name: 'Jump to a corporation' })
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
        await page.waitForURL(`**${PAGE}?browse=corporations`)
        await switcher(page).waitFor()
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
    test(`the switcher is in the bottom bar and stays while browsing (${width})`, async ({ visit }) => {
        const { page } = await visit('member', `${PAGE}?browse=corporations`, { width, expect_status: 200 })
        const current = switcher(page).locator('[aria-current="page"]')
        assert.match(await current.getAttribute('href'), /megacorp/)
        assert.ok(await current.isVisible())
        assert.equal(await row(page).count(), 1)
        await no_sideways_scroll(page)

        // Down the page it is still there, on the screen's edge with nothing between.
        await page.evaluate(() => window.scrollTo(0, document.body.scrollHeight))
        const gap = await page.locator('#page-bar').evaluate((bar) => window.innerHeight - bar.getBoundingClientRect().bottom)
        assert.equal(Math.round(gap), 0)
        assert.ok(await current.isVisible())

        await switcher(page).getByRole('link', { name: 'Cinder Vanguard', exact: true }).click()
        await page.waitForURL('**/cinder-vanguard/?browse=corporations')
        assert.match(await switcher(page).locator('[aria-current="page"]').getAttribute('href'), /cinder-vanguard/)
    })

test('My corporation and a plain link have no switcher', async ({ visit }) => {
    const { page } = await visit('admin', `${PAGE}?browse=corporations`, { expect_status: 200 })
    await switcher(page).waitFor()
    await page.locator(`a[href="${PAGE}"]`).filter({ visible: true }).first().click()
    await page.waitForURL(`**${PAGE}`)
    await page.getByRole('heading', { level: 1, name: 'MegaCorp' }).waitFor()
    assert.equal(await row(page).count(), 0)
})

test('sharing the page while browsing leaves the switcher out of the link', async ({ visit }) => {
    const { page } = await visit('member', `${PAGE}?browse=corporations`, { expect_status: 200 })
    await page.evaluate(() => {
        navigator.clipboard.writeText = async (text) => { window.copied = text }
    })
    await page.getByRole('button', { name: 'Share this page' }).click()
    await page.waitForFunction(() => window.copied)
    assert.doesNotMatch(await page.evaluate(() => window.copied), /browse/)
})

// What a shared link shows, the corporations at the foot of the home page and
// the pages Google is told about (#4025, docs/link-previews.md).

import { assert, test } from '../harness.mjs'

const tag = (page, name) => page.locator(`meta[property="${name}"], meta[name="${name}"]`).getAttribute('content')

const logos = (page) => page.getByRole('navigation', { name: 'Our corporations', exact: true })

for (const width of ['desktop', 'phone'])
    test(`the home page ends with a link to each corporation (${width})`, async ({ visit }) => {
        const { page } = await visit('anonymous', '/', { width, expect_status: 200 })
        const megacorp = logos(page).getByRole('link', { name: 'MegaCorp' })
        await megacorp.scrollIntoViewIfNeeded()
        const { scroll, client } = await page.evaluate(() => ({
            scroll: document.documentElement.scrollWidth,
            client: document.documentElement.clientWidth,
        }))
        assert.ok(scroll <= client, `the page scrolls sideways: ${scroll} > ${client}`)
        if (process.env.E2E_SHOTS) {
            await page.waitForTimeout(600)
            await logos(page).locator('xpath=ancestor::section[1]').screenshot({ path: `${process.env.E2E_SHOTS}/${width}-home-corporations.png` })
        }
        await megacorp.click()
        await page.waitForURL('**/alliance/corporations/megacorp/')
    })

test('a shared corporation has its own words and a picture that is there', async ({ visit }) => {
    const { page } = await visit('anonymous', '/alliance/corporations/megacorp/', { expect_status: 200 })
    assert.equal(await tag(page, 'og:title'), 'MegaCorp')
    assert.match(await tag(page, 'og:description'), /apply on the website\.$/)
    assert.equal(await page.title(), 'MegaCorp | EVE Online corporation | Minmatar Fleet')
    const picture = new URL(await tag(page, 'og:image')).pathname
    assert.equal(picture, '/images/link-previews/corporations.jpg')
    const response = await page.request.get(picture)
    assert.equal(response.status(), 200)
    assert.match(response.headers()['content-type'], /image\/jpeg/)
})

test('a link to a page behind the sign-in shows that page', async ({ visit }) => {
    const { page } = await visit('anonymous', '/market/freight/calculator/', { expect_status: 200 })
    assert.equal(await tag(page, 'og:title'), 'Freight calculator')
    assert.match(await tag(page, 'og:image'), /\/images\/link-previews\/freight\.jpg$/)
})

test('Google is told about the corporations and the open campaigns', async ({ visit }) => {
    const { page } = await visit('anonymous', '/', { expect_status: 200 })
    const xml = await (await page.request.get('/sitemap-pages.xml')).text()
    for (const path of ['/alliance/corporations/megacorp/', '/campaigns/e2e-push/', '/learning/mentors/'])
        assert.ok(xml.includes(`${path}</loc>`), path)
})

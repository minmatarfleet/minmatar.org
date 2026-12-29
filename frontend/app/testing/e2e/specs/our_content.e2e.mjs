import { assert, test } from '../harness.mjs'

// Our content (#4019, docs/design/our-content/): the newest work first, and a
// tab for each kind. The posts are in backend _site_posts.py.

const PAGE = '/alliance/content/'
const viewer = (page) => page.locator('dialog.content-viewer')
const viewer_title = (page) => viewer(page).locator('#content-viewer-title')
const posts = (page) => page.locator('[data-viewer-list] a.content-viewer-link:visible')
const no_sideways_scroll = async (page) =>
    assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth), 'the page scrolls sideways')

for (const width of ['desktop', 'phone']) {
    test(`Latest leads with the newest video, then the newest write-ups, posters and reports @${width}`, async ({ visit }) => {
        const { page } = await visit('anonymous', PAGE, { width, expect_status: 200 })
        await posts(page).first().waitFor()
        assert.match(await posts(page).first().innerText(), /e2e retreats/i)
        await page.getByRole('heading', { name: '200B down in Dal' }).waitFor()
        await page.getByRole('link', { name: /Frontline report/i }).waitFor()
        await page.getByRole('link', { name: 'Guides', exact: true }).last().waitFor()
        await no_sideways_scroll(page)
    })

    test(`every tab opens at its own address without scrolling sideways @${width}`, async ({ visit }) => {
        for (const [tab, seen] of [
            ['videos', 'E2e battlefield'],
            ['posters', 'YC127'],
            ['dispatches', '200B down in Dal'],
            ['reports', 'Every month'],
            ['newspapers', 'YC128'],
            ['comics', '1. E2e invasion'],
        ]) {
            const { page } = await visit('anonymous', `${PAGE}${tab}/`, { width, expect_status: 200 })
            await page.getByText(seen, { exact: true }).first().waitFor()
            await no_sideways_scroll(page)
        }
    })
}

test('Newspapers narrow to one paper by its logo', async ({ visit }) => {
    const { page } = await visit('anonymous', `${PAGE}newspapers/`, { expect_status: 200 })
    await posts(page).first().waitFor()
    assert.equal(await posts(page).count(), 2)
    await page.getByRole('link', { name: 'Frontlines', exact: true }).click()
    await page.waitForURL(/series=frontlines/)
    await posts(page).first().waitFor()
    assert.equal(await posts(page).count(), 1)
})

test('old addresses lead to the tab that has the posts now', async ({ visit, allow }) => {
    // A # address moves in the browser, so two pages load.
    allow('2 times')
    for (const [old, now] of [
        [`${PAGE}Frontlines/`, `${PAGE}newspapers/?series=frontlines`],
        [`${PAGE}Propaganda/`, `${PAGE}posters/`],
        [`${PAGE}#WarzoneReports`, `${PAGE}reports/`],
    ]) {
        const { page, response } = await visit('anonymous', old)
        await page.waitForURL((url) => `${url.pathname}${url.search}` === now)
        assert.ok(response.ok())
    }
    await visit('anonymous', `${PAGE}Nonsense/`, { expect_status: 404 })
})

test("the viewer's arrows go to the next post and back, and stop at the ends", async ({ visit }) => {
    const { page } = await visit('anonymous', `${PAGE}posters/`, { expect_status: 200 })
    await posts(page).first().click()
    const next = viewer(page).getByRole('button', { name: 'Next' })
    const previous = viewer(page).getByRole('button', { name: 'Previous' })
    await viewer(page).getByText('E2e newest poster').first().waitFor()
    assert.equal(await previous.isVisible(), false)

    await next.click()
    await viewer_title(page).getByText('E2e second poster').waitFor()
    await page.keyboard.press('ArrowRight')
    await viewer_title(page).getByText('E2e third poster').waitFor()
    await next.click()
    await viewer_title(page).getByText('E2e old poster').waitFor()
    assert.equal(await next.isVisible(), false)
    await previous.click()
    await viewer_title(page).getByText('E2e third poster').waitFor()

    // One history entry however many posts were seen.
    await page.goBack()
    await viewer(page).waitFor({ state: 'hidden' })
    assert.ok(page.url().includes('/posters/'))
})

test('on a phone the viewer is a drawer without arrows @phone', async ({ visit }) => {
    const { page } = await visit('anonymous', `${PAGE}posters/`, { width: 'phone', expect_status: 200 })
    await posts(page).first().click()
    await viewer(page).getByText('E2e newest poster').first().waitFor()
    assert.equal(await viewer(page).getByRole('button', { name: 'Next' }).isVisible(), false)
})

for (const width of ['desktop', 'phone']) {
    test(`a pilot who can post finds their posts, the trash and connected accounts under the page @${width}`, async ({ visit }) => {
        const { page } = await visit('admin', PAGE, { width, expect_status: 200 })
        await page.getByRole('link', { name: 'Create post' }).filter({ visible: true }).waitFor()
        await page.getByRole('link', { name: 'Your posts' }).waitFor()
        await page.getByRole('link', { name: 'Trash' }).waitFor()
        await page.getByRole('button', { name: 'Connected accounts' }).click()
        await page.getByRole('heading', { name: 'Connected accounts' }).filter({ visible: true }).first().waitFor()
        await no_sideways_scroll(page)
    })
}

test('a visitor sees no buttons for pilots who post', async ({ visit }) => {
    const { page } = await visit('anonymous', PAGE, { expect_status: 200 })
    await posts(page).first().waitFor()
    assert.equal(await page.getByRole('link', { name: 'Create post' }).count(), 0)
    assert.equal(await page.getByRole('button', { name: 'Connected accounts' }).count(), 0)
})

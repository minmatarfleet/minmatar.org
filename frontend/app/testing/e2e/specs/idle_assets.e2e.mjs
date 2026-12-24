import { assert, test } from '../harness.mjs'

// Seeded by backend/app/management/commands/_idle_assets.py.
const IDLE = '/assets/'
const EVERYTHING = '/assets/everything/'

/** For the pull request: `E2E_SHOTS=/tmp/shots`. */
const shot = async (page, name) => {
    if (process.env.E2E_SHOTS) {
        await page.waitForTimeout(600)
        await page.screenshot({ path: `${process.env.E2E_SHOTS}/assets-${name}.png`, animations: 'disabled', fullPage: true })
    }
}

const fits = async (page) => {
    const [content, screen] = await page.evaluate(() => [document.documentElement.scrollWidth, window.innerWidth])
    assert.ok(content <= screen, `the page is ${content}px wide on a ${screen}px screen`)
}

for (const width of ['desktop', 'phone']) {
    test(`Assets: what to bring, what we need and what is left (${width})`, async ({ visit }) => {
        const { page } = await visit('hoarder', IDLE, { width })
        const bring = page.getByRole('region', { name: 'Bring them to the fight' })
        assert.deepEqual(await bring.getByRole('heading', { level: 3 }).allTextContents(), ['Revelation', '2 Typhoons', '4 Rifters'])
        // On a phone the first card is open and the rest are closed.
        assert.equal(await bring.getByRole('link', { name: 'Plan the jump' }).isVisible(), true)
        assert.equal(await bring.getByRole('link', { name: 'Send by freight' }).first().isVisible(), width === 'desktop')
        await page.getByText('In asset safety').waitFor()
        assert.equal(await page.getByText('Aeon').count(), 0, 'supercarriers are only under Everything')
        await shot(page, `${width}-idle`)
        await fits(page)
        if (width === 'phone') {
            await bring.getByRole('button', { name: 'How to move 2 Typhoons' }).click()
            await bring.getByRole('link', { name: 'Send by freight' }).first().waitFor()
        }

        await page.getByRole('button', { name: /^Sell all for/ }).click()
        await page.getByRole('heading', { name: 'Contract it to Fleet Commander' }).waitFor()
        await shot(page, `${width}-contract`)
    })

    test(`Assets: every ship by place (${width})`, async ({ visit }) => {
        const { page } = await visit('hoarder', EVERYTHING, { width })
        const find = page.getByRole('searchbox', { name: 'Find a ship or a place' })
        await page.getByRole('button', { name: 'Hek', exact: true }).click()
        await page.locator('.assets-hangar__kinds').getByText('Stabber').first().waitFor()
        await shot(page, `${width}-everything`)
        await fits(page)
        await find.fill('aeon')
        await page.getByRole('button', { name: 'Hek', exact: true }).waitFor({ state: 'hidden' })
        assert.equal(await page.getByRole('button', { name: 'A structure we can’t read' }).isVisible(), true)
    })
}

test('Assets: keep mine to myself is saved', async ({ visit }) => {
    const { page } = await visit('hoarder', IDLE, { width: 'desktop' })
    await page.getByRole('button', { name: 'Who sees my assets?' }).click()
    const box = page.getByRole('checkbox', { name: /Keep mine to myself/ })
    await box.waitFor({ state: 'attached' })
    await shot(page, 'who')
    const saved = page.waitForResponse(/assets_privacy_component/)
    await page.getByText('Keep mine to myself').click()
    assert.equal((await saved).status(), 200)

    const { page: again } = await visit('hoarder', IDLE, { width: 'desktop' })
    await again.getByRole('button', { name: 'Who sees my assets?' }).click()
    assert.equal(await again.getByRole('checkbox', { name: /Keep mine to myself/ }).isChecked(), true)
})

test('Assets: nobody else gets in, by the page or by the partial', async ({ visit }) => {
    const { page } = await visit('member', '/')
    for (const path of [IDLE, EVERYTHING]) assert.equal((await page.request.get(path)).status(), 403)
    const body = await (await page.request.get('/partials/assets_component/?tab=everything')).text()
    assert.doesNotMatch(body, /id="assets" class/)
    assert.equal(await page.locator('a[href*="/assets/"]').count(), 0, 'nothing links to a hidden page')
})

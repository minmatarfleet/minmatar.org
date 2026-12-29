// The account page's Settings tab: one section at a time, and the links to the
// tabs the sections used to be (/account/#notifications goes out in Discord DMs).

import { assert, test } from '../harness.mjs'

const content = (page) => page.locator('#account-settings-content')

for (const width of ['desktop', 'phone']) {
    test(`settings sections open one at a time @${width}`, async ({ visit }) => {
        const { page } = await visit('member', '/account/', { width, expect_status: 200 })
        const tab = page.locator('#account-tab-settings')
        if (await tab.isVisible()) await tab.click()
        else {
            await page.getByRole('button', { name: /more/i }).filter({ visible: true }).first().click()
            await page.locator('[data-tab="settings"]').filter({ visible: true }).click()
        }

        for (const [link, heading] of [
            [null, 'Notifications'],
            ['Display', 'Display'],
            ['Discord', 'Discord'],
            ['AI assistants', 'AI assistants'],
            ['Sign-in and access', 'Sign-in and access'],
            ['Notifications', 'Notifications'],
        ]) {
            if (link) await page.getByRole('navigation', { name: 'Account settings' }).getByRole('link', { name: link, exact: true }).click()
            await content(page).getByRole('heading', { level: 2, name: heading, exact: true }).waitFor()
            assert.equal(await content(page).getByRole('heading', { level: 2 }).count(), 1)
            await page.waitForTimeout(500)
            if (process.env.E2E_SHOTS) await page.screenshot({ path: `${process.env.E2E_SHOTS}/account-${heading.replaceAll(' ', '-')}-${width}.png`, fullPage: true })
        }
        assert.match(page.url(), /\?section=notifications#settings$/)
        const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)
        assert.ok(overflow <= 0, `the page scrolls sideways by ${overflow}px`)
    })
}

for (const [hash, heading] of [['notifications', 'Notifications'], ['display', 'Display'], ['account', 'Sign-in and access']]) {
    test(`an old /account/#${hash} link opens its settings section`, async ({ visit }) => {
        const { page } = await visit('member', `/account/#${hash}`)
        await content(page).getByRole('heading', { level: 2, name: heading, exact: true }).waitFor()
        assert.match(page.url(), /\/account\/\?section=[a-z]+#settings$/)
    })
}

test('the danger zone stays locked until it is unlocked', async ({ visit }) => {
    const { page } = await visit('member', '/account/?section=access#settings')
    const locked = content(page).locator('.disable-block')
    await locked.waitFor()
    assert.equal(await locked.evaluate((el) => el.inert), true)
    await content(page).getByText('Unlock Doomsday').click()
    assert.equal(await locked.evaluate((el) => el.inert), false)
})

test('clearing the cache reloads the same section', async ({ visit }) => {
    const { page } = await visit('member', '/account/?section=access#settings')
    const button = content(page).getByRole('button', { name: 'Clear cache' })
    await button.waitFor()
    await Promise.all([page.waitForEvent('load'), button.click()])
    await content(page).getByRole('heading', { level: 2, name: 'Sign-in and access' }).waitFor()
})

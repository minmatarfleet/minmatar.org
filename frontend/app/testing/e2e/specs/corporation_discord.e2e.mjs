// A corporation's Discord is the logo after share on its title, and nowhere
// else. In the seeded data only MegaCorp has one.

import { assert, test } from '../harness.mjs'

const title_marks = (page) => page.locator('.page-title__marks')

for (const width of ['desktop', 'phone'])
    test(`the Discord logo follows share on the title (${width})`, async ({ visit }) => {
        const { page } = await visit('anonymous', '/alliance/corporations/megacorp/', { width, expect_status: 200 })
        const discord = page.getByRole('link', { name: 'Discord', exact: true }).filter({ visible: true })
        await discord.waitFor()
        assert.equal(await discord.count(), 1)
        assert.equal(await discord.getAttribute('href'), 'https://discord.gg/megacorp')

        const share = await title_marks(page).getByRole('button', { name: 'Share this page' }).boundingBox()
        const logo = await title_marks(page).getByRole('link', { name: 'Discord' }).boundingBox()
        assert.ok(logo.x >= share.x + share.width, 'the logo comes after share')
        assert.equal(Math.round(logo.y), Math.round(share.y))
        assert.equal(Math.round(logo.width), Math.round(share.width))
        const color = (locator) => locator.evaluate((element) => getComputedStyle(element).color)
        assert.equal(await color(discord), await color(title_marks(page).getByRole('button', { name: 'Share this page' })))

        // Apply keeps the bottom bar on phones; Discord isn't in it.
        assert.equal(await page.locator('#page-bar').getByText('Discord').count(), 0)
    })

test('the Discord logo opens the invite, after the leaving notice', async ({ visit }) => {
    const { page } = await visit('anonymous', '/alliance/corporations/megacorp/', { expect_status: 200 })
    await title_marks(page).getByRole('link', { name: 'Discord' }).click()
    await page.locator('a[href="https://discord.gg/megacorp"]').nth(1).waitFor()
})

test('a long name that wraps keeps the logo with its last word on a phone', async ({ visit }) => {
    const { page } = await visit('anonymous', '/alliance/corporations/megacorp/', { width: 'phone', expect_status: 200 })
    for (const name of ['Black Rebel Rifter Club', 'Tactical Dreadnought Inc', 'Black Rebel Rifter Club International']) {
        await page.locator('.page-title h1 a').evaluate((link, text) => { link.textContent = text }, name)
        const { word, logo, scroll, client } = await page.evaluate(() => {
            const text = document.querySelector('.page-title h1 a').firstChild
            const range = document.createRange()
            range.setStart(text, text.length - 1)
            range.setEnd(text, text.length)
            return {
                word: range.getBoundingClientRect().toJSON(),
                logo: document.querySelector('.corporation-discord').getBoundingClientRect().toJSON(),
                scroll: document.documentElement.scrollWidth,
                client: document.documentElement.clientWidth,
            }
        })
        assert.ok(logo.left > word.right && logo.top < word.bottom && logo.bottom > word.top, `${name}: the logo left its last word`)
        assert.ok(scroll <= client, `${name}: the page scrolls sideways: ${scroll} > ${client}`)
    }
})

test('a corporation without a Discord has no logo', async ({ visit }) => {
    const { page } = await visit('anonymous', '/alliance/corporations/cinder-vanguard/', { expect_status: 200 })
    await title_marks(page).getByRole('button', { name: 'Share this page' }).waitFor()
    assert.equal(await title_marks(page).getByRole('link', { name: 'Discord' }).count(), 0)
})

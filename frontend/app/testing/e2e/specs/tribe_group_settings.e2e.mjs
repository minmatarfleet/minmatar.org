// The tribe group Settings tab on the settings standard (#3701): one section
// at a time from a grouped list, on the seeded Capitals / Dreadnoughts group.
// The admin is a superuser, so it also sees the Superuser sections.

import { assert, test } from '../harness.mjs'

const GROUP = '/alliance/tribes/901/902'

for (const width of ['desktop', 'phone']) {
    test(`an old #chiefs link opens the section list, grouped, superuser sections last @${width}`, async ({ visit }) => {
        const { page } = await visit('admin', `${GROUP}#chiefs`, { width, expect_status: 200 })
        const nav = page.getByRole('navigation', { name: 'Group settings' })
        await nav.waitFor()
        const text = await nav.innerText()
        for (const label of ['Profile', 'About page', 'Chiefs', 'Requirements', 'Ranks', 'Discord', 'Second server', 'Members', 'Superuser', 'Join rules', 'Change log'])
            assert.match(text, new RegExp(label, 'i'), `the list has ${label}`)
        assert.ok(text.toLowerCase().lastIndexOf('superuser') > text.toLowerCase().lastIndexOf('publishing'), 'Superuser comes last')
        // The first section loads when it comes into view (below the list on a phone).
        await page.locator('#tribe-group-settings-content').scrollIntoViewIfNeeded()
        await page.locator('#tribe-group-settings-content h2').first().waitFor()
        const box = await page.locator('#tribe-group-settings').boundingBox()
        assert.ok(box && box.x + box.width <= page.viewportSize().width + 1, 'the Settings tab overflows the page')
        await page.screenshot({ path: `${process.env.E2E_SHOTS ?? '/tmp'}/tribe-settings-${width}.png`, fullPage: true })
    })
}

test('picking a section loads it in place and puts it in the address bar', async ({ visit }) => {
    const { page } = await visit('admin', `${GROUP}#chiefs`, { expect_status: 200 })
    const nav = page.getByRole('navigation', { name: 'Group settings' })
    await nav.getByRole('link', { name: 'Join rules' }).click()
    await page.locator('#tribe-group-rules').waitFor()
    assert.match(page.url(), /section=rules/)
    assert.equal(await nav.getByRole('link', { name: 'Join rules' }).getAttribute('aria-current'), 'page')
})

test('?section= opens that section, with a save bar instead of a Save button', async ({ visit }) => {
    const { page } = await visit('admin', `${GROUP}?section=about#chiefs`, { expect_status: 200 })
    const form = page.locator('#tribe-group-about-settings')
    await form.waitFor()
    assert.equal(await form.locator('.setting-row').count(), 2)
    await form.locator('#tribe-about-description').fill('Dreads, on time.')
    await form.getByRole('button', { name: 'Save' }).first().waitFor()
})

test('a member who leads nothing gets no Settings tab', async ({ visit }) => {
    const { page } = await visit('member', `${GROUP}#chiefs`, { expect_status: 200 })
    assert.equal(await page.getByRole('navigation', { name: 'Group settings' }).count(), 0)
})

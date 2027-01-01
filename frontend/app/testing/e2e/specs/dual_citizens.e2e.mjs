// The account page asks a dual citizen for the character they fly in another
// group (#4232, docs/dual-citizens.md). Seeded by _dual_citizens.py. The tests
// follow each other: the answer first, then the link, which ends the ask.

import { assert, test } from '../harness.mjs'

const ACCOUNT = '/account/'
const box = (page) => page.locator('#dual-citizen')
const button = (page, name) => page.getByRole('button', { name, exact: true }).filter({ visible: true })

async function no_sideways_scroll(page) {
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)
    assert.ok(overflow <= 0, `the page scrolls sideways by ${overflow}px`)
}

async function shot(page, name) {
    if (process.env.E2E_SHOTS) await page.screenshot({ path: `${process.env.E2E_SHOTS}/dual-citizens-${name}.png` })
}

test('a refused login says which character is ours, and the ask stays (phone)', async ({ visit }) => {
    const { page } = await visit('dual_citizen', `${ACCOUNT}?error=dual_citizen_ours&character=Rhea%20Solvan`, { width: 'phone', expect_status: 200 })
    await box(page).getByRole('alert').filter({ hasText: 'Rhea Solvan is in Minmatar Fleet' }).waitFor()
    const login = new URL(await box(page).getByRole('link', { name: 'Log in with another character' }).getAttribute('href'))
    assert.equal(login.searchParams.get('dual_citizen'), 'true')
    await no_sideways_scroll(page)
    await shot(page, 'refused-phone')
})

test("a pilot who isn't a dual citizen tells their CEO once", async ({ visit }) => {
    const { page } = await visit('dual_citizen', ACCOUNT, { expect_status: 200 })
    await box(page).getByRole('heading', { name: 'Is Ivo Marr your dual citizen character?' }).waitFor()
    await shot(page, 'asks-desktop')
    await button(page, "I'm not a dual citizen").click()
    await page.getByLabel('What did we get wrong?').fill('I sold that character.')
    await shot(page, 'dialog-desktop')
    await button(page, 'Send to my CEO').click()
    await box(page).getByText('Your CEO will check.').waitFor()
    assert.equal(await button(page, "I'm not a dual citizen").count(), 0)
    await page.reload()
    await box(page).getByText('Your CEO will check.').waitFor()
})

test('linking the character ends the ask and keeps the main (phone)', async ({ visit }) => {
    const { page } = await visit('dual_citizen', ACCOUNT, { width: 'phone', expect_status: 200 })
    await shot(page, 'asks-phone')
    await button(page, 'Yes, link it').click()
    await page.getByText('Ivo Marr linked').filter({ visible: true }).waitFor()
    assert.equal(await box(page).count(), 0)
    const row = page.locator('#pilots-list')
    await row.getByText('Dual citizen', { exact: true }).filter({ visible: true }).first().waitFor()
    await row.getByRole('link', { name: 'Change your dual citizen character' }).filter({ visible: true }).waitFor()
    await no_sideways_scroll(page)
    await page.waitForTimeout(500)
    await shot(page, 'linked-phone')
})

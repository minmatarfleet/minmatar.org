// Freight discount codes end to end: a manager makes a code in Freight
// settings, a pilot uses it in the calculator and opens the contract
// instructions, and the manager sees that quote counted.

import { assert, test } from '../harness.mjs'

const next_month = () => new Date(Date.now() + 30 * 86_400_000).toISOString().slice(0, 10)

test('a manager makes a discount code and a pilot uses it', async ({ visit, allow }) => {
    // The calculator replaces a quote still in flight when a field changes
    // (`hx-sync="this:replace"`), and htmx logs the aborted one.
    allow(/htmx:(sendAbort|afterRequest)/)
    const settings = await visit('admin', '/market/freight/routes/?section=discounts', { expect_status: 200 })
    await settings.page.locator('#freight-new-code').fill('e2eten')
    await settings.page.locator('#freight-new-percent').fill('10')
    await settings.page.locator('#freight-new-last-day').fill(next_month())
    await settings.page.getByRole('button', { name: 'Create code' }).click()
    await settings.page.getByRole('button', { name: 'E2ETEN', exact: true }).waitFor()
    await settings.page.getByRole('status').getByText('E2ETEN created').waitFor()

    const { page } = await visit('member', '/market/freight/calculator/', { expect_status: 200 })
    assert.match(await page.locator('main').innerText(), /4\s*Discount code/i)
    await page.locator('#freight-popular-routes').getByRole('button', { name: 'Jita → Amamake' }).click()
    await page.locator('#freight-popular-routes [aria-pressed="true"]').waitFor()
    await page.locator('#freight-m3').fill('100000')
    await page.locator('#freight-collateral').fill('1b')
    await page.locator('#freight-discount-code').fill('e2eten')
    await page.getByRole('button', { name: 'Apply' }).click()
    await page.locator('#freight-discount-status').getByText('10% off the total.').waitFor()
    await page.locator('#freight-quote').getByText('E2ETEN (10% off)', { exact: true }).first().waitFor()

    const logged = page.waitForResponse((response) => response.url().includes('freight_discount_use_component'))
    await page.getByRole('button', { name: 'Get contract instructions' }).click()
    assert.equal((await logged).status(), 204)

    await settings.page.reload()
    await settings.page.getByRole('button', { name: 'E2ETEN', exact: true }).click()
    await settings.page.getByRole('heading', { name: 'E2ETEN' }).waitFor()
    assert.match(await settings.page.locator('#freight-discounts').innerText(), /Quotes\s*1\b/i)

    // Switched off, the calculator refuses it and goes back to full price.
    await settings.page.getByRole('button', { name: 'Switch off' }).click()
    await settings.page.getByRole('button', { name: 'Switch on' }).waitFor()
    await page.reload()
    await page.locator('#freight-popular-routes').getByRole('button', { name: 'Jita → Amamake' }).click()
    await page.locator('#freight-popular-routes [aria-pressed="true"]').waitFor()
    await page.locator('#freight-discount-code').fill('e2eten')
    await page.getByRole('button', { name: 'Apply' }).click()
    await page.locator('#freight-discount-status').getByText('E2ETEN is switched off.').waitFor()
})

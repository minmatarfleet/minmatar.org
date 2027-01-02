// One industry order (#3817): Items, Coordinators and Loyalty Points tabs, and
// the settings gear for managers.
// Data: `seed_order_with_navy_ship` in backend/app/management/commands/_industry_order.py.

import { assert, test } from '../harness.mjs'

const ITEMS = '/industry/orders/3817/'
const COORDINATORS = `${ITEMS}coordinators/`
const LOYALTY = `${ITEMS}loyalty-points/`
const SETTINGS = `${ITEMS}settings/`

const tab_labels = async (page) =>
    (await page.locator('.page-heading .section-tab').allInnerTexts()).map((label) => label.trim().toLowerCase())
const no_sideways_scroll = async (page) =>
    assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth), 'the page scrolls sideways')
const card = (page, name) => page.getByRole('region', { name, exact: true })

test('an order has three tabs, and its managers the settings gear', async ({ visit }) => {
    for (const width of ['desktop', 'phone']) {
        for (const path of [ITEMS, COORDINATORS, LOYALTY]) {
            const { page } = await visit('member', path, { width, expect_status: 200 })
            await page.getByRole('heading', { name: 'Order #3817', level: 1 }).waitFor()
            assert.deepEqual(await tab_labels(page), ['items', 'coordinators', 'loyalty points'])
            await page.waitForLoadState('networkidle')
            await no_sideways_scroll(page)
        }
    }
    const { page } = await visit('admin', ITEMS, { expect_status: 200 })
    // The admin is this order's contractor, so they also get Fittings (#3891).
    assert.deepEqual((await tab_labels(page)).slice(0, 4), ['items', 'fittings', 'coordinators', 'loyalty points'])
})

test('Items: a menu per ship on desktop, and a tap opens the same actions on a phone', async ({ visit }) => {
    const desktop = (await visit('member', ITEMS, { expect_status: 200 })).page
    await desktop.getByRole('button', { name: 'Actions' }).nth(1).click()
    await desktop.getByRole('link', { name: 'Open planner' }).filter({ visible: true }).waitFor()

    const { page } = await visit('member', ITEMS, { width: 'phone', expect_status: 200 })
    const row = page.getByRole('button', { name: 'Typhoon, claimed 30 of 80' })
    await row.waitFor()
    assert.equal(await page.getByRole('link', { name: 'Open planner' }).filter({ visible: true }).count(), 0)
    await row.click()
    await page.getByRole('link', { name: 'Open planner' }).filter({ visible: true }).waitFor()
    await page.getByRole('button', { name: 'Find blueprints' }).filter({ visible: true }).waitFor()
    await page.getByText('No producers').filter({ visible: true }).waitFor()
    await page.getByRole('button', { name: 'Claim', exact: true }).filter({ visible: true }).click()
    await page.getByRole('heading', { name: 'Claim order' }).waitFor()
})

test('Coordinators: who has each blueprint, and what buyback has of the materials', async ({ visit }) => {
    const { page } = await visit('member', COORDINATORS, { expect_status: 200 })
    const blueprints = card(page, 'Blueprints')
    await blueprints.getByRole('listitem').filter({ hasText: 'Typhoon' }).getByText('Vessa Korder').waitFor()
    await blueprints.getByRole('listitem').filter({ hasText: 'Apocalypse Navy Issue' }).getByText('Nobody yet').waitFor()
    await card(page, 'Minerals').getByRole('progressbar', { name: 'Tritanium' }).waitFor()
    await card(page, 'Minerals').getByText('Rurik Valtane').waitFor()
    // 120K Nanites in buyback, 3,000 a ship for 40 ships.
    await card(page, 'PI').getByRole('listitem').filter({ hasText: 'Nanites' }).getByText(/of 1\d\dK$/).waitFor()
})

test('Coordinators: a pilot offers PI, then takes it back', async ({ visit }) => {
    const { page } = await visit('member', COORDINATORS, { expect_status: 200 })
    await card(page, 'PI').getByRole('button', { name: 'Offer PI' }).click()
    await page.locator('label').filter({ hasText: 'Nanites' }).filter({ visible: true }).click()
    // The button in the pop-up repeats the one that opened it (#4129).
    const pop_up = page.getByRole('dialog').filter({ visible: true })
    await pop_up.getByRole('button', { name: 'Offer PI', exact: true }).click()
    await card(page, 'PI').getByText('Member Pilot').waitFor()
    await card(page, 'PI').getByRole('button', { name: 'Change your offer' }).click()
    await pop_up.getByRole('button', { name: 'Change your offer', exact: true }).waitFor()
    await page.getByRole('button', { name: 'Take back your offer' }).filter({ visible: true }).click()
    await card(page, 'PI').getByRole('button', { name: 'Offer PI' }).waitFor()
    assert.equal(await card(page, 'PI').getByText('Member Pilot').count(), 0)
})

test('Loyalty Points: a pilot offers LP, changes it and takes it back', async ({ visit }) => {
    const { page } = await visit('member', LOYALTY, { width: 'phone', expect_status: 200 })
    await page.getByRole('heading', { name: '1.5M of 4M LP' }).waitFor()
    await page.getByText('for 40 Apocalypse Navy Issue').waitFor()
    await page.getByText(/^Agree the price and how to hand it over with /).waitFor()

    const lp = page.getByLabel('Your LP')
    await lp.fill('1200000')
    assert.equal(await lp.inputValue(), '1,200,000')
    await page.getByRole('button', { name: 'Offer 1,200,000 LP' }).click()
    await page.getByRole('heading', { name: '2.7M of 4M LP' }).waitFor()
    await page.getByRole('listitem').filter({ hasText: 'Member Pilot' }).getByText('1,200,000 LP').waitFor()

    await lp.fill('600000')
    await page.getByRole('button', { name: 'Change to 600,000 LP' }).click()
    await page.getByRole('heading', { name: '2.1M of 4M LP' }).waitFor()
    await page.getByRole('button', { name: 'Take back your offer' }).click()
    await page.getByRole('heading', { name: '1.5M of 4M LP' }).waitFor()
})

test('signed out, the tabs say to log in instead of offering', async ({ visit }) => {
    const coordinators = (await visit('anonymous', COORDINATORS, { expect_status: 200 })).page
    await coordinators.getByText('Sign in to volunteer as a coordinator.').waitFor()
    assert.equal(await coordinators.getByRole('button', { name: 'Offer minerals' }).count(), 0)
    const { page } = await visit('anonymous', LOYALTY, { expect_status: 200 })
    await page.getByText('Sign in to offer LP.').waitFor()
})

test('Order settings: managers save the order, pilots go back to Items', async ({ visit }) => {
    const member = (await visit('member', SETTINGS)).page
    assert.equal(new URL(member.url()).pathname, ITEMS)

    const { page } = await visit('admin', SETTINGS, { expect_status: 200 })
    const contract_to = page.getByLabel('Contract to')
    await contract_to.fill('Someone new')
    // Saving refreshes the page, which then shows what the server kept.
    await Promise.all([page.waitForEvent('load'), page.getByRole('button', { name: 'Save', exact: true }).click()])
    await page.getByRole('status').getByText('Order updated').waitFor()
    assert.equal(await contract_to.inputValue(), 'Someone new')
    await page.getByRole('button', { name: 'Cancel order' }).click()
    await page.getByRole('heading', { name: 'Cancel order #3817?' }).waitFor()
})

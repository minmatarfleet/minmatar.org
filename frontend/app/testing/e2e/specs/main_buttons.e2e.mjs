import { assert, test } from '../harness.mjs'

// Main buttons (#4128, docs/design/page-layouts/): one red one a page, 48px high, in the shared bottom bar on phones.

const bar = (page) => page.getByRole('region', { name: 'Page actions' })
const shot = async (page, name) => {
    if (process.env.E2E_SHOTS) await page.screenshot({ path: `${process.env.E2E_SHOTS}/main-${name}.png` })
}

/** The words and height of every red, green or otherwise solid button on the screen or further down the page. */
const solid_buttons = (page) => page.evaluate(() => {
    const probe = document.body.appendChild(document.createElement('i'))
    probe.style.color = 'var(--fleet-red)'
    const red = getComputedStyle(probe).color
    probe.style.color = 'var(--green)'
    const green = getComputedStyle(probe).color
    probe.remove()
    // Closed dialogs are laid out outside <main>.
    return [...document.querySelectorAll('main .button, #page-bar .button')]
        .filter((button) => button.checkVisibility({ visibilityProperty: true }))
        .map((button) => ({
            words: button.textContent.trim().replace(/\s+/g, ' '),
            height: Math.round(button.offsetHeight),
            color: { [red]: 'red', [green]: 'green' }[getComputedStyle(button).backgroundColor],
        }))
        .filter(({ color }) => color)
})

const PAGES = [
    { name: 'timers in Admin', who: 'admin', path: '/universe/timers/manage/', words: 'Add timer' },
    { name: 'tribes in Admin', who: 'admin', path: '/tasks/settings/tribes/', words: 'Create tribe' },
    { name: 'buying from the buyback', who: 'member', path: '/market/buyback/buy/' },
    { name: 'a corporation', who: 'anonymous', path: '/alliance/corporations/cinder-vanguard/', words: 'Apply' },
    { name: 'a campaign, Fleets', who: 'member', path: '/campaigns/e2e-push/#fleets', words: 'Add fleet' },
    { name: 'a campaign, Timers', who: 'admin', path: '/campaigns/e2e-push/#timers', words: 'Add timer' },
]

for (const width of ['desktop', 'phone'])
    for (const { name, who, path, words } of PAGES)
        test(`one red main button, 48px high: ${name} @${width}`, async ({ visit }) => {
            const { page } = await visit(who, path, { width, expect_status: 200 })
            await page.waitForTimeout(600)
            await shot(page, `${name.replaceAll(/\W+/g, '-')}-${width}`)
            const buttons = await solid_buttons(page)
            assert.equal(buttons.length, 1, JSON.stringify(buttons))
            assert.equal(buttons[0].color, 'red')
            assert.ok(Math.abs(buttons[0].height - 48) <= 1, JSON.stringify(buttons))
            if (words) assert.equal(buttons[0].words, words)
            // The other tabs' buttons take none of the phone's bar.
            if (width === 'phone' && path.startsWith('/campaigns/')) {
                const { width: wide } = await bar(page).getByText(words, { exact: true }).locator('xpath=ancestor-or-self::*[contains(@class, "button")][1]').boundingBox()
                assert.ok(wide > 300, `${words} is ${wide}px wide`)
            }
        })

test('a mentor card has no red button of its own', async ({ visit }) => {
    const { page } = await visit('member', '/learning/mentors/', { expect_status: 200 })
    await page.getByRole('button', { name: 'Request', exact: false }).first().waitFor()
    await shot(page, 'mentors')
    assert.ok((await solid_buttons(page)).length <= 1)
})

test('selling LP uses the shared bar, which says what the button says @phone', async ({ visit }) => {
    const { page } = await visit('member', '/industry/loyalty/', { width: 'phone', expect_status: 200 })
    const own = page.locator('.trade-panel__action').getByRole('button')
    await own.waitFor()
    assert.equal(await own.evaluate((node) => getComputedStyle(node.parentElement).position), 'static')
    await page.getByRole('button', { name: '+500K' }).click()
    // Off the screen, the bar has it.
    await page.setViewportSize({ width: 390, height: 420 })
    await page.evaluate(() => window.scrollTo(0, 0))
    const words = (await own.textContent()).trim()
    assert.match(words, /^Sell [\d,]+ LP$/)
    await bar(page).getByRole('button', { name: words, exact: true }).waitFor()
    await shot(page, 'sell-lp-phone')
    // In view, it is the only one.
    await own.scrollIntoViewIfNeeded()
    await own.evaluate((node) => node.scrollIntoView({ block: 'center' }))
    await bar(page).waitFor({ state: 'hidden' })
    await shot(page, 'sell-lp-phone-own')
})

test('ordering ships uses the shared bar, with what is still missing @phone', async ({ visit }) => {
    const { page } = await visit('member', '/market/ship-orders/', { width: 'phone', expect_status: 200 })
    await page.setViewportSize({ width: 390, height: 500 })
    await bar(page).getByRole('button', { name: 'Order ships' }).waitFor()
    await page.getByRole('button', { name: 'Add 10mn Exequror', exact: true }).click()
    await bar(page).getByRole('button', { name: 'Order 1 ship' }).waitFor()
    await bar(page).getByText(/Add about \d+ × 10mn Exequror/).waitFor()
    await shot(page, 'ship-orders-phone')
    // It can't be sent yet: the bar leads to the button, where the page says why.
    await bar(page).getByRole('button', { name: 'Order 1 ship' }).click()
    await bar(page).waitFor({ state: 'hidden' })
    await page.getByRole('status').getByText(/Add about/).waitFor()
    await shot(page, 'ship-orders-phone-own')
})

test('an after action report shows its button once @phone', async ({ visit }) => {
    const { page } = await visit('admin', '/fleets/history/124/aar/', { width: 'phone', expect_status: 200 })
    await page.getByPlaceholder('What happened?').first().waitFor()
    await page.waitForTimeout(400)
    await shot(page, 'aar-phone')
    for (const top of [0, 100_000]) {
        await page.evaluate((y) => window.scrollTo(0, y), top)
        await page.waitForTimeout(400)
        const on_screen = await page.locator('.button').filter({ hasText: 'Post to #aars' }).evaluateAll((all) => all.filter((node) => {
            const { top: start, bottom } = node.getBoundingClientRect()
            return node.checkVisibility() && bottom > 0 && start < window.innerHeight
        }).length)
        assert.equal(on_screen, 1, `scrolled to ${top}`)
    }
})

test('the form that adds a hull takes the place of the button that opened it', async ({ visit }) => {
    const { page } = await visit('admin', '/ships/srp/programs/', { expect_status: 200 })
    const add = page.getByRole('button', { name: 'Add hull' }).filter({ visible: true })
    await add.click()
    await page.getByRole('button', { name: 'Cancel' }).filter({ visible: true }).first().waitFor()
    assert.equal(await add.count(), 1)
    await page.getByRole('button', { name: 'Cancel' }).filter({ visible: true }).first().click()
    await add.waitFor()
    assert.equal(await add.count(), 1)
})

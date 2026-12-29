// The sign-in screen: one button, no scrolling to reach it, and it says why the pilot is here and what went wrong.

import { assert, test } from '../harness.mjs'

// The phone top bar and the menu button sit in this strip.
const TOP_BAR = 64

for (const width of ['desktop', 'phone']) {
    test(`the sign-in button is on screen without scrolling @${width}`, async ({ visit }) => {
        const { page } = await visit('anonymous', '/redirects/auth_init', { width, expect_status: 200 })
        assert.equal(await page.locator('main h1').innerText().then((text) => text.toLowerCase()), 'sign in')
        const button = page.getByRole('button', { name: 'Continue with Discord' })
        const box = await button.boundingBox()
        const viewport = page.viewportSize()
        assert.ok(box.y + box.height <= viewport.height, 'the button is below the fold')
        assert.ok(box.x >= 0 && box.x + box.width <= viewport.width, 'the button overflows the page')
        const logo = await page.locator('.sign-in-logo').boundingBox()
        if (width === 'phone') assert.ok(logo.y >= TOP_BAR, `the logo starts at ${logo.y}px, under the top bar`)
        assert.equal(await page.evaluate(() => document.documentElement.scrollWidth > innerWidth), false)
    })

    test(`a declined sign-in says so and offers the same button @${width}`, async ({ visit }) => {
        const { page } = await visit('anonymous', '/auth/login?error=DENIED&id=abc', { width, expect_status: 200 })
        assert.match(await page.locator('main [role="alert"]').innerText(), /Discord didn’t sign you in\. Try again\./)
        assert.ok(await page.getByRole('button', { name: 'Continue with Discord' }).isVisible())
    })
}

test('Apply on a corporation page asks to sign in to apply to it', async ({ visit }) => {
    const { page } = await visit('anonymous', '/alliance/corporations/23456/', { expect_status: 200 })
    const name = (await page.locator('main h1').first().innerText()).trim()
    await page.getByRole('link', { name: 'Apply', exact: true }).filter({ visible: true }).first().click()
    await page.getByRole('link', { name: 'Sign in with your main character' }).click()
    await page.waitForURL(/\/redirects\/auth_init/)
    const title = await page.locator('main h1').innerText()
    assert.equal(title.toLowerCase(), `sign in to apply to ${name}`.toLowerCase())
    const logo = await page.locator('.sign-in-logo').boundingBox()
    assert.ok(logo.width <= 84, `the corporation logo is ${logo.width}px wide and pushes the button down`)
    const saved = (await page.context().cookies()).find((cookie) => cookie.name === 'redirect_after_auth')
    assert.match(decodeURIComponent(saved.value), /^\/alliance\/corporations\/[a-z0-9-]+\/apply\/$/)

    // Discord says no: the screen still names the corporation, and the application is still where they go next.
    await page.goto('/auth/login?error=DENIED&id=abc')
    assert.equal((await page.locator('main h1').innerText()).toLowerCase(), title.toLowerCase())
    assert.match(await page.locator('main [role="alert"]').innerText(), /Try again/)
    const kept = (await page.context().cookies()).find((cookie) => cookie.name === 'redirect_after_auth')
    assert.equal(kept.value, saved.value)
})

test('coming back from sign-in opens the application', async ({ visit }) => {
    const { page } = await visit('outsider', '/alliance/corporations/megacorp/apply/', { expect_status: 200 })
    // No character yet, so that comes first.
    await page.getByRole('button', { name: 'Set your main character' }).waitFor({ timeout: 15_000 })
})

for (const path of ['/alliance/propaganda/my_posts/', '/alliance/propaganda/trash/', '/industry/orders/contract/?order_id=3817&item_id=1&assignment_id=1']) {
    test(`signed out, ${path} offers to sign in and comes back`, async ({ visit }) => {
        const { page } = await visit('anonymous', path, { expect_status: 200 })
        assert.ok(await page.getByRole('button', { name: 'Continue with Discord' }).isVisible())
        const saved = (await page.context().cookies()).find((cookie) => cookie.name === 'redirect_after_auth')
        assert.equal(decodeURIComponent(saved.value), path)
    })
}

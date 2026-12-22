// The account page's "Logout everywhere" button (Account tab) asks first. Cancelling sends
// nothing; accepting posts through htmx and follows the HX-Redirect. The post
// itself is answered here, so the seeded member's sign-in keeps working for
// the other specs (the endpoint is covered by its unit tests).

import { assert, test } from '../harness.mjs'

for (const width of ['desktop', 'phone']) {
    test(`logout everywhere asks before it acts @${width}`, async ({ visit }) => {
        const { page } = await visit('member', '/account/#account', { width, expect_status: 200 })
        const posts = []
        await page.route('**/auth/sign_out_everywhere', (route) => {
            posts.push(route.request())
            return route.fulfill({ status: 204, headers: { 'HX-Redirect': '/' } })
        })

        await page.waitForTimeout(4000); console.log('DEBUG', await page.evaluate(() => ({ alpine: !!window.Alpine, htmx: !!window.htmx, dis: [...document.querySelectorAll('form[hx-post] button, button[type=submit]')].map(b => b.disabled + ' ' + b.textContent.trim().slice(0,30)) })))
        const button = page.getByRole('button', { name: 'Logout everywhere', exact: true })
        await button.click()
        const dialog = page.locator('.button-dialog.open')
        await dialog.getByText('Every browser and app signed in to your account').waitFor()
        if (process.env.E2E_SHOTS) await page.screenshot({ path: `${process.env.E2E_SHOTS}/logout-everywhere-${width}.png` })
        await dialog.getByRole('button', { name: 'Stay signed in' }).click()
        await page.waitForTimeout(300)
        assert.equal(posts.length, 0, 'cancelling still posted')
        assert.match(new URL(page.url()).pathname, /\/account\/$/)

        await button.click()
        await dialog.getByRole('button', { name: 'Logout everywhere', exact: true }).click()
        await page.waitForURL((url) => !url.pathname.endsWith('/account/'))
        assert.equal(posts.length, 1)
        assert.equal(posts[0].headers()['hx-request'], 'true')
    })
}

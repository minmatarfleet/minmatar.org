// The account page's Auth token row: the token is not in the page until the
// pilot presses Get token; then it can be copied.

import { assert, test } from '../harness.mjs'

for (const width of ['desktop', 'phone']) {
    test(`the auth token loads only when asked for @${width}`, async ({ visit }) => {
        const { page } = await visit('member', '/account/?section=access#settings', { width, expect_status: 200 })
        assert.equal(await page.locator('#copy-auth-token').count(), 0, 'the token is in the page before Get token')

        await page.getByRole('button', { name: 'Get token', exact: true }).click()
        const field = page.locator('#copy-auth-token')
        await field.waitFor({ state: 'attached' })
        assert.ok((await field.inputValue()).length > 20, 'no token after Get token')
        await page.getByRole('button', { name: 'Copy', exact: true }).first().waitFor()
    })
}

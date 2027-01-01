// What our bot may do on a Discord server (#4210): each place that adds it asks
// for only what was picked, and the same list changes it later. Discord's own
// page is answered here, so nothing leaves the machine.

import { assert, test } from '../harness.mjs'

const CORPORATION = '/admin/corporations/98000950/?section=discord'
const CAMPAIGN = '/campaigns/e2e-push/'
const ALLY = '900000000000000960'

/**
 * Presses `button`, runs the site's connect page and answers with where it
 * sends the browser: the API, which asks Discord for these picks.
 */
async function asked(page, button) {
    let sent = ''
    await page.route('**/redirects/**', async (route) => {
        const response = await route.fetch({ maxRedirects: 0 })
        sent = response.headers().location ?? `HTTP ${response.status()}`
        await route.fulfill({ contentType: 'text/html', body: '<h1>On to Discord</h1>' })
    })
    await button.click()
    await page.getByRole('heading', { name: 'On to Discord' }).waitFor()
    const url = new URL(sent)
    return { path: url.pathname, allow: url.searchParams.get('allow'), server: url.searchParams.get('server') }
}

async function turn_switch(scope, name) {
    await scope.locator('label').filter({ hasText: name }).first().click()
}

for (const width of ['desktop', 'phone']) {
    test(`a corporation turns one thing off, and Discord is asked for the rest @${width}`, async ({ visit }) => {
        const { page } = await visit('admin', CORPORATION, { width, expect_status: 200 })
        const list = page.locator('.discord-bot-abilities')
        await list.waitFor()
        assert.ok(await list.getByRole('checkbox', { name: /Keep a working invite/ }).isChecked())
        assert.ok(await list.getByRole('checkbox', { name: /Remove people/ }).isChecked())
        assert.equal(await page.getByRole('button', { name: 'Save changes' }).filter({ visible: true }).count(), 0, 'Save waits for a change')
        await turn_switch(list, /Remove people/)
        const go = page.getByRole('button', { name: 'Continue to Discord' }).filter({ visible: true })
        await go.waitFor()
        assert.deepEqual(await asked(page, go), {
            path: '/api/eveonline/corporations/corporations/98000950/discord/bot/connect', allow: 'invite', server: null,
        })
    })

    test(`unsaved changes on the corporation Discord page hold the other form back @${width}`, async ({ visit }) => {
        const { page } = await visit('admin', CORPORATION, { width, expect_status: 200 })
        const list = page.locator('.discord-bot-abilities')
        await list.waitFor()
        const switched = list.getByRole('checkbox', { name: /Remove people/ })
        const policy = page.getByRole('radio', { name: /Corporation members/ }).or(page.locator('input[name=member_policy][value=corporation]')).first()
        const allow = page.getByRole('link', { name: 'Allow in Discord' })
        // Another corporation's offer is on this page too: answering it reloads the section.
        const waits = (part) => page.locator(`[data-discord-part=${part}]`).getByText('Save or discard your changes first.').waitFor()
        await allow.waitFor()
        await policy.check({ force: true })
        await waits('bot')
        await waits('offer')
        await page.getByText('Save first, then allow it in Discord.').filter({ visible: true }).waitFor()
        assert.equal(await allow.isVisible(), false)
        assert.ok(await list.evaluate((form) => Boolean(form.closest('[inert]'))))
        await page.reload()
        await list.waitFor()
        await turn_switch(list, /Remove people/)
        assert.equal(await switched.isChecked(), false)
        await waits('access')
        await waits('offer')
        assert.ok(await policy.evaluate((input) => Boolean(input.closest('[inert]'))))
        await page.getByRole('button', { name: 'Discard' }).filter({ visible: true }).click()
        await page.waitForFunction(() => !document.querySelector('[data-discord-part] [inert]'))
        assert.ok(await switched.isChecked())
    })

    test(`an ally picks before Discord opens @${width}`, async ({ visit }) => {
        const { page } = await visit('coordinator', `${CAMPAIGN}#discord`, { width, expect_status: 200 })
        await page.getByRole('button', { name: 'Link a Discord server' }).click()
        const dialog = page.locator('.button-dialog.open')
        await dialog.getByText('Ping @everyone when a fleet starts').waitFor()
        await turn_switch(dialog, /Ping @everyone/)
        assert.deepEqual(await asked(page, dialog.getByRole('button', { name: 'Add to Discord' })), {
            path: '/api/campaigns/e2e-push/discord/bot/connect', allow: '', server: null,
        })
    })

    test(`a linked server gives Administrator back @${width}`, async ({ visit }) => {
        const { page } = await visit('coordinator', `${CAMPAIGN}#discord`, { width, expect_status: 200 })
        await page.getByText('The bot is an administrator here').waitFor()
        await page.getByRole('button', { name: 'Reduce permissions' }).click()
        const dialog = page.locator('.button-dialog.open')
        await dialog.getByText('This is all it needs.').waitFor()
        assert.deepEqual(await asked(page, dialog.getByRole('button', { name: 'Reduce in Discord' })), {
            path: '/api/campaigns/e2e-push/discord/bot/connect', allow: 'ping', server: ALLY,
        })
    })

    test(`a tribe adds its server with roles only @${width}`, async ({ visit }) => {
        const { page } = await visit('admin', '/alliance/tribes/901/', { width, expect_status: 200 })
        await page.getByRole('button', { name: 'Add your Discord server' }).click()
        const dialog = page.locator('.button-dialog.open')
        await dialog.getByText('Give tribe members their roles').waitFor()
        assert.deepEqual(await asked(page, dialog.getByRole('button', { name: 'Add to Discord' })), {
            path: '/api/tribes/901/discord/bot/connect', allow: 'roles', server: null,
        })
    })

    test(`Admin lists the servers where the bot can do too much @${width}`, async ({ visit }) => {
        const { page } = await visit('admin', '/admin/discord-servers/', { width, expect_status: 200 })
        await page.getByRole('heading', { name: 'Can do more than it needs' }).waitFor()
        await page.getByRole('link', { name: /E2E Channel Server.*Can remove people, never does/ }).waitFor()
        await page.getByRole('link', { name: /E2E Ally Server.*Administrator/ }).click()
        await page.getByRole('heading', { name: 'E2E Ally Server' }).first().waitFor()
        await page.getByText('Turn Administrator off').waitFor()
        await page.getByRole('button', { name: 'Check now' }).click()
        // Nothing here reaches Discord.
        await page.getByRole('status').filter({ hasText: 'Discord didn’t answer. Try again.' }).waitFor()
        const { scroll, client } = await page.evaluate(() => ({ scroll: document.documentElement.scrollWidth, client: document.documentElement.clientWidth }))
        assert.ok(scroll <= client, 'the page scrolls sideways')
    })
}

test('cancelling on Discord says nothing changed', async ({ visit }) => {
    const { page } = await visit('coordinator', `${CAMPAIGN}?discord_bot_error=denied#discord`, { expect_status: 200 })
    await page.getByText('You cancelled in Discord, so nothing changed.').waitFor()
})

test('our coordination Discord offers to reduce an ally’s server from Settings', async ({ visit }) => {
    const { page } = await visit('admin', `${CAMPAIGN}?section=coordination#settings`, { expect_status: 200 })
    await page.getByRole('button', { name: 'Reduce permissions' }).first().click()
    await page.locator('.button-dialog.open').getByRole('button', { name: 'Reduce in Discord' }).waitFor()
})

test('a pilot has no Discord servers page', async ({ visit }) => {
    await visit('member', '/admin/discord-servers/', { expect_status: 404 })
})

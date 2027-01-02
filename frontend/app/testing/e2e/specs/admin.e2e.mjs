// Admin (#3844): one page for every setting a person manages, opened from the gear.

import { assert, test } from '../harness.mjs'

const shot = async (page, name) => {
    if (process.env.E2E_SHOTS) await page.screenshot({ path: `${process.env.E2E_SHOTS}/admin-${name}.png`, fullPage: true })
}
const no_sideways_scroll = async (page) =>
    assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth), 'the page scrolls sideways')

test('the gear opens Admin with the ten areas, and a screen opens beside the list', async ({ visit }) => {
    const { page } = await visit('admin', '/tasks/')
    await page.locator('.neocom a[href="/admin/"]').click()
    await page.waitForURL('**/admin/')
    const nav = page.getByRole('navigation', { name: 'What you manage' })
    const areas = (await nav.locator('.admin-nav__area').allInnerTexts()).map((text) => text.trim())
    assert.deepEqual(areas.map((text) => text.split(/\s*\n/)[0]), ['To approve', 'Corporations', 'Tribes', 'Fleets', 'Ships', 'Market', 'Industry', 'Learning', 'Content', 'Pilots', 'Site', 'Changes'])
    await shot(page, 'index-desktop')

    await nav.getByText('Market', { exact: true }).click()
    await nav.getByRole('link', { name: 'Freight' }).click()
    await page.waitForURL('**/market/freight/routes/')
    await page.getByRole('heading', { name: 'Freight', exact: true }).waitFor()
    assert.equal(await nav.getByRole('link', { name: 'Freight' }).getAttribute('aria-current'), 'page')
    // Only the gear is lit, not Market too.
    assert.equal(await page.locator('.neocom .neocom-button.active').count(), 1)
    await page.getByRole('button', { name: 'Add route' }).waitFor()
    await shot(page, 'freight-desktop')
})

test('/manage/ leads to Admin, and the old learning tabs open their screen', async ({ visit }) => {
    const { page } = await visit('admin', '/manage/')
    assert.equal(new URL(page.url()).pathname, '/admin/')
    await page.goto(new URL('/learning/manage/#certificates', page.url()).href)
    await page.waitForURL('**/learning/manage/?screen=certificates')
    await page.getByRole('heading', { name: 'Certificates', level: 2 }).first().waitFor()
})

test('a pilot who manages nothing has no gear', async ({ visit }) => {
    const { page } = await visit('member', '/tasks/')
    await page.locator('.neocom a[href="/tasks/"]').waitFor()
    assert.equal(await page.locator('a[href="/admin/"]').count(), 0)
})

test('a director who is also a chief gets those two, with their sections', async ({ visit }) => {
    const { page } = await visit('leader', '/admin/')
    const nav = page.getByRole('navigation', { name: 'What you manage' })
    const areas = (await nav.locator('.admin-nav__area').allInnerTexts()).map((text) => text.trim())
    assert.deepEqual(areas, ['MegaCorp', 'Carriers', 'Changes'])
    await nav.getByText('MegaCorp', { exact: true }).click()
    await nav.getByRole('link', { name: 'Requirements' }).click()
    await page.waitForURL('**/admin/corporations/*/?section=requirements')
    await page.getByRole('heading', { name: 'Requirements', exact: true }).waitFor()
    await shot(page, 'leader-desktop')
    await nav.getByText('Carriers', { exact: true }).click()
    await nav.getByRole('link', { name: 'About page' }).click()
    await page.waitForURL('**/admin/tribes/*/*/?section=about')
    await page.getByRole('heading', { name: 'About page', exact: true }).waitFor()
    await shot(page, 'leader-group-desktop')
})

test('a leader cannot open a group or corporation they do not run', async ({ visit }) => {
    await visit('member', '/admin/tribes/1/3844/', { expect_status: 404 })
})

test('on a phone the list is a page, and a screen has the way back @phone', async ({ visit }) => {
    const { page } = await visit('admin', '/admin/', { width: 'phone' })
    await page.getByText('Market', { exact: true }).locator('visible=true').click()
    await no_sideways_scroll(page)
    await shot(page, 'index-phone')
    await page.getByRole('link', { name: 'Buyback', exact: true }).click()
    await page.waitForURL('**/market/buyback/settings/')
    await page.getByRole('heading', { name: 'Buyback', exact: true }).waitFor()
    await no_sideways_scroll(page)
    await shot(page, 'buyback-phone')
    await page.locator('.admin__back').click()
    await page.waitForURL('**/admin/')
})

/** Saves a new fuel price on Freight, and returns the row Changes has for it. */
const change_fuel_price = async (page, price) => {
    await page.goto(new URL('/market/freight/routes/?section=pricing', page.url()).href)
    await page.locator('#freight-base-fuel').fill(price)
    const saved = page.waitForResponse((response) => response.url().includes('freight_settings_component') && response.request().method() === 'POST')
    await page.getByRole('region', { name: 'Page actions' }).getByRole('button', { name: /^Save/ }).click()
    await saved
    await page.goto(new URL('/admin/changes/', page.url()).href)
    return page.locator('.admin-change').first()
}

test('a saved setting is in Changes with its old and new value, and Undo puts it back', async ({ visit }) => {
    const { page } = await visit('admin', '/admin/changes/')
    await page.getByRole('heading', { name: 'Changes', exact: true }).waitFor()
    const row = await change_fuel_price(page, '9,111')
    await page.getByRole('heading', { name: 'Today' }).waitFor()
    assert.match(await row.innerText(), /→ 9,111/)
    await shot(page, 'changes-desktop')

    await row.getByRole('button', { name: /^Undo/ }).click()
    await row.getByText('Undone').waitFor()
    await page.reload()
    // The undo is a change of its own, on top.
    assert.match(await page.locator('.admin-change').first().innerText(), /9,111 →/)
    assert.match(await page.locator('.admin-change').nth(1).innerText(), /Undone/)
})

test('a setting that changed again since stays, and the row says so', async ({ visit }) => {
    const { page } = await visit('admin', '/admin/changes/')
    const id = await (await change_fuel_price(page, '9,222')).getAttribute('data-change')
    await change_fuel_price(page, '9,333')
    const row = page.locator(`[data-change="${id}"]`)
    await row.getByRole('button', { name: /^Undo/ }).click()
    await row.getByText('It changed again since').waitFor()
    await shot(page, 'changes-refused')
    assert.equal(await row.getByRole('button', { name: /^Undo/ }).count(), 0)
    await page.goto(new URL('/market/freight/routes/?section=pricing', page.url()).href)
    assert.equal(await page.locator('#freight-base-fuel').inputValue(), '9,333')
})

test('on a phone a change opens for who made it and Undo @phone', async ({ visit }) => {
    const { page } = await visit('admin', '/admin/changes/', { width: 'phone' })
    const row = await change_fuel_price(page, '9,444')
    const undo = row.locator('.admin-change__undo button')
    assert.equal(await undo.isVisible(), false)
    await row.locator('.admin-change__toggle').click()
    await undo.waitFor()
    await no_sideways_scroll(page)
    await shot(page, 'changes-phone')
})

test('a setting is found by its name, with its value, and opens on its screen', async ({ visit }) => {
    const { page } = await visit('admin', '/admin/')
    const field = page.getByRole('searchbox', { name: 'Find a setting' })
    await field.fill('surplus')
    const found = page.locator('#admin-found')
    await found.getByRole('link', { name: /Surplus, share of Jita buy/ }).waitFor()
    assert.equal(await page.locator('.admin__screen').isVisible(), false)
    await shot(page, 'find-desktop')
    await field.fill('')
    await page.locator('.admin__screen').waitFor()
    assert.equal(await found.isVisible(), false)
    await field.fill('cyno')
    await found.getByRole('link', { name: /Per cyno/ }).click()
    await page.waitForURL('**/market/freight/routes/?section=pricing')
})

test('a leader with only their own corporation and group has no search', async ({ visit }) => {
    const { page } = await visit('leader', '/admin/')
    await page.getByRole('navigation', { name: 'What you manage' }).waitFor()
    assert.equal(await page.getByRole('searchbox', { name: 'Find a setting' }).count(), 0)
})

test('on a phone what was found takes the place of the list @phone', async ({ visit }) => {
    const { page } = await visit('admin', '/admin/', { width: 'phone' })
    await page.getByRole('searchbox', { name: 'Find a setting' }).fill('jita')
    await page.locator('#admin-found').getByRole('link', { name: /Surplus/ }).waitFor()
    assert.equal(await page.locator('.admin-nav').isVisible(), false)
    await no_sideways_scroll(page)
    await shot(page, 'find-phone')
})

test('a request is opened from To approve, one change is left out, and the rest are saved', async ({ visit }) => {
    const { page } = await visit('admin', '/admin/')
    await page.getByRole('navigation', { name: 'What you manage' }).getByRole('link', { name: /^To approve/ }).click()
    await page.waitForURL('**/admin/approve/')
    await shot(page, 'approve-desktop')
    await page.getByRole('link', { name: /^Freight, / }).first().click()
    await page.waitForURL('**/admin/approve/*/')
    const boxes = page.locator('.admin-request input[name="change"]')
    const total = await boxes.count()
    assert.ok(total > 1)
    await shot(page, 'request-desktop')
    // The box itself is drawn by its label, and the keyboard reaches it.
    await boxes.last().focus()
    await page.keyboard.press('Space')
    await page.getByRole('button', { name: `Approve ${total - 1} of ${total}` }).click()
    await page.getByText(/^Approved by /).waitFor()
    await page.getByText('Left out').waitFor()
    await shot(page, 'request-approved')

    await page.goto(new URL('/admin/changes/', page.url()).href)
    assert.match(await page.locator('.admin-change').first().innerText(), /Member Pilot with Claude, approved by /)
    await shot(page, 'changes-assistant')
})

test('the pilot who asked can open the request, with no Admin around it, and take it back', async ({ visit }) => {
    const admin = await visit('admin', '/admin/approve/')
    const path = await admin.page.getByRole('link', { name: /^Freight, / }).first().getAttribute('href')
    await visit('leader', path, { expect_status: 404 })
    const { page } = await visit('member', path)
    await page.getByText('Waiting for approval').waitFor()
    assert.equal(await page.getByRole('navigation', { name: 'What you manage' }).count(), 0)
    await shot(page, 'request-asker')
    await page.getByRole('button', { name: 'Withdraw' }).click()
    await page.getByText(/^Withdrawn/).waitFor()
})

test('a superuser turns off approval for one action, and it stays off @phone', async ({ visit }) => {
    const { page } = await visit('admin', '/admin/assistants/', { width: 'phone' })
    const name = 'Route prices and limits needs approval'
    const row = page.locator('.admin-assistant', { hasText: 'Route prices and limits' })
    await row.getByText('Freighters chiefs').or(row.getByText('Superusers')).waitFor()
    await no_sideways_scroll(page)
    await shot(page, 'assistants-phone')
    const count = page.locator('#assistants-market-count')
    const before = (await count.innerText()).trim()
    await page.getByRole('checkbox', { name }).focus()
    await page.keyboard.press('Space')
    await page.waitForFunction((text) => document.querySelector('#assistants-market-count')?.textContent.trim() !== text, before)
    await page.reload()
    assert.equal(await page.getByRole('checkbox', { name }).isChecked(), false)
    await shot(page, 'assistants-phone-off')
})

test('on a phone the two buttons stay at the foot of a request @phone', async ({ visit }) => {
    const { page } = await visit('admin', '/admin/approve/', { width: 'phone' })
    await shot(page, 'approve-phone')
    await page.getByRole('link', { name: /^Freight, / }).first().click()
    await page.getByRole('button', { name: 'Turn down' }).waitFor()
    await page.getByRole('link', { name: 'To approve' }).waitFor()
    await no_sideways_scroll(page)
    await shot(page, 'request-phone')
})

test('the button that adds something says whether its form is open', async ({ visit }) => {
    const { page } = await visit('admin', '/ships/srp/programs/')
    const add = page.locator('button[aria-controls="srp-add"]')
    await page.locator('button[aria-controls="srp-add"][aria-expanded="false"]').waitFor()
    await add.click()
    // The button hides once its form is open, so it is there but not visible.
    await page.locator('button[aria-controls="srp-add"][aria-expanded="true"]').waitFor({ state: 'attached' })
    await page.locator('#srp-add').waitFor()
})

test('ESI health has the place its message buttons answer in', async ({ visit }) => {
    const { page } = await visit('admin', '/manage/esi-health/')
    assert.equal(await page.locator('#esi-health-message-result').count(), 1)
})

test('the way back sits between Menu and the logo @phone', async ({ visit }) => {
    const { page } = await visit('admin', '/market/buyback/settings/', { width: 'phone' })
    const back = await page.locator('.admin__back').boundingBox()
    const menu = await page.locator('.phone-bar button').first().boundingBox()
    const logo = await page.locator('.phone-bar__logo').first().boundingBox()
    await shot(page, 'back-phone')
    assert.ok(back.x >= menu.x + menu.width, 'the way back is under Menu')
    assert.ok(back.x + back.width <= logo.x, 'the way back is under the logo')
})

for (const width of ['desktop', 'phone'])
    test(`both ways of a freight route are one row, and it opens to be edited @${width}`, async ({ visit }) => {
        const { page } = await visit('admin', '/market/freight/routes/', { width })
        const row = page.locator('.freight-lane').filter({ hasText: '⇄' }).first()
        await row.waitFor()
        assert.equal(await row.getByRole('button').count(), 1)
        assert.equal(await page.getByRole('columnheader', { name: 'Back', exact: true }).isVisible(), width === 'desktop')
        assert.equal(await row.locator('.freight-lane__both').isVisible(), width === 'phone')
        await shot(page, `freight-${width}`)
        await row.getByRole('button').click()
        await page.locator('#freight-route-editor').waitFor()
    })

for (const width of ['desktop', 'phone'])
    test(`a buyback number is changed in place, with what it means in ISK @${width}`, async ({ visit }) => {
        const { page } = await visit('admin', '/market/buyback/settings/', { width })
        const field = page.getByRole('spinbutton', { name: 'In demand' })
        const old = await field.inputValue()
        const next = old === '75' ? '74' : '75'
        await field.fill(next)
        await page.getByText(`In demand: ${old}% → ${next}%`).waitFor()
        await page.getByText(`100M at Jita buy pays ${next}M, was ${old}M`).waitFor()
        await shot(page, `buyback-changed-${width}`)
        await page.getByRole('button', { name: 'Save', exact: true }).click()
        await page.getByText(`In demand: ${old}% → ${next}%`).waitFor({ state: 'hidden' })
        await page.getByRole('status').getByText('Rates saved').waitFor()
        await page.reload()
        assert.equal(await field.inputValue(), next)
    })

// After a save the keyboard starts again at the top of the list. The browser can focus it before htmx has wired up
// the picker, and what is typed until then is lost: htmx takes its class off as it does.
const list_is_ready = (section) => section.locator('.buyback-list:not(.htmx-added) .buyback-list__hint:focus').waitFor()

for (const width of ['desktop', 'phone'])
    test(`buyback stations are made main, removed and added again @${width}`, async ({ visit }) => {
        const { page } = await visit('admin', '/market/buyback/settings/', { width })
        const section = page.locator('#bb-stations')
        const main = section.getByRole('listitem').filter({ hasText: 'Main' }).first()
        await section.getByRole('button', { name: /^Stations/ }).click()
        await section.getByRole('button', { name: /^Make main: Gukarla/ }).waitFor()
        await section.getByText('Amo + 1').waitFor()
        await no_sideways_scroll(page)
        await shot(page, `buyback-stations-${width}`)

        await section.getByRole('button', { name: /^Make main: Gukarla/ }).click()
        await section.getByText('Gukarla + 1').waitFor()
        await page.getByRole('status').getByText(/^Gukarla.* is the main station$/).waitFor()
        assert.match(await main.innerText(), /Gukarla/)
        assert.equal(await section.getByRole('button', { name: /^Remove: Gukarla/ }).count(), 0)
        await section.getByRole('button', { name: /^Make main: Amo/ }).click()
        await section.getByText('Amo + 1').waitFor()

        await section.getByRole('button', { name: /^Remove: Gukarla/ }).click()
        await section.getByRole('button', { name: /^Remove/ }).waitFor({ state: 'detached' })
        await list_is_ready(section)
        await page.getByRole('status').getByText(/^Gukarla.* removed$/).waitFor()
        await section.getByRole('combobox', { name: 'Add a station' }).fill('gukarla')
        await section.getByRole('option', { name: /Gukarla/ }).first().click()
        await section.getByText('Amo + 1').waitFor()
        await page.reload()
        await section.getByText('Amo + 1').waitFor()
    })

test('a buyback item that is removed leaves the list, and the toast names it', async ({ visit }) => {
    const { page } = await visit('admin', '/market/buyback/settings/')
    const section = page.locator('#bb-items')
    await section.getByRole('button').first().click()
    // Not one that buyback.e2e.mjs sells.
    const row = section.locator('tbody[id^="bb-item-"]').filter({ hasText: 'Biofuels' })
    await row.waitFor()
    const [id, name] = [await row.getAttribute('id'), await row.locator('.manage-who__name').innerText()]
    await row.getByRole('button', { name: 'Remove' }).click()
    await page.getByRole('dialog').getByRole('button', { name: 'Remove' }).click()
    await page.getByRole('status').getByText(`${name} removed`, { exact: true }).waitFor()
    await page.locator(`[id="${id}"]`).waitFor({ state: 'detached' })
    await shot(page, 'buyback-item-removed')
})

test('a freight route that is saved closes its editor and is named', async ({ visit }) => {
    const { page } = await visit('admin', '/market/freight/routes/', { width: 'phone' })
    const list = page.locator('#freight-routes-list')
    await list.getByRole('button').first().click()
    await page.locator('#freight-route-editor').getByRole('button', { name: /^Save/ }).click()
    await page.getByRole('status').getByText(/^\S.* to .* saved$/).waitFor()
    await page.locator('#freight-route-editor').waitFor({ state: 'hidden' })
    await shot(page, 'freight-route-saved')
})

for (const width of ['desktop', 'phone'])
    test(`a buyback coordinator is removed and added by name, and Changes names them @${width}`, async ({ visit }) => {
        const { page } = await visit('admin', '/market/buyback/settings/', { width })
        const section = page.locator('#bb-coordinators')
        await section.getByRole('button', { name: /^Coordinators/ }).click()
        const remove = section.getByRole('button', { name: /^Remove: / })
        await remove.first().waitFor()
        const count = await remove.count()
        const name = (await remove.first().getAttribute('aria-label')).replace('Remove: ', '')
        await no_sideways_scroll(page)
        await shot(page, `buyback-coordinators-${width}`)
        await remove.first().click()
        await section.getByRole('button', { name: `Remove: ${name}` }).waitFor({ state: 'detached' })
        await list_is_ready(section)

        await section.getByRole('combobox', { name: 'Add a coordinator' }).fill(name)
        await section.getByRole('option', { name }).first().click()
        await section.getByRole('button', { name: `Remove: ${name}` }).waitFor()
        assert.equal(await remove.count(), count)
        await page.goto(new URL('/admin/changes/', page.url()).href)
        assert.match(await page.locator('.admin-change').first().innerText(), new RegExp(`Buyback, coordinators[^]*→[^]*${name}`))
    })

for (const width of ['desktop', 'phone'])
    test(`a corporation requirement is one row that opens to be edited @${width}`, async ({ visit }) => {
        const { page } = await visit('leader', '/admin/', { width })
        const nav = page.getByRole('navigation', { name: 'What you manage' })
        await nav.getByText('MegaCorp', { exact: true }).click()
        await nav.getByRole('link', { name: 'Requirements' }).click()
        const root = page.locator('#corporation-requirements')
        await root.waitFor()
        if (await root.locator('.corp-req__rule').count() === 0) {
            await root.getByRole('button', { name: 'Add requirement' }).click()
            await root.locator('form').first().getByRole('button', { name: 'Add requirement' }).click()
        }
        await root.locator('.corp-req__rule').first().waitFor()
        await page.waitForTimeout(400) // The page's own fade.
        await shot(page, `requirements-${width}`)
        // The row says which it is; it is changed in the form, not in the row.
        const row = root.locator('.corp-req__rule').first()
        const importance = row.locator('.corp-req__importance')
        const next = await importance.innerText() === 'Preferred' ? 'Required' : 'Preferred'
        assert.equal(await row.getByRole('button').count(), 1)
        if (width === 'phone')
            await page.mouse.click(...await row.locator('strong').boundingBox().then((box) => [box.x + 10, box.y + 10]))
        else
            await row.getByRole('button', { name: /^Edit/ }).click()
        const editor = root.locator('.corp-req__editor')
        await editor.waitFor()
        await shot(page, `requirement-open-${width}`)
        await editor.getByText(next, { exact: true }).click()
        await editor.getByRole('button', { name: 'Done' }).click()
        await editor.waitFor({ state: 'detached' })
        assert.equal(await importance.innerText(), next)
    })

for (const width of ['desktop', 'phone'])
    test(`Ask Claude opens a chat with the request typed in @${width}`, async ({ visit }) => {
        const { page } = await visit('admin', '/market/freight/routes/', { width })
        const line = page.locator('.admin-ask')
        const link = line.getByRole('link')
        const asked = async () => new URL(await link.getAttribute('href')).searchParams.get('q')
        assert.ok((await link.innerText()).trim().startsWith(width === 'phone' ? 'Ask Claude' : 'Open in Claude'))
        assert.equal(await link.getAttribute('target'), '_blank')
        assert.equal(await asked(), 'With Minmatar Fleet, change Freight: ')
        await page.locator('.freight-lane').first().waitFor()
        await page.waitForTimeout(400) // The page's own fade.
        await shot(page, `ask-${width}`)
        await no_sideways_scroll(page)
        if (width === 'phone') {
            assert.equal(await line.getByRole('textbox').isVisible(), false)
            return
        }
        await page.context().route('https://claude.ai/**', (route) => route.fulfill({ body: 'Claude' }))
        await line.getByRole('textbox', { name: 'Ask Claude' }).fill('raise every Jita route by 50')
        const [chat] = await Promise.all([page.context().waitForEvent('page'), page.keyboard.press('Enter')])
        assert.equal(new URL(chat.url()).searchParams.get('q'), 'With Minmatar Fleet, change Freight: raise every Jita route by 50')
    })

test('the line hides on a screen without it, and while the area is off for assistants', async ({ visit }) => {
    // Buyback has no line by design; SRP amounts has one, but its area is off.
    for (const path of ['/market/buyback/settings/', '/ships/srp/programs/']) {
        const { page } = await visit('admin', path)
        await page.locator('.admin__heading').waitFor()
        assert.equal(await page.locator('.admin-ask').count(), 0, path)
    }
})

for (const width of ['desktop', 'phone'])
    test(`before Claude is connected the line leads to its setup page @${width}`, async ({ visit }) => {
        // A superuser who hasn't connected an assistant.
        const { page } = await visit('hoarder', '/admin/corporations/', { width })
        const corporation = await page.locator('.admin__screen').getByRole('link', { name: 'MegaCorp' }).getAttribute('href')
        await page.goto(new URL(`${corporation.split('?')[0]}?section=requirements`, page.url()).href)
        const connect = page.locator('.admin-ask').getByRole('link', { name: 'Connect Claude' })
        await connect.waitFor()
        await page.waitForTimeout(400) // The page's own fade.
        await shot(page, `ask-connect-${width}`)
        await no_sideways_scroll(page)
        await connect.click()
        await page.waitForURL('**/mcp/')
    })

for (const width of ['desktop', 'phone']) {
    test(`a new task and a finished one are toasts @${width}`, async ({ visit }) => {
        const { page } = await visit('admin', '/tasks/', { width })
        const said = (text) => page.getByRole('status').getByText(text, { exact: true }).waitFor()
        const title = `Move the Azbel, ${width}`
        await page.getByRole('button', { name: 'Create task' }).filter({ visible: true }).first().click()
        const dialog = page.getByRole('dialog').filter({ has: page.locator('#task-new-title'), visible: true })
        await dialog.locator('#task-new-title').fill(title)
        await dialog.locator('#task-new-search').pressSequentially('Admin')
        await dialog.locator('#task-new-people label').first().click()
        await dialog.getByRole('button', { name: 'Create task' }).click()
        await said('Task created')
        await dialog.waitFor({ state: 'hidden' })
        await no_sideways_scroll(page)
        await shot(page, `task-created-${width}`)

        const row = page.locator('#tasks-mine .task-row').filter({ hasText: title })
        await row.getByText(title).click()
        await row.getByRole('button', { name: 'Mark done' }).click()
        await said('Task done')
        await row.waitFor({ state: 'hidden' })
    })
}

test('what failed while a page loaded is a red toast, on signed-out pages too', async ({ visit }) => {
    for (const [who, path, width] of [['member', '/tasks/', 'desktop'], ['anonymous', '/friend/', 'phone']]) {
        const { page } = await visit(who, path, { width })
        await page.context().addCookies([{ name: 'middleware_error', value: 'Your%20characters%20did%20not%20load', url: new URL('/', page.url()).href }])
        await page.reload()
        const failed = page.locator('.toasts').getByText('Your characters did not load')
        await failed.waitFor()
        await shot(page, `page-failed-${width}`)
        await page.reload()
        await page.waitForLoadState('networkidle')
        assert.equal(await failed.count(), 0)
    }
})

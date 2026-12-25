// "Who can see it" end to end: a superuser adds a character to Ships and to Ship
// orders, its pilot gets in, and loses both when it is taken off. The pilot is a
// campaign coordinator from outside the alliance, whom nothing else lets in.

import { test } from '../harness.mjs'

const SHIPS = '/market/freight/ships/'
const ORDER = '/market/ship-orders/'
const NAME = 'Front Coordinator'

for (const { feature, manage, open, closed } of [
    {
        feature: 'Ships',
        manage: '/market/freight/routes/?section=ships',
        open: async (visit) => {
            const { page } = await visit('coordinator', SHIPS, { expect_status: 200 })
            await page.getByRole('link', { name: 'Ships', exact: true }).first().waitFor()
            await page.getByText('Ships is only open to a few pilots').waitFor({ state: 'detached' })
        },
        closed: async (visit) => {
            const { page } = await visit('coordinator', SHIPS, { expect_status: 200 })
            await page.getByText('Ships is only open to a few pilots').waitFor()
        },
    },
    {
        feature: 'Ship orders',
        manage: ORDER,
        open: (visit) => visit('coordinator', ORDER, { expect_status: 200 }),
        closed: (visit) => visit('coordinator', ORDER, { expect_status: 403 }),
    },
]) {
    test(`an added character's pilot sees ${feature} until it is taken off`, async ({ visit }) => {
        await closed(visit)
        const { page } = await visit('admin', manage, { expect_status: 200 })
        const section = page.getByRole('region', { name: `Who can see ${feature}` })
        await section.getByRole('combobox', { name: 'Add a character' }).fill(NAME)
        await section.getByRole('option', { name: NAME }).click()
        const remove = section.getByRole('button', { name: `Remove ${NAME}` })
        await remove.waitFor()
        await open(visit)
        await remove.click()
        await remove.waitFor({ state: 'detached' })
        await closed(visit)
    })
}

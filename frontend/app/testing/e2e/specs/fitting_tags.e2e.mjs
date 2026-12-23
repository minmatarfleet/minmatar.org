// The tags on the propose form: where a fit is listed, how it is flown.

import { assert, test } from '../harness.mjs'

for (const width of ['desktop', 'phone']) {
    test(`the propose form offers tags by area and by style @${width}`, async ({ visit }) => {
        const { page } = await visit('admin', '/ships/fittings/propose/', { width, expect_status: 200 })
        const area = page.getByRole('group', { name: 'Where it is listed' })
        assert.equal(await area.getByLabel('PVE').count(), 1)
        const style = page.getByRole('group', { name: 'How it is flown' })
        assert.equal(await style.getByLabel('Scram kite').count(), 1)
        await area.getByLabel('Solo').check({ force: true })
        await style.scrollIntoViewIfNeeded()
        const box = await style.boundingBox()
        assert.ok(box && box.x + box.width <= page.viewportSize().width + 1, 'the tags overflow the page')
    })
}

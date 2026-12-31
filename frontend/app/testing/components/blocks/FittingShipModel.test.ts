// @vitest-environment node
import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { expect, test } from 'vitest'

import FittingShipModel from '@components/blocks/FittingShipModel.astro'

const render = async (ship_id: number) => {
    const container = await AstroContainer.create()
    return container.renderToString(FittingShipModel as any, { props: { ship_id, ship_name: 'Ship' } })
}

test('the page itself holds the picture and the address of the 3D ship, not the model (#4177)', async () => {
    const html = await render(587)
    expect(html).toContain('/images/ships/cutouts/587')
    expect(html).toContain('EVE_Model_Gallery/models/587_lite.glb')
    expect(html).not.toContain('<model-viewer')
    expect(html).not.toContain('<script')
})

test('a ship with no cut-out shows its ordinary render, faded', async () => {
    const html = await render(1)
    expect(html).toContain('/types/1/render')
    expect(html).toContain('fitting-ship__picture--faded')
})

test('a hull whose model is too heavy, or that has none, only has its picture', async () => {
    // The Apocalypse model is 5.2 MB; type 1 is not a ship.
    for (const ship_id of [642, 1]) {
        const html = await render(ship_id)
        expect(html).toContain('fitting-ship__picture')
        expect(html).not.toContain('EVE_Model_Gallery')
        expect(html).not.toContain('x-data')
    }
})

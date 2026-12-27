// @vitest-environment node
import { existsSync, readdirSync } from 'node:fs'
import { expect, test } from 'vitest'

import made from '@json/item_link_pictures.json'
import { doctrine_ships, item_picture_path } from '@helpers/item_pictures'
import type { DoctrineType } from '@dtypes/layout_components'

test.each(Object.entries(made))('every one of the %s in the list has its picture, and no picture is left over', (kind, names) => {
    const directory = `public/images/link-previews/${kind}`
    for (const id of Object.keys(names)) expect(existsSync(`${directory}/${id}.jpg`), id).toBe(true)
    // The past campaigns, which are pages of ours, share the campaigns' folder.
    if (kind !== 'campaigns') expect(readdirSync(directory)).toHaveLength(Object.keys(names).length)
})

test('one that is new, or was renamed since, has no picture', () => {
    const [id, name] = Object.entries(made.doctrines)[0]
    expect(item_picture_path('doctrines', id, name)).toBe(`/images/link-previews/doctrines/${id}.jpg`)
    expect(item_picture_path('doctrines', id, 'Renamed')).toBeUndefined()
    expect(item_picture_path('doctrines', 0, name)).toBeUndefined()
    expect(item_picture_path('campaigns', 'constructor', 'Object')).toBeUndefined()
})

test("a doctrine's picture has its first four hulls, main ships first, each once", () => {
    const fits = (...ship_ids: number[]) => ship_ids.map((ship_id) => ({ ship_id }))
    const doctrine = { support_fittings: fits(4, 5), primary_fittings: fits(1, 1, 2), secondary_fittings: fits(3) } as unknown as DoctrineType
    expect(doctrine_ships(doctrine)).toEqual([1, 2, 3, 4])
})

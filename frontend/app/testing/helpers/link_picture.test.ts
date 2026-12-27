// @vitest-environment node
import sharp from 'sharp'
import { describe, expect, test } from 'vitest'

import { draw_link_picture, fit_name, picture_files, ship_cells } from '@helpers/link_picture'

const files = picture_files('public')
/** Every letter is as wide as half its size. */
const measure = async (text: string, size: number) => text.length * size / 2

describe('the name on a link picture', () => {
    test('is as large as fits', async () => {
        expect(await fit_name('Market', [112, 80], 660, measure)).toEqual({ lines: ['MARKET'], size: 112 })
    })
    test('goes over up to three lines, then gets smaller', async () => {
        expect((await fit_name('Second Providence War', [112, 80], 660, measure)).lines).toEqual(['SECOND', 'PROVIDENCE', 'WAR'])
        expect((await fit_name('One Two Three Four Five Six', [200, 40], 300, measure)).size).toBe(40)
    })
    test('is cut when even the smallest is too long', async () => {
        const { lines } = await fit_name('Extraordinarily long words everywhere altogether', [40], 160, measure)
        expect(lines).toHaveLength(3)
        for (const line of lines) expect(line.length * 20).toBeLessThanOrEqual(160)
        expect(lines[0]).toMatch(/…$/)
    })
    test('never starts a line with a dash', async () => {
        const { lines } = await fit_name('Stormbringer - T6', [40], 300, measure)
        expect(lines).toEqual(['STORMBRINGER\u00a0-', 'T6'])
    })
})

test.each([[0, 0], [1, 1], [2, 2], [3, 3], [4, 4], [9, 4]])('%i ships fill %i cells', (ships, cells) => {
    expect(ship_cells(ships)).toHaveLength(cells)
})

test('a picture is a 1200 by 630 JPEG, whatever is in the name', async () => {
    const image = await sharp({ create: { width: 64, height: 64, channels: 3, background: 'red' } }).png().toBuffer()
    const drawn = await draw_link_picture({
        name: 'Tom & <b>Jerry</b>',
        line: 'When they fly & how',
        art: { kind: 'ships', images: [image, image, image] },
        corporation: { logo: image, tagline: '<PvP>' },
    }, files)
    expect(await sharp(drawn).metadata()).toMatchObject({ format: 'jpeg', width: 1200, height: 630 })
})

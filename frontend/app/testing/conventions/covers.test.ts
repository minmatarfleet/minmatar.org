// @vitest-environment node
// Every cover keeps Mim's three skies and stays dark enough for a title (#4048).
// The rule is drawn on Foundations › Covers; docs/design/guide-covers/README.md
// says how it is measured. cover_baseline.json lists the older covers that fail:
// it can only get shorter. Redraw a failing cover, don't add it.

import { readFileSync, readdirSync } from 'node:fs'
import { join } from 'node:path'
import sharp from 'sharp'
import { describe, expect, it } from 'vitest'

import { COVER_LIMITS, cover_problems, measure_cover } from '../../rust/foundations/cover_rule'
import { APP_ROOT } from './scan'

const IMAGES = join(APP_ROOT, 'public/images')
const BASELINE: string[] = JSON.parse(readFileSync(join(APP_ROOT, 'testing/conventions/cover_baseline.json'), 'utf8'))
/** Lower it whenever a cover leaves the list. */
const BASELINE_MAX = 19

const PICTURE = /\.(jpe?g|png|webp|avif)$/
const files = (dir: string, wanted: (name: string) => boolean) =>
    readdirSync(join(IMAGES, dir)).filter((name) => PICTURE.test(name) && wanted(name)).map((name) => join(dir, name))

async function problems(path: string): Promise<string[]> {
    const pixels = await sharp(path)
        .flatten({ background: '#000' })
        .resize(200, 200, { fit: 'inside' })
        .toColourspace('srgb')
        .raw()
        .toBuffer()
    return cover_problems(measure_cover(pixels))
}

const pixel = (...rgb: number[]) => measure_cover(Uint8Array.from(rgb))

describe('the cover rule', () => {
    it('measures color, brightness and the color outside the skies', () => {
        expect(pixel(255, 0, 0)).toEqual({ color: 1, brightness: 1, outside_skies: 0 })
        expect(pixel(0, 255, 0)).toEqual({ color: 1, brightness: 1, outside_skies: 1 })
        expect(pixel(51, 51, 51)).toEqual({ color: 0, brightness: 0.2, outside_skies: 0 })
        expect(pixel(255, 0, 0, 0, 0, 0).color).toBe(0.5)
    })

    it('knows the three skies by hue, both sides of red included', () => {
        for (const sky of [[100, 20, 10], [100, 10, 20], [100, 75, 20], [20, 60, 100]]) expect(pixel(...sky).outside_skies, String(sky)).toBe(0)
        for (const other of [[20, 100, 20], [80, 20, 100], [100, 20, 80]]) expect(pixel(...other).outside_skies, String(other)).toBeGreaterThan(0)
    })

    it('passes a cover at the limits and names what goes over', () => {
        expect(cover_problems(COVER_LIMITS)).toEqual([])
        expect(cover_problems({ ...COVER_LIMITS, brightness: 0.6 })).toEqual(['brightness 60.0%, at most 48.0%'])
    })

    it('fails the two pictures the library shows as wrong', async () => {
        for (const name of ['dont-new-sky', 'dont-bright'])
            expect(await problems(join(APP_ROOT, `rust/public/covers/${name}.webp`)), name).not.toEqual([])
    })
})

describe('covers', () => {
    it('follow the rule, or are on the list of older ones', async () => {
        // The -990 file is the same picture cropped for narrow screens.
        const covers = [
            ...files('.', (name) => name.includes('-cover') && !/-990y?\./.test(name)),
            ...files('guides/covers', () => true),
        ]
        const measured = await Promise.all(covers.map(async (cover) => ({ cover, found: await problems(join(IMAGES, cover)) })))
        const failing = measured.filter(({ found }) => found.length)

        const added = failing.filter(({ cover }) => !BASELINE.includes(cover)).map(({ cover, found }) => `${cover}: ${found.join('; ')}`)
        expect(added, `Covers outside the rule (Foundations › Covers). Redraw them:\n${added.join('\n')}`).toEqual([])

        const fixed = BASELINE.filter((cover) => !failing.some((entry) => entry.cover === cover))
        expect(fixed, 'These pass now or are gone: take them off cover_baseline.json and lower BASELINE_MAX').toEqual([])
        expect(BASELINE.length).toBeLessThanOrEqual(BASELINE_MAX)
    }, 60_000)
})

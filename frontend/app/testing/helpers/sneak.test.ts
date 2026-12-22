import { existsSync, readdirSync } from 'node:fs'
import { resolve } from 'node:path'
import { describe, expect, test } from 'vitest'
import { sneak_picture, type SneakPose } from '@helpers/sneak'

const DIR = resolve(__dirname, '../../public/images/sneak')
const poses = readdirSync(DIR).map((file) => file.replace('.webp', '')) as SneakPose[]

describe('sneak_picture', () => {
    test.each(poses)('%s has a file, a width and an empty alt', (pose) => {
        const picture = sneak_picture(pose)
        expect(existsSync(resolve(__dirname, `../../public${picture.src}`))).toBe(true)
        expect(picture.width).toBeGreaterThan(100)
        expect(picture.height).toBe(224)
        expect(picture.alt).toBe('')
    })
})

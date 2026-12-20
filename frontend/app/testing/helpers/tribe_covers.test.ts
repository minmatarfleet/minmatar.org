import { existsSync } from 'node:fs'
import { join } from 'node:path'
import { describe, expect, it } from 'vitest'

import {
    TRIBES_COVER_FALLBACK,
    TRIBE_GROUP_COVERS,
    tribe_group_cover,
} from '@helpers/tribe_covers'

describe('tribe group covers', () => {
    it('gives Recon, Diplomacy and Structures their own backdrops', () => {
        // Production group ids of the Support tribe's groups.
        const covers = [21, 22, 23].map(tribe_group_cover)
        expect(covers).toEqual([
            '/images/recon-cover.webp',
            '/images/diplomacy-cover.webp',
            '/images/structures-cover.webp',
        ])
        expect(covers).not.toContain(TRIBES_COVER_FALLBACK)
        const others = Object.entries(TRIBE_GROUP_COVERS)
            .filter(([id]) => ![21, 22, 23].includes(Number(id)))
            .map(([, cover]) => cover)
        for (const cover of covers)
            expect(others, cover).not.toContain(cover)
    })

    it('points every cover at a file in public/', () => {
        for (const cover of Object.values(TRIBE_GROUP_COVERS))
            expect(existsSync(join(process.cwd(), 'public', cover)), cover).toBe(true)
    })
})

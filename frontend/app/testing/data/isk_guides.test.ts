// @vitest-environment node
import { describe, expect, test } from 'vitest'

import { get_isk_guide, isk_guides, ISK_HUB_SLUG, type IskSectionRef } from '@/data/isk-guides'
import { fw_sections, fw_hero, fw_ships } from '@/data/isk-guides/faction-warfare'
import { abyss_sections, abyss_safety } from '@/data/isk-guides/abyss'
import { industry_sections, type_blueprint, type_icon, type_render, HURRICANE } from '@/data/isk-guides/industry'
import { guides } from '@/data/guides'

const ids = (sections: IskSectionRef[]) => sections.map((section) => section.id)

describe('ISK Generation guides', () => {
    test('every guide card resolves and is registered under the hub', () => {
        expect(isk_guides.map((guide) => guide.slug)).toEqual(['faction-warfare', 'abyss', 'industry'])
        for (const guide of isk_guides)
            expect(get_isk_guide(guide.slug)).toBe(guide)
        expect(get_isk_guide('missions')).toBeUndefined()

        const registered = guides.map((guide) => guide.slug)
        expect(registered).toContain(ISK_HUB_SLUG)
        for (const guide of isk_guides)
            expect(registered).toContain(`${guide.slug}-isk-guide`)
    })

    test('section ids are unique and lowercase on every guide', () => {
        for (const sections of [fw_sections, abyss_sections, industry_sections]) {
            expect(new Set(ids(sections)).size).toBe(sections.length)
            for (const id of ids(sections))
                expect(id).toMatch(/^[a-z]+$/)
        }
    })

    test('the guides carry their hero and ships', () => {
        expect(fw_hero).toBeTruthy()
        expect(fw_ships).toBeTruthy()
    })

    test('Abyss safety: no filaments in 1.0 or 0.9, higher tiers only in lower security', () => {
        const grid = abyss_safety.grid
        const row = (sec: string) => grid.find((entry) => entry.sec === sec)!.cells
        expect(row('1.0').every((cell) => cell === 'no')).toBe(true)
        expect(row('0.9').every((cell) => cell === 'no')).toBe(true)
        expect(row('0.8')[3]).toBe('ok')
        expect(row('0.8')[4]).toBe('sus')
        expect(row('0.5')[6]).toBe('ok')
    })

    test('Industry image helpers point at the EVE image server', () => {
        expect(type_icon(HURRICANE)).toContain(`/types/${HURRICANE}/icon`)
        expect(type_render(HURRICANE)).toContain(`/types/${HURRICANE}/render`)
        expect(type_blueprint(HURRICANE + 1)).toContain(`/types/${HURRICANE + 1}/`)
    })
})

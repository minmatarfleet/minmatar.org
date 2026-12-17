/**
 * The capital guides find the tribe a capital group sits in now: the groups
 * moved from Capitals to Combat keeping their ids
 * (docs/tribes/moving-groups.md).
 */
import { beforeEach, describe, expect, it, vi } from 'vitest'

const api = vi.hoisted(() => ({
    get_tribes: vi.fn(),
    get_tribe_groups: vi.fn(),
    get_tribe: vi.fn(),
    get_tribe_group: vi.fn(),
}))

vi.mock('@helpers/api.minmatar.org/tribes', () => api)
vi.mock('@helpers/api.minmatar.org/ships', () => ({ get_fittings: vi.fn(async () => []) }))

import { load_capital_guide_runtime } from '@/data/capital-guide/runtime'
import { capitals_tribe_path } from '@/data/capital-guide/tribes'

const options = {
    group_id: 1,
    tribe_name_fallback: 'Capitals',
    group_name_fallback: 'Dreads',
    subject_phrase: 'dreads',
    teach_topic: 'dreads',
    translate_path: (path: string) => path,
}

beforeEach(() => {
    vi.clearAllMocks()
    api.get_tribes.mockResolvedValue([{ id: 1 }, { id: 5 }])
    api.get_tribe_groups.mockImplementation(async (id: number) => (id === 5 ? [{ id: 1 }] : []))
    api.get_tribe.mockResolvedValue({ id: 5, name: 'Combat', slug: 'combat', chief: null })
    api.get_tribe_group.mockResolvedValue({ id: 1, name: 'Dreads', chief: null })
})

describe('load_capital_guide_runtime', () => {
    it('links the tribe the capital group lives in now', async () => {
        const runtime = await load_capital_guide_runtime(options)

        expect(api.get_tribe).toHaveBeenCalledWith(5)
        expect(api.get_tribe_group).toHaveBeenCalledWith(5, 1)
        const copy = runtime.tribe.join(' ')
        expect(copy).toContain('/alliance/tribes/?tribe=combat')
        expect(copy).toContain('/alliance/tribes/5/1/')
    })

    it('falls back to the Capitals tribe when no tribe holds the group', async () => {
        api.get_tribes.mockResolvedValue([])
        api.get_tribe.mockRejectedValue(new Error('down'))

        const runtime = await load_capital_guide_runtime(options)

        expect(api.get_tribe_group).toHaveBeenCalledWith(1, 1)
        expect(runtime.tribe.join(' ')).toContain('/alliance/tribes/?tribe=capitals')
    })

    it('uses a tribe id it is given', async () => {
        await load_capital_guide_runtime({ ...options, tribe_id: 7 })
        expect(api.get_tribes).not.toHaveBeenCalled()
        expect(api.get_tribe).toHaveBeenCalledWith(7)
    })
})

describe('capitals_tribe_path', () => {
    it('filters the tribes list to the slug', () => {
        expect(capitals_tribe_path('combat')).toBe('/alliance/tribes/?tribe=combat')
        expect(capitals_tribe_path()).toBe('/alliance/tribes/?tribe=capitals')
    })
})

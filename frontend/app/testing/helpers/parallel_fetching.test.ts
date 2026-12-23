// @vitest-environment node
import { beforeEach, expect, test, vi } from 'vitest'

const api = vi.hoisted(() => ({
    get_character_by_id: vi.fn(),
    get_character_skillsets: vi.fn(),
}))

vi.mock('@helpers/api.minmatar.org/characters', async (original) => ({
    ...(await original<typeof import('@helpers/api.minmatar.org/characters')>()),
    get_character_by_id: api.get_character_by_id,
    get_character_skillsets: api.get_character_skillsets,
}))

import { get_skillsets } from '@helpers/fetching/characters'

function deferred<T>() {
    let resolve!: (value: T) => void
    const promise = new Promise<T>((res) => { resolve = res })
    return { promise, resolve }
}

beforeEach(() => {
    for (const fn of Object.values(api)) fn.mockReset()
    vi.spyOn(console, 'log').mockImplementation(() => {})
})

test('get_skillsets asks for the character and its skillsets together', async () => {
    const character = deferred<unknown>()
    api.get_character_by_id.mockReturnValue(character.promise)
    api.get_character_skillsets.mockResolvedValue([{ name: 'Rifter', progress: 1, missing_skills: [] }])

    const result = get_skillsets('token', 5)
    await new Promise((r) => setTimeout(r, 0))
    expect(api.get_character_skillsets).toHaveBeenCalledTimes(1)

    character.resolve({ character_id: 5, character_name: 'Pilot' })
    expect(await result).toMatchObject({ character_id: 5, character_name: 'Pilot', skillsets: [{ name: 'Rifter' }] })
})

test('get_skillsets throws the character error first when both fail, as before', async () => {
    api.get_character_by_id.mockRejectedValue(new Error('character failed'))
    api.get_character_skillsets.mockRejectedValue(new Error('skillsets failed'))

    await expect(get_skillsets('token', 5)).rejects.toThrow('character failed')
})

test('get_skillsets throws the skillsets error when only that fails', async () => {
    api.get_character_by_id.mockResolvedValue({ character_id: 5, character_name: 'Pilot' })
    api.get_character_skillsets.mockRejectedValue(new Error('skillsets failed'))

    await expect(get_skillsets('token', 5)).rejects.toThrow('skillsets failed')
})

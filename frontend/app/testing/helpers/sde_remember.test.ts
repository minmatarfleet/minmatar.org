import { describe, expect, test, vi } from 'vitest'

import { remember } from '@helpers/sde/remember'

describe('remember', () => {
    test('asks for each key once', async () => {
        const lookup = vi.fn(async (key: number) => key * 2)
        const ask = remember(lookup)

        expect([await ask(2), await ask(2), await ask(3)]).toEqual([4, 4, 6])
        expect(lookup.mock.calls).toEqual([[2], [3]])
    })

    test('keeps "not found" too', async () => {
        const lookup = vi.fn(async (_name: string) => null)
        const ask = remember(lookup)

        expect([await ask('Nope'), await ask('Nope')]).toEqual([null, null])
        expect(lookup).toHaveBeenCalledTimes(1)
    })

    test('hands out copies, so a caller that changes one changes nothing else', async () => {
        const ask = remember(async (_id: number) => ({ slots: ['high'] }))

        const first = await ask(1)
        first.slots.push('low')

        expect(await ask(1)).toEqual({ slots: ['high'] })
    })

    test('asks again after a lookup that threw', async () => {
        const lookup = vi.fn(async (_id: number) => 'ok')
        lookup.mockRejectedValueOnce(new Error('busy'))
        const ask = remember(lookup)

        await expect(ask(1)).rejects.toThrow('busy')
        expect(await ask(1)).toBe('ok')
    })

    test('drops the oldest answer when full', async () => {
        const lookup = vi.fn(async (key: number) => key)
        const ask = remember(lookup, 2)

        for (const key of [1, 2, 3, 3, 2, 1]) await ask(key)

        expect(lookup.mock.calls.map(([key]) => key)).toEqual([1, 2, 3, 1])
    })
})

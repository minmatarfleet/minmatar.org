// @vitest-environment node
import { beforeEach, describe, expect, test, vi } from 'vitest'

const api = vi.hoisted(() => ({
    get_config_log: vi.fn(),
    get_group_config: vi.fn(),
    get_group_ranks: vi.fn(),
    get_group_requirements: vi.fn(),
    get_tribe_group: vi.fn(),
    set_group_grant: vi.fn(),
    set_group_lock: vi.fn(),
    update_group_about: vi.fn(),
    update_group_rules: vi.fn(),
}))
vi.mock('@helpers/api.minmatar.org/tribes', async (original) => ({
    ...(await original<typeof import('@helpers/api.minmatar.org/tribes')>()),
    ...api,
}))

import { TribeStructureError } from '@helpers/api.minmatar.org/tribes'
import { config_section } from '@helpers/fetching/tribe_group_config_section'

const t = (key: string) => key === 'tribes.settings.error' ? 'Failed: {error}' : key
const get = () => new Request('https://site.test/x')
const post = (fields: [string, string][]) => {
    const body = new URLSearchParams(fields)
    return new Request('https://site.test/x', {
        method: 'POST', body, headers: { 'content-type': 'application/x-www-form-urlencoded' },
    })
}
const run = (name: any, request: Request, can_configure = true) =>
    config_section('tok', name, 2, 4, request, can_configure, t)

beforeEach(() => {
    Object.values(api).forEach((fn) => fn.mockReset())
    api.get_tribe_group.mockResolvedValue({ id: 4, can_manage: true })
})

describe('who may see a section', () => {
    test('only configurers see anything but About, and nothing is fetched for the rest', async () => {
        const result = await run('rules', get(), false)

        expect(result.forbidden).toBe(true)
        expect(api.get_tribe_group).not.toHaveBeenCalled()
    })

    test('a viewer who cannot manage the group is forbidden', async () => {
        api.get_tribe_group.mockResolvedValue({ id: 4, can_manage: false })

        const result = await run('about', get(), false)

        expect(result).toMatchObject({ forbidden: true, group: null })
    })

    test('a failed read is returned as the error, not thrown', async () => {
        api.get_tribe_group.mockRejectedValue(new Error('down'))

        expect((await run('log', get())).error).toEqual(new Error('down'))
    })
})

describe('reads', () => {
    test('rules and grants load the config', async () => {
        api.get_group_config.mockResolvedValue({ grants: [] })

        expect((await run('rules', get())).config).toEqual({ grants: [] })
        expect((await run('grants', get())).config).toEqual({ grants: [] })
    })

    test('locks load requirements and ranks, the log loads the newest 25 for the group', async () => {
        api.get_group_requirements.mockResolvedValue({ requirements: [] })
        api.get_group_ranks.mockResolvedValue({ ranks: [] })
        api.get_config_log.mockResolvedValue({ entries: [] })

        const locks = await run('locks', get())
        const log = await run('log', get())

        expect([locks.requirements, locks.ranks]).toEqual([{ requirements: [] }, { ranks: [] }])
        expect(log.log).toEqual({ entries: [] })
        expect(api.get_config_log).toHaveBeenCalledWith('tok', { group_id: 4, limit: 25 })
    })
})

describe('saving', () => {
    test('about saves both texts and reloads the group', async () => {
        api.get_tribe_group.mockResolvedValueOnce({ id: 4, can_manage: true })
        api.get_tribe_group.mockResolvedValueOnce({ id: 4, can_manage: true, description: 'new' })

        const result = await run('about', post([['description', 'new'], ['content', 'body']]), false)

        expect(api.update_group_about).toHaveBeenCalledWith('tok', 4, { description: 'new', content: 'body' })
        expect(result.status).toEqual({ kind: 'success', message: 'tribes.settings.saved' })
        expect(result.group).toMatchObject({ description: 'new' })
    })

    test('rules save the ticked switches', async () => {
        api.get_group_config.mockResolvedValue({})

        const result = await run('rules', post([['fleets_enabled', 'on'], ['required_token_type', 'Fleet']]))

        expect(api.update_group_rules).toHaveBeenCalledWith('tok', 4, expect.objectContaining({
            fleets_enabled: true, events_enabled: false, required_token_type: 'Fleet',
        }))
        expect(result.status?.kind).toBe('success')
    })

    test('grants set only the ones that differ', async () => {
        api.get_group_config.mockResolvedValue({ grants: [
            { code: 'a', granted: true }, { code: 'b', granted: false }, { code: 'c', granted: false, available: false },
        ] })

        await run('grants', post([['grant', 'b'], ['grant', 'c']]))

        expect(api.set_group_grant.mock.calls).toEqual([['tok', 4, 'a', false], ['tok', 4, 'b', true]])
    })

    test('locks change requirements and ranks separately', async () => {
        api.get_group_requirements.mockResolvedValue({ requirements: [{ id: 1, locked: true }, { id: 2, locked: false }] })
        api.get_group_ranks.mockResolvedValue({ ranks: [{ id: 8, locked: false }] })

        await run('locks', post([['lock_requirements', '2'], ['lock_ranks', '8']]))

        expect(api.set_group_lock.mock.calls).toEqual([
            ['tok', 4, 'requirements', 1, false],
            ['tok', 4, 'requirements', 2, true],
            ['tok', 4, 'ranks', 8, true],
        ])
    })

    test('a locks form on a group that answers nothing changes nothing', async () => {
        api.get_group_requirements.mockResolvedValue(null)
        api.get_group_ranks.mockResolvedValue(null)

        const result = await run('locks', post([['lock_ranks', '8']]))

        expect(api.set_group_lock).not.toHaveBeenCalled()
        expect(result.status?.kind).toBe('success')
    })

    test('a refusal shows the API’s message and still loads the section', async () => {
        api.update_group_rules.mockRejectedValue(new TribeStructureError('Locked.'))
        api.get_group_config.mockResolvedValue({ grants: [] })

        const result = await run('rules', post([]))

        expect(result.status).toEqual({ kind: 'error', message: 'Failed: Locked.' })
        expect(result.config).toEqual({ grants: [] })
    })

    test('any other failure shows its message too', async () => {
        api.update_group_about.mockRejectedValue(new Error('boom'))

        const result = await run('about', post([]), false)

        expect(result.status).toEqual({ kind: 'error', message: 'Failed: boom' })
    })
})

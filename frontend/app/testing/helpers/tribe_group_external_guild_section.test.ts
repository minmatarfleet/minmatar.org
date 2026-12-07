// @vitest-environment node
import { beforeEach, expect, test, vi } from 'vitest'

const api = vi.hoisted(() => ({
    get_group_external_guild: vi.fn(),
    get_group_external_guild_options: vi.fn(),
    save_group_external_guild: vi.fn(),
}))

vi.mock('@helpers/api.minmatar.org/tribes', async (original) => ({
    ...(await original<typeof import('@helpers/api.minmatar.org/tribes')>()),
    ...api,
}))

import { external_guild_section } from '@helpers/fetching/tribe_group_external_guild_section'

const DATA = { binding: { guild_id: '9500001' }, guilds: [], can_edit: true }
const OPTIONS = { roles: [], channels: [] }

const run = (query: string, fields?: Record<string, string>) => {
    const request = fields
        ? new Request('http://localhost/partial', { method: 'POST', body: new URLSearchParams(fields) })
        : new Request('http://localhost/partial')
    return external_guild_section('token', 7, request, new URLSearchParams(query), (key) => key)
}

beforeEach(() => {
    for (const mock of Object.values(api)) mock.mockReset()
    api.get_group_external_guild.mockResolvedValue(DATA)
    api.get_group_external_guild_options.mockResolvedValue(OPTIONS)
})

test("the People Team's form loads the bound server's roles and channels", async () => {
    const section = await run('')

    expect(api.get_group_external_guild_options).toHaveBeenCalledWith('token', 7, '9500001')
    expect(section).toMatchObject({ data: DATA, options: OPTIONS, bad_request: false })
})

test('picking another server returns only its pickers', async () => {
    const section = await run('view=options&guild_id=42')

    expect(api.get_group_external_guild_options).toHaveBeenCalledWith('token', 7, '42')
    expect(section.pickers_only).toBe(true)
    expect(api.get_group_external_guild).not.toHaveBeenCalled()
})

test('saving sends the form, with an unticked box meaning off', async () => {
    api.save_group_external_guild.mockResolvedValue({ data: DATA, error: null })

    const section = await run('op=save', { guild_id: '9500001', member_role_id: '601', alert_channel_id: '' })

    expect(api.save_group_external_guild).toHaveBeenCalledWith('token', 7, {
        guild_id: '9500001', member_role_id: '601', alert_channel_id: null, is_active: false,
    })
    expect(section.status?.kind).toBe('success')
})

test("a refused save shows the API's reason", async () => {
    api.save_group_external_guild.mockResolvedValue({ data: null, error: 'Pick a text channel on Fishermen.' })

    const section = await run('op=save', { is_active: '1' })

    expect(section.status).toEqual({ kind: 'error', message: 'Pick a text channel on Fishermen.' })
    expect(section.data).toEqual(DATA)
})

test('an unknown op is a bad request, and a failed load is an error', async () => {
    expect((await run('op=drop', {})).bad_request).toBe(true)

    api.get_group_external_guild.mockRejectedValue(new Error('down'))
    expect((await run('')).error).toBeTruthy()
})

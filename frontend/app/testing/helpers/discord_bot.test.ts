import { describe, expect, it } from 'vitest'
import {
    discord_bot_ability_key,
    discord_bot_allow_query,
    discord_bot_flash,
    discord_bot_missing,
    discord_bot_permission_key,
    discord_bot_pick,
    discord_bot_pick_query,
    with_discord_bot_return,
} from '@helpers/discord_bot'
import { discord_server_groups, discord_server_lead, discord_server_works } from '@helpers/admin_discord'
import { ui } from '@i18n/ui'
import { discord_bot_access } from '../../rust/fixtures/features/corporations-and-tribes'
import { discord_corporation_server, discord_main_server } from '../../rust/fixtures/features/discord-servers'

const params = (query: string) => new URLSearchParams(query)

describe('the picks a connect link carries', () => {
    it('sends what was turned on', () => {
        expect(discord_bot_pick_query(discord_bot_pick(params('picked=1&allow=invite&allow=kick&server=42'))))
            .toBe('&allow=invite%2Ckick&server=42')
    })

    it('tells all off from an older link', () => {
        expect(discord_bot_pick_query(discord_bot_pick(params('picked=1')))).toBe('&allow=')
        expect(discord_bot_pick_query(discord_bot_pick(params('')))).toBe('')
    })

    it('drops anything that is no ability or server', () => {
        expect(discord_bot_pick(params('picked=1&allow=8&allow=kick%26x&server=abc'))).toEqual({ allow: '' })
    })

    it('adds one ability to what is on', () => {
        const access = discord_bot_access('corporation', ['view', 'invite', 'roles'])
        expect(discord_bot_allow_query(access, 'kick')).toBe('picked=1&allow=invite&allow=roles&allow=kick')
    })
})

describe('discord_bot_missing', () => {
    it('only says so when the role is known to lack it', () => {
        const access = discord_bot_access('corporation', ['view', 'invite'])
        expect(discord_bot_missing(access, 'post')).toBe(true)
        expect(discord_bot_missing(access, 'invite')).toBe(false)
        expect(discord_bot_missing({ ...access, known: false }, 'post')).toBe(false)
        expect(discord_bot_missing({ ...access, administrator: true }, 'post')).toBe(false)
    })
})

describe('the words', () => {
    it('has a line and a permission for every ability of every use', () => {
        for (const use of ['corporation', 'campaign_ally', 'campaign_ours', 'tribe', 'tribe_group'])
            for (const { key } of discord_bot_access(use, []).abilities) {
                expect(ui.en).toHaveProperty([discord_bot_ability_key(use, key)])
                expect(ui.en).toHaveProperty([discord_bot_permission_key(key)])
            }
    })

    it('reports the way back from Discord', () => {
        expect(discord_bot_flash(params('discord_bot=connected'))).toEqual({ kind: 'success', key: 'discord_bot.done' })
        expect(discord_bot_flash(params('discord_bot=connected'), false)).toEqual({ kind: 'success', key: 'discord_bot.updated' })
        expect(discord_bot_flash(params('discord_bot_error=denied'))).toEqual({ kind: 'error', key: 'discord_bot.cancelled' })
        expect(discord_bot_flash(params('discord_bot_error=exchange_failed'))).toEqual({ kind: 'error', key: 'discord_bot.error' })
        expect(discord_bot_flash(params(''))).toBeNull()
    })

    it('hands the result to the section that shows it', () => {
        expect(with_discord_bot_return('/p?slug=a', params('discord_bot_error=denied&tab=x'))).toBe('/p?slug=a&discord_bot_error=denied')
        expect(with_discord_bot_return('/p', params('tab=x'))).toBe('/p')
    })
})

describe('Admin › Discord servers', () => {
    it('lists what can do too much first', () => {
        const rows = [
            { id: '1', name: 'Fine', reason: '' },
            { id: '2', name: 'Main', reason: 'administrator' },
            { id: '3', name: 'New', reason: 'unknown' },
        ]
        expect(discord_server_groups(rows).map((group) => [group.title, group.servers.map((server) => server.name)])).toEqual([
            ['admin.discord_more', ['Main']],
            ['admin.discord_fine', ['Fine']],
            ['admin.discord_not_read', ['New']],
        ])
        expect(discord_server_groups([])).toEqual([])
    })

    it('says it works only when nothing is left to do', () => {
        const done = { ...discord_main_server, reason: '', lost_channels: [] }
        expect(discord_server_works(done)).toBe(true)
        expect(discord_server_works({ ...done, answered: false })).toBe(false)
        expect(discord_server_works({ ...done, lost_channels: [{ id: '1', name: 'a' }] })).toBe(false)
        expect(discord_server_works(discord_main_server)).toBe(false)
        expect(discord_server_lead(discord_corporation_server)).toBe('admin.discord_lead_more')
        expect(discord_server_lead(done)).toBe('admin.discord_lead_fine')
    })
})

import { afterEach, describe, expect, it, vi } from 'vitest'
import {
    DiscordMemberInviteError,
    get_corporation_discord_invites,
    refresh_corporation_discord_invites,
    send_corporation_discord_invites,
} from '@helpers/api.minmatar.org/corporations'

// The calls behind Settings › Discord server › Invite missing members (#3639).

function answer(status: number, body: unknown) {
    const fetch = vi.fn().mockResolvedValue(new Response(JSON.stringify(body), {
        status,
        headers: { 'Content-Type': 'application/json' },
    }))
    vi.stubGlobal('fetch', fetch)
    return fetch
}

afterEach(() => vi.unstubAllGlobals())

describe('get_corporation_discord_invites', () => {
    it('reads the list', async () => {
        const fetch = answer(200, { state: 'ready' })
        expect(await get_corporation_discord_invites('token', 98000001)).toEqual({ state: 'ready' })
        expect(String(fetch.mock.calls[0][0])).toContain('/corporations/98000001/discord/invites')
    })

    it('is null for a viewer who may not see it', async () => {
        answer(403, { detail: 'Not authorised' })
        expect(await get_corporation_discord_invites('token', 98000001)).toBeNull()
    })
})

describe('send_corporation_discord_invites', () => {
    it('returns who was sent', async () => {
        answer(200, { sent: [1], skipped: [], minutes: 1 })
        expect((await send_corporation_discord_invites('token', 98000001, [1], 'hi')).sent).toEqual([1])
    })

    it('throws the server\'s reason for a refused send', async () => {
        answer(400, { detail: 'too_many' })
        await expect(send_corporation_discord_invites('token', 98000001, [1], ''))
            .rejects.toEqual(new DiscordMemberInviteError('too_many'))
    })
})

describe('refresh_corporation_discord_invites', () => {
    it('says whether a read was queued', async () => {
        answer(200, { queued: false })
        expect(await refresh_corporation_discord_invites('token', 98000001)).toBe(false)
        answer(200, { queued: true })
        expect(await refresh_corporation_discord_invites('token', 98000001)).toBe(true)
    })

    it('leaves a disconnected bot for the next read to report', async () => {
        answer(400, { detail: 'not_connected' })
        expect(await refresh_corporation_discord_invites('token', 98000001)).toBe(true)
    })
})

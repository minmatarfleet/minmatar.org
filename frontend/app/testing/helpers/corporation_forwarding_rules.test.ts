// @vitest-environment node
import { beforeEach, expect, test, vi } from 'vitest'

const client = vi.hoisted(() => ({ api_response: vi.fn() }))
vi.mock('@helpers/api.minmatar.org/client', async (original) => ({
    ...(await original<typeof import('@helpers/api.minmatar.org/client')>()),
    api_response: client.api_response,
}))

import {
    FleetFollowError,
    get_corporation_forwarding_rules,
    remove_corporation_forwarding_rule,
    save_corporation_channel_pause,
    save_corporation_forwarding_rule,
} from '@helpers/api.minmatar.org/corporations'
import { exposure_reason_key, rule_error_key } from '@helpers/corporations/forwarding_rules_settings'

beforeEach(() => {
    client.api_response.mockReset()
    client.api_response.mockImplementation(async () => new Response(JSON.stringify({ bot_ready: true })))
})

test('each call goes to its own path and method, as the viewer', async () => {
    await get_corporation_forwarding_rules('token', 7)
    await save_corporation_forwarding_rule('token', 7, 'fleet_schedule', { channel_id: '1', own_fleets_only: false })
    await remove_corporation_forwarding_rule('token', 7, 'fleet_ping')
    await save_corporation_channel_pause('token', 7, { pause_exposed: true })

    const calls = client.api_response.mock.calls.map(([url, options]) => [
        options.method,
        url.split('/api/eveonline/corporations/')[1],
        options.token,
    ])
    expect(calls).toEqual([
        ['GET', 'corporations/7/discord/forwarding-rules', 'token'],
        ['PUT', 'corporations/7/discord/forwarding-rules/fleet_schedule', 'token'],
        ['DELETE', 'corporations/7/discord/forwarding-rules/fleet_ping', 'token'],
        ['PUT', 'corporations/7/discord/forwarding-rules', 'token'],
    ])
})

test("a refusal carries the backend's code, or the status without one", async () => {
    client.api_response.mockResolvedValueOnce(new Response(JSON.stringify({ detail: 'cant_post' }), { status: 400 }))
    await expect(get_corporation_forwarding_rules('token', 7)).rejects.toEqual(new FleetFollowError('cant_post'))

    client.api_response.mockResolvedValueOnce(new Response('gone', { status: 404 }))
    await expect(get_corporation_forwarding_rules('token', 7)).rejects.toEqual(new FleetFollowError('HTTP 404'))
})

test('codes and reasons have words, with a fallback for an unknown code', () => {
    expect(rule_error_key('not_eligible')).toBe('corporations.channel_posts.error_not_eligible')
    expect(rule_error_key('boom')).toBe('corporations.settings.error_save')
    expect(exposure_reason_key('not_alliance')).toBe('corporations.channel_posts.reason_not_alliance')
    expect(exposure_reason_key('not_linked')).toBe('corporations.channel_posts.reason_not_linked')
})

// @vitest-environment node
// (happy-dom drops the Cookie header from Request, and the partial reads auth_token from it.)
//
// The flash form's voice picker: the fleet form's default option, posted as
// voice_option_id and mirrored into the dialog's Alpine `voice`.
import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import * as jose from 'jose'

import Partial from '@/pages/partials/fleet_voice_select_component.astro'
import { clear_gates_cache } from '@helpers/gates'

const token = (is_superuser: boolean) => `auth_token=${new jose.UnsecuredJWT({ user_id: 1, username: 'pilot', is_superuser }).encode()}`
const AUTH = token(false)
const DISCORD = { id: 1, name: 'Discord', kind: 'discord', is_default: true, channels: [], default_channel_id: null }
const MUMBLE = { id: 2, name: 'Mumble', kind: 'mumble', is_default: false, channels: [], default_channel_id: null }

let voice_options: unknown[] | null = []
let permissions: string[] = ['fleets.add_evefleet']

beforeEach(() => {
    clear_gates_cache()
    voice_options = []
    permissions = ['fleets.add_evefleet']
    vi.spyOn(console, 'log').mockImplementation(() => {})
    vi.stubGlobal('fetch', vi.fn(async (input: string) => {
        const path = new URL(String(input).replace(/^"?DUMMY-VALUE"?/, 'http://api')).pathname
        const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status })
        if (path === '/api/users/me/gates')
            return json({ features: [], legacy: { permissions }, gate_source: 'legacy', led_corporations: [] })
        if (path === '/api/fleets/voice-options')
            return voice_options ? json(voice_options) : json({ detail: 'down' }, 502)
        return json({}, 404)
    }))
})

afterEach(() => {
    vi.unstubAllGlobals()
    vi.restoreAllMocks()
})

async function render(cookie = AUTH) {
    const container = await AstroContainer.create()
    const response = await container.renderToResponse(Partial, {
        request: new Request('http://localhost:4321/partials/fleet_voice_select_component/?id=flash-form-voice', { headers: { cookie } }),
    })
    return { response, html: await response.text() }
}

test('a choice shows the picker on the default option', async () => {
    voice_options = [MUMBLE, DISCORD]
    const { html } = await render()

    expect(html).toMatch(/<select[^>]*id="flash-form-voice"[^>]*name="voice_option_id"[^>]*x-model="voice"/)
    expect(html).toMatch(/<option value="1" selected[^>]*>\s*Discord/)
    expect(html).toMatch(/<option value="2"[^>]*>\s*Mumble/)
    expect(html).toContain(`x-init="voice = '1'"`)
})

test('one option posts it without a picker', async () => {
    voice_options = [MUMBLE]
    const { html } = await render()

    expect(html).not.toContain('<select')
    expect(html).toMatch(/<input type="hidden" name="voice_option_id" value="2"/)
})

test('no options, or the API down, leave the voice to the API', async () => {
    voice_options = null
    const { response, html } = await render()

    expect(response.status).toBe(200)
    expect(html).not.toContain('voice_option_id')
})

test('a pilot who cannot create fleets is refused', async () => {
    permissions = []
    voice_options = [MUMBLE, DISCORD]
    const { response } = await render(token(false))

    expect(response.status).toBe(403)
})

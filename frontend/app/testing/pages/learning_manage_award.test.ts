// @vitest-environment node
// (happy-dom drops the Cookie header from Request, and the partial reads auth_token from it.)
//
// #3458 OPS-11: "Award by hand" asked for a site username nobody can see, and
// Revoke was a second submit with no confirmation.
import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { beforeEach, expect, test, vi } from 'vitest'
import * as jose from 'jose'

const api = vi.hoisted(() => ({ award: vi.fn() }))
vi.mock('@helpers/api.minmatar.org/learning_manage', async (original) => ({
    ...(await original<typeof import('@helpers/api.minmatar.org/learning_manage')>()),
    change_manage_award: api.award,
    get_manage_certificates: async () => [{ slug: 'basics', title: 'Basics', award_count: 0, sort_order: 1 }],
    get_manage_guides: async () => [],
}))
vi.mock('@helpers/gates', async (original) => ({
    ...(await original<typeof import('@helpers/gates')>()),
    get_gates: async () => ({}),
    can: () => true,
}))

import CertificatesPartial from '@/pages/partials/learning_manage_certificates_component.astro'

const AUTH_TOKEN = new jose.UnsecuredJWT({ user_id: 1, username: 'author' }).encode()
const URL = 'http://localhost:4321/partials/learning_manage_certificates_component/?part=award'

async function render(fields?: Record<string, string>) {
    const container = await AstroContainer.create()
    const response = await container.renderToResponse(CertificatesPartial, {
        request: new Request(URL, {
            method: fields ? 'POST' : 'GET',
            body: fields ? new URLSearchParams(fields) : undefined,
            headers: { cookie: `auth_token=${AUTH_TOKEN}`, 'content-type': 'application/x-www-form-urlencoded' },
        }),
    })
    return response.text()
}

beforeEach(() => {
    api.award.mockReset().mockResolvedValue({})
})

test('the award form asks for a character name', async () => {
    const html = await render()

    expect(html).toContain('name="character_name"')
    expect(html).not.toContain('name="username"')
})

test('revoking a certificate asks for confirmation first', async () => {
    const html = await render()

    expect(html).toContain('Revoke this certificate?')
    expect(html).not.toMatch(/<button[^>]*type="submit"[^>]*value="revoke"/)
})

test('an award is sent by character name', async () => {
    await render({ character_name: 'Teysha Alt', certificate_slug: 'basics', reason: 'In person', action: 'award' })

    expect(api.award).toHaveBeenCalledWith(AUTH_TOKEN, false, {
        character_name: 'Teysha Alt',
        certificate_slug: 'basics',
        reason: 'In person',
    })
})

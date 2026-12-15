// The character modal shows any EVE character's in-game bio, which that
// player writes: it must render its formatting but never its script.
import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { expect, test, vi } from 'vitest'

vi.mock('@helpers/request_user', () => ({
    get_request_user: () => ({ auth_token: null, user: null }),
}))
vi.mock('@helpers/gates', async (original) => ({
    ...(await original<typeof import('@helpers/gates')>()),
    get_gates: async () => ({ features: [], legacy: { permissions: [] }, gate_source: 'features', led_corporations: [] }),
}))
vi.mock('@helpers/api.eveonline/characters', async (original) => ({
    ...(await original<typeof import('@helpers/api.eveonline/characters')>()),
    get_character_by_id: vi.fn(async () => ({
        name: 'Bio Writer',
        race_id: 2,
        birthday: '2015-01-01T00:00:00Z',
        corporation_id: 1000001,
        alliance_id: null,
        security_status: 0,
        description: String.raw`<font color="#ff00ff00">Fly safe</font> ${'\\'}u003cimg src=x onerror=alert(document.domain)${'\\'}u003e <a href="javascript:alert(1)">click</a>`,
    })),
    get_corporation_history: vi.fn(async () => []),
}))

vi.mock('@helpers/api.eveonline/corporations', async (original) => ({
    ...(await original<typeof import('@helpers/api.eveonline/corporations')>()),
    get_corporation_by_id: vi.fn(async () => ({ name: 'Corp', ticker: 'CORP', alliance_id: null })),
}))
vi.mock('@helpers/api.eveonline/universe', async (original) => ({
    ...(await original<typeof import('@helpers/api.eveonline/universe')>()),
    get_names_and_categories_by_ids: vi.fn(async () => []),
}))

import CharacterModal from '../../src/pages/partials/character_modal_component.astro'

test('a bio renders its colour but none of its script', async () => {
    const container = await AstroContainer.create()
    const html = await container.renderToString(CharacterModal, {
        request: new Request('http://localhost/partials/character_modal_component/?character_id=123'),
    })

    expect(html).toContain('Fly safe')
    expect(html).toContain('color:#00ff00')
    expect(html).not.toContain('onerror')
    expect(html).not.toContain('javascript:')
})

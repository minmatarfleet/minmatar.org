// @vitest-environment node
// (happy-dom drops the Cookie header from Request, and the partial reads auth_token from it.)
//
// The Tasks Neocom badge shows how many open tasks the pilot has, not only
// the ones that need them: yellow when one needs them, quiet when only
// suggestions are open.
import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { beforeEach, expect, test, vi } from 'vitest'
import * as jose from 'jose'

const get_my_task_count = vi.fn()
vi.mock('@helpers/api.minmatar.org/tasks', () => ({
    get_my_task_count: (...args: unknown[]) => get_my_task_count(...args),
}))

import Partial from '@/pages/partials/tasks_neocom_badge_component.astro'

const AUTH = `auth_token=${new jose.UnsecuredJWT({ user_id: 5, username: 'pilot' }).encode()}`

async function render(cookie = AUTH) {
    const container = await AstroContainer.create()
    const response = await container.renderToResponse(Partial, {
        request: new Request('http://localhost/partials/tasks_neocom_badge_component/', { headers: { cookie } }),
    })
    return response.text()
}

function badge(html: string): string | undefined {
    return html.match(/<span[^>]*neocom-badge[^-][^>]*>[^<]*<\/span>/)?.[0]
}

beforeEach(() => {
    get_my_task_count.mockReset()
    vi.spyOn(console, 'log').mockImplementation(() => {})
})

test('a lone open suggestion shows a quiet 1', async () => {
    get_my_task_count.mockResolvedValue({ needs_you: 0, open: 1 })

    const shown = badge(await render())

    expect(shown).toBeDefined()
    expect(shown).toContain('>1</span>')
    expect(shown).toContain('neocom-badge--quiet')
    expect(shown).toContain('aria-label="1 open, nothing needs you"')
})

test('the count is every open task, yellow when one needs the pilot', async () => {
    get_my_task_count.mockResolvedValue({ needs_you: 2, open: 5 })

    const shown = badge(await render())

    expect(shown).toContain('>5</span>')
    expect(shown).not.toContain('neocom-badge--quiet')
    expect(shown).toContain('aria-label="2 need you"')
})

test('several suggestions and nothing that needs the pilot', async () => {
    get_my_task_count.mockResolvedValue({ needs_you: 0, open: 3 })

    expect(badge(await render())).toContain('aria-label="3 open, none need you"')
})

test('over 99 shows 99+', async () => {
    get_my_task_count.mockResolvedValue({ needs_you: 120, open: 140 })

    expect(badge(await render())).toContain('>99+</span>')
})

test('no badge when nothing is open, the count fails, or the pilot is signed out', async () => {
    get_my_task_count.mockResolvedValue({ needs_you: 0, open: 0 })
    expect(badge(await render())).toBeUndefined()

    get_my_task_count.mockRejectedValue(new Error('down'))
    expect(badge(await render())).toBeUndefined()

    get_my_task_count.mockReset()
    expect(badge(await render(''))).toBeUndefined()
    expect(get_my_task_count).not.toHaveBeenCalled()
})

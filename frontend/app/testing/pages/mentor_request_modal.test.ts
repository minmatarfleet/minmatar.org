// @vitest-environment node
// (happy-dom drops the Cookie header from Request, and the partial reads auth_token from it.)
//
// #3458 OPS-4: the Send button closed the modal before htmx had the answer, so
// a refused request showed behind it and the pilot's note was lost.
import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { beforeEach, expect, test, vi } from 'vitest'
import * as jose from 'jose'

const api = vi.hoisted(() => ({ create: vi.fn(), home: vi.fn() }))
vi.mock('@helpers/api.minmatar.org/mentors', async (original) => ({
    ...(await original<typeof import('@helpers/api.minmatar.org/mentors')>()),
    create_mentor_request: api.create,
    get_mentors_home: api.home,
}))

import RequestModal from '@/pages/partials/mentor_request_modal_component.astro'

const AUTH_TOKEN = new jose.UnsecuredJWT({ user_id: 2, username: 'pilot' }).encode()
const URL = 'http://localhost:4321/partials/mentor_request_modal_component/?mentor_id=7&class_id=1'

const HOME = {
    can_request: true,
    availability: { weekday_brackets: [], weekend_brackets: [], days: [] },
    classes: [],
    past_count: 0,
    mentors: [{
        mentor_id: 7,
        person: { user_id: 3, name: 'Orion', character_id: 93672441 },
        answer_text: 'Within a day',
        classes: [{ id: 1, slug: 'multi-boxing', title: 'Multi-boxing', minutes: 60, where: 'voice' }],
    }],
}

async function render(method: 'GET' | 'POST') {
    const container = await AstroContainer.create()
    const response = await container.renderToResponse(RequestModal, {
        request: new Request(URL, {
            method,
            body: method === 'POST' ? new URLSearchParams({ class_id: '1', note: 'Evenings please', weekday_brackets: 'EUTZ' }) : undefined,
            headers: { cookie: `auth_token=${AUTH_TOKEN}`, 'content-type': 'application/x-www-form-urlencoded' },
        }),
    })
    return { headers: response.headers, html: await response.text() }
}

beforeEach(() => {
    api.create.mockReset()
    api.home.mockReset().mockResolvedValue(HOME)
})

test('the send button does not close the mentor request modal', async () => {
    const { html } = await render('GET')

    expect(html).toContain('id="mentor-request-result"')
    expect(html).toContain('hx-target="#mentor-request-result"')
    expect(html).not.toContain('modal-action="accept"')
})

test('a refused mentor request shows its error inside the modal', async () => {
    api.create.mockRejectedValue(new Error('Pick at least one timezone.'))

    const { headers, html } = await render('POST')

    expect(html).toContain('Pick at least one timezone.')
    expect(html).toContain('role="alert"')
    // The form (and the note typed into it) stays: only the result slot swaps.
    expect(headers.get('HX-Retarget')).toBeNull()
    expect(headers.get('HX-Trigger')).toBeNull()
})

test('a sent mentor request closes the modal, says so in a toast and refreshes the page', async () => {
    api.create.mockResolvedValue({ mentor: { name: 'Orion' } })

    const { headers, html } = await render('POST')

    expect(api.create).toHaveBeenCalledWith(AUTH_TOKEN, expect.objectContaining({ mentor_id: 7, class_id: 1, note: 'Evenings please' }))
    expect(headers.get('HX-Retarget')).toBe('#mentor-request-form')
    expect(headers.get('HX-Reswap')).toBe('outerHTML')
    const events = JSON.parse(headers.get('HX-Trigger') ?? '{}')
    expect(events['mentors-changed']).toBe(true)
    expect(events['toast:show']).toEqual({ text: 'Orion has your request', link: { label: 'Your classes', href: '/learning/mentors/' } })
    expect(html).toContain('close_modal()')
})

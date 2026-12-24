// @vitest-environment node
/** Corporation applications > Links: the page, the list it reads again, and making a link (#3838). */
import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import * as jose from 'jose'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { named_link, quiz_links } from '../../rust/fixtures/features/quiz_links'

const api = vi.hoisted(() => ({
    get_named_links: vi.fn(),
    make_named_link: vi.fn(),
    rename_named_link: vi.fn(),
}))
const gates = vi.hoisted(() => ({ allowed: true }))

vi.mock('@helpers/api.minmatar.org/recruitment', () => api)
vi.mock('@helpers/gates', async (original) => ({
    ...(await original<object>()),
    get_gates: vi.fn(async () => ({})),
    can: vi.fn(() => gates.allowed),
}))

import List from '@/pages/partials/quiz_links_component.astro'
import Make from '@/pages/partials/quiz_link_make_component.astro'

const token = new jose.UnsecuredJWT({ user_id: 1, username: 'mira' }).setIssuedAt().setExpirationTime('1h').encode()

async function load(page: any, url: string, form?: Record<string, string>) {
    const container = await AstroContainer.create()
    return container.renderToResponse(page, {
        partial: true,
        request: new Request(`http://localhost${url}`, {
            method: form ? 'POST' : 'GET',
            headers: { cookie: `auth_token=${token}` },
            body: form ? new URLSearchParams(form) : undefined,
        }),
    })
}

const list = (form?: Record<string, string>) => load(List, '/partials/quiz_links_component/', form)
const make = (form: Record<string, string>) => load(Make, '/partials/quiz_link_make_component/', form)

beforeEach(() => {
    vi.clearAllMocks()
    gates.allowed = true
    api.get_named_links.mockResolvedValue(quiz_links)
})

describe('the list of quiz links', () => {
    it('shows each link and what came of it', async () => {
        const html = await (await list()).text()
        expect(html).toContain('60 opened, 8 applied')
        expect(html).toContain('45 finished the quiz and matched with')
        expect(html).toContain('Soltech Armada')
        expect(html).toContain('value="my.minmatar.org/go/k7m2xq/quiz"')
        // Copied whole, so Discord and Reddit make it a link.
        expect(html).toContain('>https://my.minmatar.org/go/k7m2xq/quiz</textarea>')
        // From the list too, a pilot is told that the link is tracked.
        expect(html).toMatch(/r4hw9t\/quiz\s+The link shows us what you did with it\.<\/textarea>/)
        expect(html).toContain('Nobody has opened it yet.')
        expect(html).toContain('Nobody has finished the quiz yet.')
        expect(html).toContain('22 finished the quiz<')
    })

    it('renames a link and shows it open', async () => {
        api.rename_named_link.mockResolvedValue({})
        const html = await (await list({ code: 'p8vn3d', name: ' Flyer ' })).text()
        expect(api.rename_named_link).toHaveBeenCalledWith(token, 'p8vn3d', 'Flyer')
        expect(html.match(/open: true, renaming: false/g)).toHaveLength(1)
    })

    it('keeps what was typed when a rename is refused', async () => {
        api.rename_named_link.mockRejectedValue(new Error('Use 100 characters or fewer'))
        const html = await (await list({ code: 'p8vn3d', name: 'Too long' })).text()
        expect(html).toContain('open: true, renaming: true')
        expect(html).toContain('value="Too long"')
        expect(html).toContain('Use 100 characters or fewer')
    })

    it('tries again when the links could not be read', async () => {
        api.get_named_links.mockRejectedValue(new Error('down'))
        expect(await (await list()).text()).toContain('/partials/quiz_links_component/?delay=')
    })

    it('is only for pilots who see applications', async () => {
        gates.allowed = false
        expect((await list()).status).toBe(403)
        expect((await make({ place: 'eve', name: 'x' })).status).toBe(403)
        expect(api.make_named_link).not.toHaveBeenCalled()
    })
})

describe('making a quiz link', () => {
    it('shows the link to copy and tells the list', async () => {
        api.make_named_link.mockResolvedValue(named_link({ name: 'r/eve, Dec 24', place: 'eve' }))
        const response = await make({ place: 'eve', name: 'r/eve, Dec 24' })
        expect(api.make_named_link).toHaveBeenCalledWith(token, { place: 'eve', name: 'r/eve, Dec 24' })
        expect(response.headers.get('HX-Trigger')).toBe('quiz-links-changed')
        const html = await response.text()
        expect(html).toContain('Copy link')
        expect(html).not.toContain('Message to send')
    })

    it('gives a message for one pilot that says the link is tracked', async () => {
        api.make_named_link.mockResolvedValue(named_link({ name: 'Sten Orlo', place: 'pilot' }))
        const html = await (await make({ place: 'pilot', name: 'Sten Orlo' })).text()
        expect(html).toContain('for you: https://my.minmatar.org/go/k7m2xq/quiz')
        expect(html).toContain('The link shows us what you did with it.')
        expect(html).toContain('Copy message')
    })

    it('puts a refusal in the form', async () => {
        api.make_named_link.mockRejectedValue(new Error('Give the link a name'))
        const response = await make({ place: 'eve', name: '' })
        expect(response.headers.get('HX-Retarget')).toBe('#quiz-link-error')
        expect(response.headers.get('HX-Trigger')).toBeNull()
        expect(await response.text()).toContain('Give the link a name')
    })

    it('does not send an unknown place', async () => {
        const response = await make({ place: 'moon', name: 'x' })
        expect(api.make_named_link).not.toHaveBeenCalled()
        expect(await response.text()).toContain('Couldn’t make it. Try again.')
    })
})

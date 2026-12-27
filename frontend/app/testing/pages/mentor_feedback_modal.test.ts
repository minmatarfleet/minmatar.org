// @vitest-environment node
// (happy-dom drops the Cookie header from Request, and the partial reads auth_token from it.)
//
// #3458 OPS-7: the first answer ("Really helped", "Yes, done") was checked
// already, so one tap on Send recorded it.
import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { expect, test, vi } from 'vitest'
import * as jose from 'jose'

const REQUEST = {
    id: 5,
    status: 'booked',
    mentor_class: { id: 1, slug: 'multi-boxing', title: 'Multi-boxing' },
    pilot: { user_id: 2, name: 'Teysha', character_id: 1 },
    mentor: { user_id: 3, name: 'Orion', character_id: 2 },
}
vi.mock('@helpers/api.minmatar.org/mentors', async (original) => ({
    ...(await original<typeof import('@helpers/api.minmatar.org/mentors')>()),
    get_mentors_home: async () => ({ classes: [REQUEST] }),
    get_mentoring: async () => ({ to_close: [REQUEST] }),
}))

import FeedbackModal from '@/pages/partials/mentor_feedback_modal_component.astro'

const AUTH_TOKEN = new jose.UnsecuredJWT({ user_id: 2, username: 'pilot' }).encode()

async function render(side: 'pilot' | 'mentor') {
    const container = await AstroContainer.create()
    const response = await container.renderToResponse(FeedbackModal, {
        request: new Request(`http://localhost:4321/partials/mentor_feedback_modal_component/?request_id=5&side=${side}`, {
            headers: { cookie: `auth_token=${AUTH_TOKEN}` },
        }),
    })
    return response.text()
}

test('the pilot class feedback starts with no answer picked', async () => {
    const html = await render('pilot')

    expect(html).toContain('value="really"')
    expect(html).not.toMatch(/<input[^>]*name="answer"[^>]*checked/)
    expect(html).not.toContain('modal-action="accept"')
})

test('the mentor class feedback starts with no answer picked', async () => {
    const html = await render('mentor')

    expect(html).toContain('value="done"')
    expect(html).not.toMatch(/<input[^>]*name="answer"[^>]*checked/)
})

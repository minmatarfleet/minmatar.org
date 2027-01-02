// @vitest-environment node
import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { afterAll, beforeAll, beforeEach, describe, expect, test, vi } from 'vitest'
import * as jose from 'jose'

const api = vi.hoisted(() => ({
    retired: vi.fn(), restore: vi.fn(), retire: vi.fn(), history: vi.fn(), propose_retire: vi.fn(),
    withdraw: vi.fn(), change: vi.fn(), propose: vi.fn(),
    admin: { value: true }, proposer: { value: true },
}))
vi.mock('@helpers/api.minmatar.org/fitting_admin', () => ({
    get_retired: api.retired,
    create_fitting: vi.fn(async () => ({ id: 9, name: 'AC Sabre' })),
    set_skill_overrides: vi.fn(),
    restore_item: api.restore,
    retire_item: api.retire,
    get_history: api.history,
    propose_retire: api.propose_retire,
    get_admin_fitting: vi.fn(),
    restore_version: vi.fn(async () => ({ applied: false, diffs: [], request: { id: 1 } })),
}))
vi.mock('@helpers/api.minmatar.org/doctrine_changes', () => ({
    get_my_proposals: async () => [],
    withdraw_proposal: api.withdraw,
    submit_fitting_change: api.change,
    submit_new_fitting_proposal: api.propose,
}))
vi.mock('@helpers/gates', async (original) => ({
    ...(await original<typeof import('@helpers/gates')>()),
    get_gates: async () => ({}),
}))
vi.mock('@helpers/doctrine_editor', async (original) => ({
    ...(await original<typeof import('@helpers/doctrine_editor')>()),
    can_admin_fittings: () => api.admin.value,
    can_edit_doctrines: async () => api.proposer.value,
}))

import RetiredPartial from '@/pages/partials/retired_items_component.astro'
import FittingTools from '@/pages/partials/fitting_tools_component.astro'
import MyProposals from '@/pages/partials/my_proposals_component.astro'
import ChangeForm from '@/pages/partials/fitting_change_form_component.astro'
import ProposalForm from '@/pages/partials/fitting_proposal_form_component.astro'

// Days of this year leave the year out, so the year has to stand still.
beforeAll(() => { vi.setSystemTime(new Date('2026-12-28T12:00:00Z')) })
afterAll(() => { vi.useRealTimers() })

const AUTH_TOKEN = new jose.UnsecuredJWT({ user_id: 1, username: 'rdy' }).encode()

async function render(partial: any, name: string, query: string, method = 'GET', form: Record<string, string> = {}) {
    const container = await AstroContainer.create()
    const headers = { cookie: `auth_token=${AUTH_TOKEN}`, 'hx-request': 'true' }
    const post = method === 'POST'
    ? { body: new URLSearchParams(form), headers: { ...headers, 'content-type': 'application/x-www-form-urlencoded' } }
    : { headers }
    const request = new Request(`http://localhost:4321/partials/${name}/?${query}`, { method, ...post })
    const response = await container.renderToResponse(partial, { request })
    return { status: response.status, headers: response.headers, html: await response.text() }
}

const toast = (headers: Headers) => JSON.parse(headers.get('HX-Trigger') ?? '{}')['toast:show'] ?? null
/** "Sent for approval" with the list it is in. */
const sent = (list: string) => ({ text: 'Sent for approval', link: { label: 'View', href: `/ships/doctrines/${list}/` } })
const refused = new Error('Someone else has it open.', { cause: 409 })

beforeEach(() => {
    api.admin.value = true
    api.proposer.value = true
    api.retired.mockReset().mockResolvedValue([])
    api.restore.mockReset().mockResolvedValue({ name: 'AC Rifter' })
    api.retire.mockReset().mockResolvedValue({ name: 'AC Rifter' })
    api.withdraw.mockReset().mockResolvedValue({})
    api.history.mockReset().mockResolvedValue([])
    api.propose_retire.mockReset().mockResolvedValue({})
})

describe('fitting admin partials', () => {
    test('the retired list is for fitting admins only', async () => {
        api.admin.value = false
        expect((await render(RetiredPartial, 'retired_items_component', '')).status).toBe(403)
        expect(api.retired).not.toHaveBeenCalled()
    })

    test('a restore calls the API for the chosen kind and id', async () => {
        api.retired.mockResolvedValue([{ id: 7, name: 'Old fit', retired_at: null }])
        const { headers } = await render(RetiredPartial, 'retired_items_component', 'kind=doctrines&id=7', 'POST')
        expect(api.restore).toHaveBeenCalledWith(AUTH_TOKEN, 'doctrines', 7)
        expect(toast(headers)).toEqual({ text: 'AC Rifter restored' })
        expect(headers.get('HX-Refresh')).toBeNull()
    })

    test('a retired fit offers Undo, which restores it and opens the page again', async () => {
        const { headers } = await render(FittingTools, 'fitting_tools_component', 'fitting_id=3&intent=retire', 'POST')
        expect(headers.get('HX-Redirect')).toBe('/ships/fittings/retired/')
        const said = toast(headers)
        expect(said).toMatchObject({ text: 'AC Rifter retired', action: { label: 'Undo', failed: "AC Rifter wasn't restored" } })
        const query = said.action.url.split('?')[1]
        const undone = await render(RetiredPartial, 'retired_items_component', query, 'POST')
        expect(api.restore).toHaveBeenCalledWith(AUTH_TOKEN, 'fittings', 3)
        expect(undone.headers.get('HX-Refresh')).toBe('true')
        expect(toast(undone.headers)).toEqual({ text: 'AC Rifter restored' })
        // The toast says itself that Undo didn't work.
        api.restore.mockRejectedValue(refused)
        const failed = await render(RetiredPartial, 'retired_items_component', query, 'POST')
        expect(failed.status).toBe(400)
        expect(toast(failed.headers)).toBeNull()
    })

    test('a fit that is not retired says why over the page as it was', async () => {
        api.retire.mockRejectedValue(refused)
        const { headers } = await render(FittingTools, 'fitting_tools_component', 'fitting_id=3&intent=retire', 'POST')
        expect(headers.get('HX-Reswap')).toBe('none')
        expect(toast(headers)).toEqual({ text: 'Nothing was retired. Someone else has it open.', tone: 'failed' })
    })

    test('a change is sent for approval, with the queue; tags alone are saved', async () => {
        api.change.mockResolvedValue({ applied: false, request: { id: 4 }, diffs: [] })
        const change = (intent: string) => render(ChangeForm, 'fitting_change_form_component', 'fitting_id=3', 'POST', { intent })
        expect(toast((await change('submit')).headers)).toEqual(sent('review'))
        api.change.mockResolvedValue({ applied: true, request: null, diffs: [] })
        expect(toast((await change('submit')).headers)).toEqual({ text: 'Tags saved' })
        // A preview is an answer, in the page.
        api.change.mockResolvedValue({ applied: false, request: null, diffs: [] })
        const preview = await change('preview')
        expect(toast(preview.headers)).toBeNull()
        expect(preview.html).toContain('<strong>')
    })

    test('a new fit is proposed, or created at once and named', async () => {
        api.propose.mockResolvedValue({ applied: false, request: { id: 4 }, diffs: [] })
        const send = (intent: string) => render(ProposalForm, 'fitting_proposal_form_component', '', 'POST', { intent })
        expect(toast((await send('submit')).headers)).toEqual(sent('mine'))
        expect(toast((await send('create_now')).headers)).toEqual({ text: 'AC Sabre added', link: { label: 'View', href: '/ships/fittings/edit/9/' } })
    })

    test('a proposal is withdrawn, or the toast says why not', async () => {
        const withdraw = () => render(MyProposals, 'my_proposals_component', 'kind=fitting&id=4', 'POST')
        expect(toast((await withdraw()).headers)).toEqual({ text: 'Proposal withdrawn' })
        api.withdraw.mockRejectedValue(refused)
        expect(toast((await withdraw()).headers)).toEqual({ text: "The proposal wasn't withdrawn. Someone else has it open.", tone: 'failed' })
    })

    test('fitting tools refuse a pilot who can neither propose nor administer', async () => {
        api.admin.value = false
        api.proposer.value = false
        expect((await render(FittingTools, 'fitting_tools_component', 'fitting_id=3')).status).toBe(403)
    })

    test('a proposer cannot retire a fitting directly', async () => {
        api.admin.value = false
        await render(FittingTools, 'fitting_tools_component', 'fitting_id=3&intent=retire', 'POST')
        expect(api.retire).not.toHaveBeenCalled()
    })

    test('a proposer files a retirement proposal', async () => {
        api.admin.value = false
        const { headers } = await render(FittingTools, 'fitting_tools_component', 'fitting_id=3&intent=propose_retire', 'POST')
        expect(api.propose_retire).toHaveBeenCalledWith(AUTH_TOKEN, 'fittings', 3, '')
        expect(toast(headers)).toEqual(sent('mine'))
    })

    test('history shows who, how, why and what, and restores only a version that differs', async () => {
        api.admin.value = false
        const diffs = [{ field: 'eft_format', label: 'EFT', lines: [{ kind: 'add', text: 'Stasis Webifier II' }] }]
        const version = { version_id: 'abc', name: 'AC Rifter', created_at: '2026-12-21T22:05:00Z', actor: '', proposed_by: '', note: '', changes: [], diffs: [] }
        api.history.mockResolvedValue([
            { ...version, id: 12, number: 3, source: 'request', actor: 'Rena', proposed_by: 'Hek Roamer', note: 'More $& tackle', changes: diffs },
            { ...version, id: 11, number: 2, source: 'outside', diffs },
        ])
        const { html } = await render(FittingTools, 'fitting_tools_component', 'fitting_id=3')
        expect(html).toContain('Mon 21 Dec, 22:05 EVE')
        expect(html).toContain('Rena')
        expect(html).toContain('Approved change request · Proposed by Hek Roamer')
        expect(html).toMatch(/More \$&\S* tackle/)
        expect(html).toContain('+ Stasis Webifier II')
        expect(html).toContain('Changed outside the site')
        expect(html.match(/name="history_id"/g)).toHaveLength(1)
        expect(html).toContain('name="history_id" value="11"')
        expect(html).toContain('before=2')
        expect(html).not.toContain('Newest changes')
    })

    test('an older page of the history asks the API for it and links back', async () => {
        api.admin.value = false
        const { html } = await render(FittingTools, 'fitting_tools_component', 'fitting_id=3&before=51')
        expect(api.history).toHaveBeenCalledWith(AUTH_TOKEN, 'fittings', 3, 51)
        expect(html).toContain('Newest changes')
    })
})

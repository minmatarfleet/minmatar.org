// Whole pages and tabs with nothing in them use the shared empty state: a Sneak
// pose, a few words and at most one action (#4133, docs/design/empty-states).
import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { afterEach, describe, expect, test, vi } from 'vitest'

const applications = vi.hoisted(() => ({ total: 0, fails: false }))
vi.mock('@helpers/pages/applications', () => ({
    get_applications_data: async () => {
        if (applications.fails) throw new Error('down')
        const rows = applications.total ? [ { corporation_id: 12, corporation_name: 'Corp', applications: [] } ] : []
        return { corporations_applications: rows, total_applications: applications.total }
    },
}))
vi.mock('@helpers/gates', async (original) => ({ ...(await original<any>()), get_gates: async () => ({ features: {}, legacy: { permissions: [] }, led_corporations: [] }), can: () => true }))
vi.mock('@helpers/corporations/applications_access', () => ({ can_open_applications: () => true, applications_scope: () => 'all' }))
vi.mock('@helpers/request_user', async (original) => ({
    ...(await original<any>()),
    get_request_user: () => ({ auth_token: 'token', user: { user_id: 1, username: 'pilot', permissions: [] } }),
}))

import AdminChanges from '@components/blocks/admin/AdminChanges.astro'
import ApplicationsPage from '@/pages/alliance/corporations/applications.astro'
import AssetsListAlpine from '@components/blocks/AssetsListAlpine.astro'
import CorporationApplicationsList from '@components/blocks/CorporationApplicationsList.astro'
import CorporationMembersList from '@components/blocks/CorporationMembersList.astro'
import DoctrineSearch from '@components/blocks/DoctrineSearch.astro'
import FleetHistoryList from '@components/blocks/FleetHistoryList.astro'
import LearningSkillsets from '@components/blocks/LearningSkillsets.astro'
import LoyaltyOrderHistory from '@components/blocks/LoyaltyOrderHistory.astro'
import MainAltsList from '@components/blocks/MainAltsList.astro'
import RecruitsTable from '@components/blocks/recruits/RecruitsTable.astro'
import SkillsetsList from '@components/blocks/SkillsetsList.astro'

async function render(component: any, props: Record<string, unknown> = {}) {
    const container = await AstroContainer.create()
    const html = await container.renderToString(component, { props, request: new Request('http://localhost/') })
    return new DOMParser().parseFromString(html, 'text/html')
}

/** The one pictured empty state: its pose, words and action. */
function pictured(doc: Document) {
    const blocks = doc.querySelectorAll('.empty-state-pictured')
    expect(blocks.length).toBe(1)
    const actions = blocks[0].querySelectorAll('a, button')
    expect(actions.length).toBeLessThanOrEqual(1)
    return {
        pose: blocks[0].querySelector('img')!.getAttribute('src')!.match(/sneak\/(\w+)\.webp/)![1],
        title: blocks[0].querySelector('.empty-state__title')!.textContent!.trim(),
        href: actions[0]?.getAttribute('href') ?? null,
    }
}

const empty_history = { tracked: [], untracked: [], doctrines: {}, fc_metrics: [], results: {} }
const loyalty = (status: string) => ({ orders: [], total: 0, filters: { status, page: 1 } })
const character = { character_id: 1, character_name: 'Pilot' }

describe('nothing on the page', () => {
    test('applications: waiting ones and records say different things and lead to each other', async () => {
        expect(pictured(await render(CorporationApplicationsList, { corporations: [] }))).toEqual({
            pose: 'clipboard', title: 'No applications waiting.', href: '/alliance/corporations/applications/records/',
        })
        expect(pictured(await render(CorporationApplicationsList, { corporations: [], records: true }))).toEqual({
            pose: 'clipboard', title: 'No records yet.', href: '/alliance/corporations/applications/',
        })
    })

    test('applications: corporations without a single application count as empty', async () => {
        const corporations = [{ corporation_id: 12, corporation_name: 'Corp', applications: [] }]
        expect(pictured(await render(CorporationApplicationsList, { corporations })).title).toBe('No applications waiting.')
    })

    test('members: an empty Unregistered tab is good news', async () => {
        expect(pictured(await render(CorporationMembersList, { corporations: [] })).title).toBe('No members found')
        expect(pictured(await render(CorporationMembersList, { corporations: [], show_unregistered_tag: false }))).toEqual({
            pose: 'coffee', title: 'Everyone is registered.', href: '/alliance/corporations/members/',
        })
        expect(pictured(await render(MainAltsList, { mains: [] })).pose).toBe('lens')
    })

    test('skillsets: no filter chips over an empty list', async () => {
        const doc = await render(SkillsetsList, { skillsets: [], character })
        expect(pictured(doc).title).toBe('No skill plans found')
        expect(doc.querySelector('[aria-pressed]')).toBeNull()
        const learning = { label: 'Skill plans', empty_text: 'No skill plans', skillsets: [], character, login_href: null, login_label: 'Sign in' }
        expect(pictured(await render(LearningSkillsets, learning)).href).toBe('/learning/')
        // Signed out, logging in stays the only thing to do.
        const signed_out = await render(LearningSkillsets, { ...learning, character: null, login_href: '/login' })
        expect(signed_out.querySelector('.empty-state-pictured')).toBeNull()
    })

    test('admin changes and recruits', async () => {
        expect(pictured(await render(AdminChanges, { changes: [], next_before: null }))).toMatchObject({ pose: 'clock', title: 'Nothing changed yet' })
        expect(pictured(await render(RecruitsTable, { recruits: [], view: 'alliance' })).href).toBe('/alliance/corporations/applications/')
    })

    test('fleet history: a campaign says so without the 30 days', async () => {
        expect(pictured(await render(FleetHistoryList, { history: empty_history }))).toEqual({
            pose: 'grass', title: 'No fleets in the past 30 days.', href: '/fleets/upcoming/',
        })
        expect(pictured(await render(FleetHistoryList, { history: empty_history, past_30_days: false }))).toEqual({
            pose: 'grass', title: 'No campaign fleets yet', href: null,
        })
    })
})

describe('the search over the applications', () => {
    afterEach(() => { Object.assign(applications, { total: 0, fails: false }) })
    const searches = async () => (await render(ApplicationsPage)).querySelectorAll('input[x-model="character_name"], select[x-model="corporation_filter"]').length

    test('is hidden with nothing to search, and kept when there is or a load failed', async () => {
        expect(await searches()).toBe(0)
        applications.total = 1
        expect(await searches()).toBe(2)
        Object.assign(applications, { total: 0, fails: true })
        expect(await searches()).toBe(2)
    })
})

describe('nothing matches', () => {
    test('Loyalty Point history offers every status, unless it already shows them', async () => {
        const filtered = await render(LoyaltyOrderHistory, loyalty('completed'))
        expect(pictured(filtered).pose).toBe('capacitor')
        expect(filtered.querySelector('.empty-state-pictured button')?.getAttribute('hx-get')).toContain('status=all')
        expect((await render(LoyaltyOrderHistory, loyalty('all'))).querySelector('.empty-state-pictured button')).toBeNull()
    })

    test('clearing the doctrine search also empties its box', async () => {
        expect((await render(DoctrineSearch)).querySelector('input')?.getAttribute('x-on:doctrine-search.window')).toContain("$el.value = ''")
    })

    test('assets: one line inside another list, the picture on a page of its own', async () => {
        const inner = async (props = {}) => (await render(AssetsListAlpine, props)).querySelector('template[x-if]')!.innerHTML
        expect(await inner()).toContain('/images/sneak/box.webp')
        expect(await inner({ panel: true })).not.toContain('/images/sneak/')
        expect(await inner({ panel: true })).toContain('No assets found')
    })
})

// @vitest-environment node
// What Admin, Tasks and the site's own errors say once something is done (docs/design/toasts).
import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { beforeEach, describe, expect, test, vi } from 'vitest'

const request = vi.hoisted(() => vi.fn())

vi.mock('@helpers/request_user', () => ({ get_request_user: () => ({ auth_token: 'token', user: { user_id: 1, username: 'rin' } }) }))
vi.mock('@helpers/gates', async (original) => ({ ...await original<object>(), get_gates: async () => ({}), can: () => true }))
vi.mock('@helpers/api.minmatar.org/client', async (original) => ({ ...await original<object>(), api_request: request, api_status_is: request }))

import AdminRequest from '@/pages/partials/admin_request_component.astro'
import EsiHealth from '@/pages/partials/esi_health_component.astro'
import Features from '@/pages/partials/feature_characters_component.astro'
import HelpTickets from '@/pages/partials/help_tickets_settings_component.astro'
import QuizLinks from '@/pages/partials/quiz_links_component.astro'
import Digest from '@/pages/partials/tasks_digest_component.astro'
import Mine from '@/pages/partials/tasks_mine_component.astro'
import New from '@/pages/partials/tasks_new_component.astro'
import Rule from '@/pages/partials/tasks_rule_component.astro'

type Form = [string, string][]

async function post(component: any, query: string, form: Form = []) {
    const container = await AstroContainer.create()
    return container.renderToResponse(component, {
        request: new Request(`https://my.minmatar.org/partials/x/?${query}`, { method: 'POST', body: new URLSearchParams(form) }),
    })
}
const events = (response: Response) => JSON.parse(response.headers.get('HX-Trigger') ?? '{}')
const toast = (response: Response) => events(response)['toast:show'] ?? null

/** Writes answer `changed` or the refusal. Reads answer `read`, or fail: the toast doesn't wait for them. */
const answers = (changed: unknown | Error = {}, read?: unknown) =>
    request.mockImplementation(async (_url: string, options: { method?: string } = {}) => {
        if (options.method && options.method !== 'GET') {
            if (changed instanceof Error) throw changed
            return changed
        }
        if (read === undefined) throw new Error('not asked here', { cause: 500 })
        return read
    })
const refused = new Error('Someone already took this.', { cause: 409 })

beforeEach(() => {
    request.mockReset()
    answers()
})

describe('Tasks', () => {
    test.each([
        ['Task done', 'done'],
        ['Snoozed for a week', 'snooze'],
        ['Stopped asking for this', 'not_now'],
        ['Back on your list', 'bring_back'],
        ['Handed back', 'hand_back'],
        ['It’s your task now', 'take'],
        ['Task kept', 'keep'],
        ['Task closed', 'let_close'],
        ['Thanks given', 'thank'],
    ])('%s', async (text, action) => {
        const response = await post(Mine, `task_id=4&action=${action}`)
        expect(toast(response)).toEqual({ text })
        expect(events(response)).toHaveProperty('tasks-count-changed')
    })

    test('an action that is refused is a red toast that says why', async () => {
        answers(refused)
        const response = await post(Mine, 'task_id=4&action=take')
        expect(toast(response)).toEqual({ text: 'The task wasn’t changed. Someone already took this.', tone: 'failed' })
        expect(events(response)).not.toHaveProperty('tasks-count-changed')
    })

    test('an unknown action does and says nothing', async () => {
        expect(toast(await post(Mine, 'task_id=4&action=explode'))).toBeNull()
        expect(request.mock.calls.every(([, options]) => (options.method ?? 'GET') === 'GET')).toBe(true)
    })

    test('a new task closes the pop-up and says so; a refused one says why in it', async () => {
        const made = await post(New, '', [['title', 'Move the Azbel'], ['assignee_id', '7']])
        expect(toast(made)).toEqual({ text: 'Task created' })
        expect(events(made)).toMatchObject({ 'tasks-created': true, 'tasks-changed': true })
        answers(refused)
        const response = await post(New, '', [['title', '']])
        expect(events(response)).toEqual({})
        expect(await response.text()).toContain('Someone already took this.')
    })

    test('settings say what was saved; a switch says nothing', async () => {
        expect(toast(await post(Digest, '', [['weekday', '1'], ['hour', '18']]))).toEqual({ text: 'Weekly list saved' })
        answers({ rule: 'set_timezone', label: 'Set your timezone', description: '', enabled: true, open_now: 2, weight: 'suggestion', audience: 'pilot', stop_after_days: 30, claim_expires_days: null, remind_after_days: null })
        expect(toast(await post(Rule, 'rule=set_timezone', [['stop_after_days', '30']]))).toEqual({ text: 'Set your timezone saved' })
        expect(toast(await post(Rule, 'rule=set_timezone&toggle=1', [['enabled', 'on']]))).toBeNull()
    })
})

describe('Admin', () => {
    test.each([
        ['Request approved', 'approve'],
        ['Request turned down', 'turn-down'],
        ['Request withdrawn', 'withdraw'],
    ])('%s', async (text, answer) => {
        const response = await post(AdminRequest, `id=3&answer=${answer}`)
        expect(toast(response)).toEqual({ text })
        expect(response.headers.get('HX-Refresh')).toBe('true')
    })

    test('a request that was answered already says so in the page', async () => {
        answers(refused)
        const response = await post(AdminRequest, 'id=3&answer=approve')
        expect(toast(response)).toBeNull()
        expect(response.headers.get('HX-Refresh')).toBeNull()
    })

    test('help ticket options and the panel say what was saved; a new order shows itself', async () => {
        expect(toast(await post(HelpTickets, '', [['action', 'create'], ['title', 'Freight']]))).toEqual({ text: 'Freight added' })
        expect(toast(await post(HelpTickets, '', [['action', 'update'], ['category_id', '2'], ['title', 'Freight']]))).toEqual({ text: 'Freight saved' })
        expect(toast(await post(HelpTickets, '', [['action', 'panel'], ['channel_id', '99']]))).toEqual({ text: 'Panel saved' })
        expect(toast(await post(HelpTickets, '', [['action', 'order'], ['ids', '2,1']]))).toBeNull()
        answers(refused)
        expect((await post(HelpTickets, '', [['action', 'create'], ['title', 'Freight']])).status).toBe(400)
    })

    test('messaged pilots are counted, and the page says who was skipped', async () => {
        answers({ sent: 24, recently_messaged: 3, on_leave: 0, no_discord: 0 })
        const response = await post(EsiHealth, 'part=message', [['user_ids', '1']])
        expect(toast(response)).toEqual({ text: '24 pilots messaged' })
        const html = await response.text()
        expect(html).toContain('3 were messaged this week.')
        expect(html).not.toContain('On Leave.')
        answers({ sent: 1, recently_messaged: 0, on_leave: 0, no_discord: 0 })
        expect(toast(await post(EsiHealth, 'part=message', [['user_ids', '1']]))).toEqual({ text: '1 pilot messaged' })
    })

    test('messages that were not sent are a red toast', async () => {
        answers(new Error('down', { cause: 500 }))
        expect(toast(await post(EsiHealth, 'part=message', [['user_ids', '1']]))).toMatchObject({ text: 'No messages were sent', tone: 'failed' })
    })

    test('an access rule is saved by its name', async () => {
        answers({ id: 5, label: 'Mining ledger', scope_group: 'Industry', scope: 'esi', mode: 'suggest', unit: 'characters', updated: 3, total: 9, added_on: null }, [])
        expect(toast(await post(EsiHealth, 'part=scope_save', [['id', '5'], ['mode', 'suggest']]))).toEqual({ text: 'Mining ledger saved' })
    })

    test('a pilot is let into a feature, or taken out, by name; a quiz link is renamed', async () => {
        answers([])
        const pilot: Form = [['character_name', 'Runa Sted']]
        expect(toast(await post(Features, 'code=freight.ships', [['action', 'add'], ...pilot]))).toEqual({ text: 'Runa Sted added' })
        expect(toast(await post(Features, 'code=freight.ships', [['action', 'remove'], ['character_id', '7'], ...pilot]))).toEqual({ text: 'Runa Sted removed' })
        expect(toast(await post(QuizLinks, '', [['code', 'a1'], ['name', 'Flyer']]))).toEqual({ text: 'Link renamed' })
        answers(refused)
        expect(toast(await post(Features, 'code=freight.ships', [['action', 'add'], ...pilot]))).toBeNull()
        expect(toast(await post(QuizLinks, '', [['code', 'a1'], ['name', 'Flyer']]))).toBeNull()
    })
})

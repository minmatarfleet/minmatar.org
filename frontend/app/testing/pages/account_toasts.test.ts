// @vitest-environment node
// (happy-dom drops the Cookie header from Request, and the partials read auth_token from it.)
// What the account pages say when something is done or fails (#4243): one toast, no pop-up, no line in the page.
import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import * as jose from 'jose'
import { beforeEach, describe, expect, it, vi } from 'vitest'

const auth = vi.hoisted(() => ({
    sync_user_with_discord: vi.fn(),
    get_discord_nickname: vi.fn(),
    set_discord_nickname: vi.fn(),
    delete_account: vi.fn(),
    get_account_deletion_summary: vi.fn(),
}))
const characters = vi.hoisted(() => ({ delete_characters: vi.fn(), set_primary_characters: vi.fn(), get_characters: vi.fn() }))
const players = vi.hoisted(() => ({ get_current_player: vi.fn(), update_prime_time: vi.fn() }))
const assistants = vi.hoisted(() => ({ disconnect_assistant_app: vi.fn(), get_assistant_calls: vi.fn(), get_assistants: vi.fn() }))
const tasks = vi.hoisted(() => ({ get_my_tasks: vi.fn(), post_task_action: vi.fn() }))
const set_reddit_username = vi.hoisted(() => vi.fn())
const with_mocks = vi.hoisted(() => (mocks: object) => async (original: () => Promise<object>) => ({ ...(await original()), ...mocks }))
vi.mock('@helpers/api.minmatar.org/authentication', with_mocks(auth) as any)
vi.mock('@helpers/api.minmatar.org/characters', with_mocks(characters) as any)
vi.mock('@helpers/api.minmatar.org/players', with_mocks(players) as any)
vi.mock('@helpers/api.minmatar.org/assistants', with_mocks(assistants) as any)
vi.mock('@helpers/api.minmatar.org/tasks', with_mocks(tasks) as any)
vi.mock('@helpers/api.minmatar.org/creators', with_mocks({ set_reddit_username }) as any)
vi.mock('@helpers/fetching/characters', with_mocks({ get_account_characters: async () => ({ characters: [] }) }) as any)
vi.mock('@helpers/gates', with_mocks({ get_gates: async () => ({}), can: () => true }) as any)

import Assistants from '@/pages/partials/assistants_component.astro'
import Deletion from '@/pages/partials/account_deletion_component.astro'
import Nickname from '@/pages/partials/discord_nickname_component.astro'
import Pilots from '@/pages/partials/pilots_list_component.astro'
import PrimeTimezone from '@/pages/partials/prime_timezone_component.astro'
import Reddit from '@/pages/partials/link_reddit_modal_component.astro'
import Roles from '@/pages/partials/refresh_discord_roles_component.astro'
import SetMain from '@/pages/partials/set_primary_character.astro'
import Tasks from '@/pages/partials/tasks_mine_component.astro'

const AUTH_TOKEN = new jose.UnsecuredJWT({ user_id: 1, username: 'pilot' }).encode()
const AGAIN = { label: 'Try again', repeat: true }
type Form = [string, string][]

async function call(partial: any, method: string, query = '', form?: Form) {
    const body = form && new FormData()
    form?.forEach(([key, value]) => body!.append(key, value))
    const response = await (await AstroContainer.create()).renderToResponse(partial, {
        request: new Request(`http://localhost:4321/partials/x/?${query}`, {
            method,
            body,
            headers: { Cookie: `auth_token=${AUTH_TOKEN}`, 'HX-Request': 'true' },
        }),
    })
    const html = await response.text()
    const events = JSON.parse(response.headers.get('HX-Trigger') ?? '{}')
    return { headers: response.headers, html, events, toast: events['toast:show'] }
}

beforeEach(() => {
    vi.resetAllMocks()
    vi.spyOn(console, 'log').mockImplementation(() => {})
    auth.get_discord_nickname.mockResolvedValue({ character_id: null, options: [] })
    players.get_current_player.mockResolvedValue({ nickname: 'Runa', prime_time: null })
    assistants.get_assistants.mockResolvedValue({ enabled: true, mcp_url: 'https://x/mcp', apps: [] })
    assistants.get_assistant_calls.mockResolvedValue([])
    tasks.get_my_tasks.mockResolvedValue(null)
})

const ACTIONS: [string, any, string, string, Form | undefined, ReturnType<typeof vi.fn>, unknown, string, string][] = [
    ['active time', PrimeTimezone, 'PATCH', 'nickname=Runa', [['prime-time', 'EU']], players.update_prime_time, true, 'Active time saved', "Your active time wasn't saved"],
    ['main', SetMain, 'POST', 'id=5&character_name=Torvald Ironside', undefined, characters.set_primary_characters, undefined, 'Torvald Ironside is your main', "Your main wasn't changed"],
    ['remove', Pilots, 'DELETE', 'id=5&character_name=Runa Sted', undefined, characters.delete_characters, true, 'Runa Sted removed', "Runa Sted wasn't removed"],
    ['roles', Roles, 'POST', '', undefined, auth.sync_user_with_discord, undefined, 'Discord roles updated', "Your roles weren't updated"],
    ['nickname', Nickname, 'POST', '', [['character_id', '5']], auth.set_discord_nickname, { character_id: 5, options: [] }, 'Nickname changed', "Your nickname wasn't changed"],
    ['assistant', Assistants, 'POST', 'action=disconnect_app&id=3&name=Claude', undefined, assistants.disconnect_assistant_app, true, 'Claude disconnected', "Claude wasn't disconnected"],
]

describe('done and failed', () => {
    it.each(ACTIONS)('%s', async (_, partial, method, query, form, request, answer, done, failed) => {
        request.mockResolvedValue(answer)
        expect((await call(partial, method, query, form)).toast).toEqual({ text: done })
        request.mockRejectedValue(new Error('fetch failed'))
        expect((await call(partial, method, query, form)).toast).toEqual({ text: failed, tone: 'failed', action: AGAIN })
    })

    it('only looking says nothing', async () => {
        for (const partial of [PrimeTimezone, Pilots, Roles, Nickname, Assistants]) expect((await call(partial, 'GET')).toast).toBeUndefined()
    })
})

it('a deleted account says so on the home page; a wrong name says so in the form', async () => {
    auth.get_account_deletion_summary.mockResolvedValue({ has_main: true, confirm_name: 'Runa', characters: 1, srp_requests: 0, discord_tag: null, discord_roles: 0 })
    auth.delete_account.mockResolvedValue(true)
    const gone = await call(Deletion, 'POST', '', [['confirm_text', 'Runa']])
    expect(gone.toast).toEqual({ text: 'Your account is deleted' })
    expect(gone.headers.get('HX-Redirect')).toBe('/')
    auth.delete_account.mockRejectedValue(new Error('no'))
    expect((await call(Deletion, 'POST', '', [['confirm_text', 'Rune']])).toast).toBeUndefined()
})

it('a linked Reddit account opens the page again; a refused one says so in the form', async () => {
    const linked = await call(Reddit, 'POST', '', [['username', 'runa']])
    expect(linked.toast).toEqual({ text: 'Reddit linked' })
    expect(linked.headers.get('HX-Refresh')).toBe('true')
    set_reddit_username.mockRejectedValue(new Error('That name is taken'))
    const refused = await call(Reddit, 'POST', '', [['username', 'runa']])
    expect(refused.toast).toBeUndefined()
    expect(refused.html).toContain('That name is taken')
})

it('a task that is not asked again says so, and every action updates the count', async () => {
    const not_now = await call(Tasks, 'POST', 'task_id=4&action=not_now')
    expect(not_now.events).toEqual({ 'toast:show': { text: 'Stopped asking for this' }, 'tasks-count-changed': {} })
    expect((await call(Tasks, 'POST', 'task_id=4&action=done')).events).toEqual({ 'toast:show': { text: 'Task done' }, 'tasks-count-changed': {} })
})

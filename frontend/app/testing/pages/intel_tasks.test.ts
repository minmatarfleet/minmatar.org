// @vitest-environment node
// (happy-dom drops the Cookie header from Request, and the partials read auth_token from it.)
//
// The intel tasks board: who sees which action, what a hidden structure shows,
// and how the shared report, timer and d-scan forms deliver to a task.
import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { load } from 'cheerio'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import * as jose from 'jose'

import { clear_gates_cache } from '@helpers/gates'
import TasksPage from '@/pages/intel/tasks.astro'
import BoardPartial from '@/pages/partials/intel_tasks_component.astro'
import SharePartial from '@/pages/partials/dscan_share_component.astro'
import TimerPartial from '@/pages/partials/structure_timer_add_component.astro'
import ReportPartial from '@/pages/partials/universe_structure_report_component.astro'

const COOKIE = `auth_token=${new jose.UnsecuredJWT({ user_id: 7, username: 'scout' }).encode()}`
const BOARD = 'http://localhost/partials/intel_tasks_component/'

const SCOUT = ['intel.tasks', 'intel.report', 'structures.view']
const FC = [...SCOUT, 'fleets.manage_any']

const task = (over: Record<string, unknown>) => ({
    id: 1,
    kind: 'scan_system',
    system_id: 30002537,
    system_name: 'Amamake',
    structure: null,
    hidden_structure: false,
    instructions: 'Local and d-scan before the form-up',
    urgency: 'normal',
    status: 'open',
    created_by: 'Example FC',
    taken_by: null,
    taken_by_me: false,
    created_at: new Date(Date.now() - 12 * 60_000).toISOString(),
    expires_at: new Date(Date.now() + 86_400_000).toISOString(),
    deliveries: [],
    ...over,
})

const delivery = (over: Record<string, unknown>) => ({
    kind: 'note',
    by: 'Example Scout',
    at: new Date(Date.now() - 4 * 60_000).toISOString(),
    note: '',
    label: null,
    structure: null,
    report_id: null,
    timer: null,
    ...over,
})

const OPEN = task({ id: 1, urgency: 'urgent' })
const MINE = task({
    id: 2,
    kind: 'check_structure',
    system_name: 'Huola',
    status: 'taken',
    taken_by: 'Example Scout',
    taken_by_me: true,
    structure: { id: 55, name: 'Huola - Home', type_name: 'Astrahus' },
    deliveries: [
        delivery({ kind: 'report', report_id: 'abc123' }),
        delivery({ note: 'Shield timer not started' }),
    ],
})
const OTHERS = task({ id: 3, system_name: 'Kourmonen', status: 'taken', taken_by: 'Second Scout' })
const HIDDEN = task({ id: 4, kind: 'check_structure', system_name: 'Kamela', hidden_structure: true })
const DONE = task({ id: 5, system_name: 'Arzad', status: 'done', taken_by: 'Example Scout', deliveries: [delivery({ note: 'Quiet' })] })

let features: string[]
let calls: { method: string, url: URL, body: any }[]
/** `METHOD /path` -> what the API answers. */
let answers: Record<string, () => Response>

const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status })
const board = (over: Record<string, unknown> = {}) => ({ open: [OPEN, MINE, OTHERS, HIDDEN], done: [DONE], can_manage: false, can_take: true, ...over })

beforeEach(() => {
    features = SCOUT
    calls = []
    answers = {
        'GET /api/intel/tasks': () => json(board()),
        'GET /api/intel/tasks/activity': () => json({ detail: 'no' }, 403),
    }
    clear_gates_cache()
    vi.spyOn(console, 'log').mockImplementation(() => {})
    vi.spyOn(console, 'warn').mockImplementation(() => {})
    vi.stubGlobal('fetch', vi.fn(async (input: string, init: RequestInit = {}) => {
        const url = new URL(String(input).replace(/^"?DUMMY-VALUE"?/, 'http://api'))
        const method = init.method ?? 'GET'
        if (url.pathname === '/api/users/me/gates')
            return json({ features, legacy: { permissions: [] }, gate_source: 'features', led_corporations: [] })
        calls.push({ method, url, body: init.body ? JSON.parse(String(init.body)) : null })
        return answers[`${method} ${url.pathname}`]?.() ?? json({ detail: 'Not found' }, 404)
    }))
})

afterEach(() => {
    vi.unstubAllGlobals()
    vi.restoreAllMocks()
})

async function render(component: any, url: string, form?: Record<string, string>) {
    const container = await AstroContainer.create()
    const request = new Request(url, {
        headers: { cookie: COOKIE },
        ...(form && { method: 'POST', body: new URLSearchParams(form) }),
    })
    const response = await container.renderToResponse(component, { request })
    const html = await response.text()
    return { response, html, $: load(html) }
}

const board_page = async (query = '') => render(BoardPartial, `${BOARD}${query}`)
const card = ($: ReturnType<typeof load>, id: number) => $(`#intel-task-${id}`)
const posted = (path: string) => calls.filter((call) => call.method === 'POST' && call.url.pathname === path)

test('the page and the board refuse a pilot without either intel tasks gate', async () => {
    features = ['intel.report']
    expect((await render(TasksPage, 'http://localhost/intel/tasks/')).response.status).toBe(403)
    expect((await board_page()).response.status).toBe(403)
    expect(calls).toEqual([])
})

test('either gate opens the page', async () => {
    for (const allowed of [['intel.tasks'], ['fleets.manage_any']]) {
        features = allowed
        clear_gates_cache()
        const { response, html } = await render(TasksPage, 'http://localhost/intel/tasks/')
        expect(response.status).toBe(200)
        expect(html).toContain('/partials/intel_tasks_component/')
    }
})

test('New task and Cancel task are only for task managers', async () => {
    expect((await board_page()).html).not.toContain('New task')
    expect((await board_page()).html).not.toContain('Remove task')

    features = FC
    clear_gates_cache()
    const { html } = await board_page()
    expect(html).toContain('New task')
    expect(html).toContain('Remove task')
    // The confirm names the consequence and posts the cancel.
    expect(html).toContain('Scouts can no longer take it or deliver to it.')
    expect(html).toMatch(/hx-post="[^"]*action=cancel&(amp;|#38;)?task=\d+"/)
})

test('urgent tasks come first, and Take is only on open ones', async () => {
    const { $, html } = await board_page()
    expect(html).toContain('Open and taken (4)')
    expect($('[id^="intel-task-"]').first().attr('id')).toBe('intel-task-1')
    expect(card($, 1).text()).toContain('Urgent')
    expect(card($, 1).html()).toContain('action=take&amp;task=1')
    expect(card($, 4).html()).toContain('action=take&amp;task=4')
    expect(card($, 2).html()).not.toContain('action=take')
    expect(card($, 3).html()).not.toContain('action=take')
    expect(card($, 3).text()).toContain('Taken by Second Scout')
})

test('delivery buttons and Done are only on the task you took', async () => {
    const { $ } = await board_page()
    const mine = card($, 2)
    for (const label of ['Report structure', 'Still standing', 'Add timer', 'Share d-scan', 'Add note', 'Hand back', 'Done'])
        expect(mine.text()).toContain(label)
    expect(mine.find('a[href="/dscan/abc123/"]').length).toBe(1)
    expect(mine.text()).toContain('Shield timer not started')
    for (const id of [1, 3, 4]) {
        const other = card($, id).text()
        for (const label of ['Report structure', 'Still standing', 'Add timer', 'Share d-scan', 'Add note', 'Hand back', 'Done'])
            expect(other).not.toContain(label)
    }
})

test('delivery buttons follow the rights the delivery needs', async () => {
    features = ['intel.tasks']
    const mine = card((await board_page()).$, 2).text()
    expect(mine).toContain('Add timer')
    expect(mine).toContain('Add note')
    expect(mine).not.toContain('Report structure')
    expect(mine).not.toContain('Still standing')
    expect(mine).not.toContain('Share d-scan')
})

test('a hidden structure is called a structure', async () => {
    const { $ } = await board_page()
    expect(card($, 4).text()).toContain('Check structure: a structure, Kamela')
    expect(card($, 4).text()).toContain('You cannot see this structure.')
})

test('done tasks list their deliveries, and activity only shows when the API allows it', async () => {
    expect((await board_page()).html).not.toContain('Scout activity')

    answers['GET /api/intel/tasks/activity'] = () => json({ month: '2026-12', scouts: [{ name: 'Example Scout', character_id: 1, done: 14 }] })
    const { html, $ } = await board_page()
    expect(card($, 5).text()).toContain('Show deliveries')
    expect(card($, 5).text()).toContain('Quiet')
    expect(html).toContain('Scout activity, December')
    expect(html).toContain('14')
})

test('a failed board fetch offers a refetch', async () => {
    answers['GET /api/intel/tasks'] = () => json({ detail: 'Down' }, 502)
    const { html } = await board_page()
    expect(html).toContain('Error fetching intel tasks: Down')
})

// A timeout or dropped connection (no status) is what ErrorRefetch retries.
const drop_connection = () => { answers['GET /api/intel/tasks'] = () => { throw new TypeError('fetch failed') } }
const expect_retry_target = ($: ReturnType<typeof load>) => {
    const retry = $('.loading[hx-get]')
    expect(retry.attr('hx-get')).toContain('/partials/intel_tasks_component/')
    const target = String(retry.attr('x-bind:hx-target')).replaceAll("'", '')
    expect($(target).length).toBe(1)
}

test('Retry has its target when the first load fails', async () => {
    drop_connection()
    expect_retry_target((await board_page()).$)
})

test('Retry has its target when the reload after a new task or a note fails', async () => {
    features = FC
    answers['POST /api/intel/tasks'] = () => json({ tasks: [OPEN], posted_to_discord: true }, 201)
    answers['POST /api/intel/tasks/2/notes'] = () => json(MINE)
    drop_connection()
    for (const [query, form] of [['create', { kind: 'scan_system', where: 'Amamake' }], ['note&task=2', { note: 'Quiet' }]] as const) {
        const { $, response } = await render(BoardPartial, `${BOARD}?action=${query}`, { ...form })
        expect(response.headers.get('HX-Retarget')).toBe('#intel-tasks')
        expect_retry_target($)
    }
})

test.each(['take', 'hand_back', 'done', 'cancel', 'note', 'still'])('%s without a task id is refused before the API', async (action) => {
    for (const query of ['', '&task=', '&task=abc', '&task=2abc', '&task=0']) {
        const { response } = await render(BoardPartial, `${BOARD}?action=${action}${query}`, { note: 'x', structure_id: '55' })
        expect(response.status).toBe(400)
    }
    expect(calls).toEqual([])
})

test('Still standing without a structure id is refused before the API', async () => {
    const forms: Record<string, string>[] = [{}, { structure_id: '' }, { structure_id: 'abc' }]
    for (const form of forms) {
        const { response } = await render(BoardPartial, `${BOARD}?action=still&task=2`, form)
        expect(response.status).toBe(400)
    }
    expect(calls).toEqual([])
})

test('taking a task someone else took says so on that task', async () => {
    answers['POST /api/intel/tasks/1/actions/take'] = () => json({ detail: 'Someone already took this.' }, 409)
    const { $, response } = await render(BoardPartial, `${BOARD}?action=take&task=1`, {})
    expect(response.status).toBe(200)
    expect(card($, 1).find('[role="alert"]').text()).toBe('Someone already took this.')
})

test('an error for a task that left the board still shows', async () => {
    answers['POST /api/intel/tasks/99/actions/done'] = () => json({ detail: 'This task is closed.' }, 409)
    const { $ } = await render(BoardPartial, `${BOARD}?action=done&task=99`, {})
    expect($('[role="alert"]').text()).toBe('This task is closed.')
})

test.each(['take', 'hand_back', 'done', 'cancel'])('%s calls the task action', async (action) => {
    answers[`POST /api/intel/tasks/2/actions/${action}`] = () => json(MINE)
    await render(BoardPartial, `${BOARD}?action=${action}&task=2`, {})
    expect(posted(`/api/intel/tasks/2/actions/${action}`)).toHaveLength(1)
})

test('Still standing confirms the structure for the task', async () => {
    answers['POST /api/universe/structures/55/confirm'] = () => json({})
    await render(BoardPartial, `${BOARD}?action=still&task=2`, { structure_id: '55' })
    expect(posted('/api/universe/structures/55/confirm')[0].url.searchParams.get('task_id')).toBe('2')
})

test('a note re-renders the board, and a refused one stays in the form', async () => {
    answers['POST /api/intel/tasks/2/notes'] = () => json(MINE)
    const sent = await render(BoardPartial, `${BOARD}?action=note&task=2`, { note: 'Nobody on grid' })
    expect(posted('/api/intel/tasks/2/notes')[0].body).toEqual({ note: 'Nobody on grid' })
    expect(sent.response.headers.get('HX-Retarget')).toBe('#intel-tasks')
    expect(sent.response.headers.get('HX-Reswap')).toBe('outerHTML')
    expect(sent.$('#intel-tasks').length).toBe(1)

    answers['POST /api/intel/tasks/2/notes'] = () => json({ detail: 'Your claim on this task has lapsed.' }, 409)
    const refused = await render(BoardPartial, `${BOARD}?action=note&task=2`, { note: 'Late' })
    expect(refused.response.headers.get('HX-Retarget')).toBeNull()
    expect(refused.$('[role="alert"]').text()).toBe('Your claim on this task has lapsed.')
    expect(refused.$('#intel-tasks').length).toBe(0)
})

test('posting a task says when nothing was posted to Discord', async () => {
    features = FC
    answers['POST /api/intel/tasks'] = () => json({ tasks: [OPEN], posted_to_discord: false }, 201)
    const { html, response } = await render(BoardPartial, `${BOARD}?action=create`, {
        kind: 'scan_system', where: ' Amamake, Huola ', instructions: 'Local', urgent: 'on', structure_id: '',
    })
    expect(posted('/api/intel/tasks')[0].body).toEqual({
        kind: 'scan_system', system_names: ['Amamake', 'Huola'], instructions: 'Local', urgency: 'urgent',
    })
    expect(response.headers.get('HX-Retarget')).toBe('#intel-tasks')
    expect(html).toContain('Task added, not posted')

    answers['POST /api/intel/tasks'] = () => json({ tasks: [OPEN], posted_to_discord: true }, 201)
    expect((await render(BoardPartial, `${BOARD}?action=create`, { kind: 'scan_system', where: 'Amamake' })).html)
        .not.toContain('Task added, not posted')
})

test('a constellation or a structure replaces the system list', async () => {
    features = FC
    answers['POST /api/intel/tasks'] = () => json({ tasks: [OPEN], posted_to_discord: true }, 201)
    await render(BoardPartial, `${BOARD}?action=create`, { kind: 'scan_system', where: 'Auga', whole_constellation: 'on' })
    await render(BoardPartial, `${BOARD}?action=create`, { kind: 'check_structure', where: 'ignored', structure_id: '55' })
    expect(posted('/api/intel/tasks').map((call) => call.body)).toEqual([
        { kind: 'scan_system', constellation: 'Auga', instructions: '', urgency: 'normal' },
        { kind: 'check_structure', structure_id: 55, instructions: '', urgency: 'normal' },
    ])
})

test('a refused new task shows why in the form', async () => {
    features = FC
    answers['POST /api/intel/tasks'] = () => json({ detail: 'We don\'t know the system "Amamke".' }, 400)
    const { $, response } = await render(BoardPartial, `${BOARD}?action=create`, { kind: 'scan_system', where: 'Amamke' })
    expect(response.headers.get('HX-Retarget')).toBeNull()
    expect($('[role="alert"]').text()).toBe('We don\'t know the system "Amamke".')
})

test('the new task form fetches the structure list only when asked for it', async () => {
    features = FC
    const { html } = await board_page()
    expect(html).toContain('Whole constellation')
    expect(html).toContain('Shown on this page only, never in Discord')
    expect(calls.some((call) => call.url.pathname === '/api/universe/structures')).toBe(false)

    answers['GET /api/universe/structures'] = () => json({ structures: [{ id: 55, name: 'Huola - Home', type_name: 'Astrahus', system_name: 'Huola' }] })
    const { $ } = await board_page('?part=structures')
    expect($('select[name="structure_id"] option[value="55"]').text()).toContain('Astrahus')
})

test('the card you took refetches only its own deliveries', async () => {
    const { $ } = await board_page()
    const list = $('#intel-task-2-deliveries')
    expect(list.attr('hx-trigger')).toBe('intel-tasks-changed from:body')
    expect(list.attr('hx-select')).toBe('#intel-task-2-deliveries')
    expect($('#intel-task-3-deliveries').attr('hx-get')).toBeUndefined()

    answers['GET /api/intel/tasks'] = () => json({ detail: 'Down' }, 502)
    expect((await board_page('?refresh=1')).response.status).toBe(502)
})

test('sharing a scan with a task re-renders the board instead of opening the report', async () => {
    answers['POST /api/intel/reports'] = () => json({ report_id: 'abc123' })
    const url = 'http://localhost/partials/dscan_share_component/'
    const delivered = await render(SharePartial, url, { text: 'scan', system: 'Huola', task_id: '2' })
    expect(posted('/api/intel/reports')[0].body.task_id).toBe(2)
    expect(delivered.response.headers.get('HX-Trigger')).toBe('intel-tasks-reload')
    expect(delivered.response.headers.get('HX-Redirect')).toBeNull()
    expect(delivered.response.headers.get('HX-Location')).toBeNull()

    const shared = await render(SharePartial, url, { text: 'scan' })
    expect(shared.response.headers.get('HX-Trigger')).toBeNull()
    expect(JSON.stringify([...shared.response.headers])).toContain('/dscan/abc123/')
})

test('a scan the task could not take is linked and says so', async () => {
    answers['POST /api/intel/reports'] = () => json({ report_id: 'abc123', task_linked: false })
    const url = 'http://localhost/partials/dscan_share_component/'
    const { response, html, $ } = await render(SharePartial, url, { text: 'scan', system: 'Huola', task_id: '2' })
    expect(response.status).toBe(200)
    expect(response.headers.get('HX-Trigger')).toBeNull()
    // A space before the link.
    expect(html).toMatch(/Saved, but not attached to the task\. <a [^>]*href="[^"]*\/dscan\/abc123\/"/)
    // The saved paste is emptied, so Share stays but can't send it twice.
    const textarea = { value: 'scan' }
    const form = { querySelector: (selector: string) => selector === 'textarea[name=text]' ? textarea : null }
    new Function('$el', $('[x-init]').attr('x-init')!)({ closest: () => form })
    expect(textarea.value).toBe('')
    const board_card = card((await board_page()).$, 2).html()!
    expect(board_card).toMatch(/<textarea[^>]*name="text"[^>]*required/)
})

const TIMER_URL = 'http://localhost/partials/structure_timer_add_component/'
const TIMER = {
    go: 'send', structure_type: 'astrahus', system_name: 'Huola', name: 'Home', state: 'armor',
    timer: new Date(Date.now() + 86_400_000).toISOString(), corporation_name: 'Some Corp',
}

test('without the timers feature a timer needs a task', async () => {
    const { response } = await render(TimerPartial, TIMER_URL, TIMER)
    expect(response.status).toBe(403)
})

test('a scout adds a timer through their task, to no campaign', async () => {
    answers['POST /api/structures/timers'] = () => json({ id: 9 })
    const { response } = await render(TimerPartial, TIMER_URL, { ...TIMER, task_id: '2', campaign_id: '3' })
    expect(posted('/api/structures/timers')[0].body).toMatchObject({ task_id: 2, campaign_id: null })
    expect(response.headers.get('HX-Trigger')).toBe('structure-timers-changed, intel-tasks-changed')
    expect(calls.some((call) => call.url.pathname.startsWith('/api/campaigns'))).toBe(false)
})

test('the task travels between timer steps', async () => {
    const { $ } = await render(TimerPartial, TIMER_URL, { go: 'by_hand', task_id: '2' })
    expect($('input[name="task_id"]').attr('value')).toBe('2')
})

const REPORT_URL = 'http://localhost/partials/universe_structure_report_component/'
const REPORT = { system_name: 'Huola', type_id: '35832', name: 'Huola - Home', task_id: '2' }

test('the task travels to the report, which refreshes the deliveries', async () => {
    answers['POST /api/universe/structures/report'] = () => json({ status: 'ok' })
    const step = await render(ReportPartial, REPORT_URL, { ...REPORT, go: 'fitting' })
    expect(step.$('input[name="task_id"]').attr('value')).toBe('2')

    const sent = await render(ReportPartial, REPORT_URL, { ...REPORT, go: 'send' })
    expect(posted('/api/universe/structures/report')[0].body.task_id).toBe(2)
    expect(sent.response.headers.get('HX-Trigger')).toBe('intel-tasks-changed')
    expect(sent.$('input[name="task_id"]').attr('value')).toBe('2')
})

test('Still standing reaches a reported structure, whose id is negative', async () => {
    answers['POST /api/universe/structures/-1000000000000000/confirm'] = () => json({})
    const { response } = await render(BoardPartial, `${BOARD}?action=still&task=2`, { structure_id: '-1000000000000000' })
    expect(response.status).toBe(200)
    expect(posted('/api/universe/structures/-1000000000000000/confirm')).toHaveLength(1)
})

test('a check-structure card shows the hitlist and what a scout saw', async () => {
    const plain = (await board_page()).$
    expect(card(plain, 2).text()).not.toContain('Target')

    answers['GET /api/intel/tasks'] = () => json(board({
        open: [{ ...MINE, structure: { ...(MINE.structure as unknown as object), is_target: true, target_note: 'Kill before the weekend', condition: 'low_power' } }],
    }))
    const text = card((await board_page()).$, 2).text()
    for (const shown of ['Target', 'Kill before the weekend', 'Low power'])
        expect(text).toContain(shown)
})

test('Done asks first, naming the task', async () => {
    const { $ } = await board_page()
    const mine = card($, 2).html()!
    expect(mine).toContain('Done with Check structure: Astrahus, Huola?')
    expect(mine).toContain('Mark done')
    expect(mine).toMatch(/<form[^>]+hx-post="[^"]*action=done&(amp;|#38;)?task=2"/)
    // No button posts it straight away.
    expect(card($, 2).find('button[hx-post*="action=done"]').length).toBe(0)
})

test('Still standing that the task did not take says so on the card', async () => {
    answers['POST /api/universe/structures/55/confirm'] = () => json({ id: 55, task_linked: false })
    const { $ } = await render(BoardPartial, `${BOARD}?action=still&task=2`, { structure_id: '55' })
    expect(card($, 2).find('[role=alert]').text()).toBe('Saved, but not attached to the task.')

    answers['POST /api/universe/structures/55/confirm'] = () => json({ id: 55, task_linked: true })
    const taken = await render(BoardPartial, `${BOARD}?action=still&task=2`, { structure_id: '55' })
    expect(card(taken.$, 2).find('[role=alert]').length).toBe(0)
})

test('an open task shows when it expires, a claim when it lapses', async () => {
    const lapses = '2026-12-12T08:00:00Z'
    answers['GET /api/intel/tasks'] = () => json(board({ open: [OPEN, { ...MINE, claim_lapses_at: lapses }] }))
    const { $ } = await board_page()
    const times = (id: number) => $(`#intel-task-${id}-times`)

    expect(times(1).text()).toContain('Expires')
    expect(times(1).html()).toContain(String(new Date(OPEN.expires_at as string)))
    expect(times(2).text()).toContain('Claim lapses')
    expect(times(2).html()).toContain(String(new Date(lapses)))
    // A delivery refetches the list and, with it, the new time.
    expect($('#intel-task-2-deliveries').attr('hx-select-oob')).toBe('#intel-task-2-times')
})

test('the report and timer dialogs say when the task did not take what was sent', async () => {
    answers['POST /api/universe/structures/report'] = () => json({ status: 'recorded', task_linked: false })
    const report = await render(ReportPartial, 'http://localhost/partials/universe_structure_report_component/', {
        go: 'send', system_name: 'Amamake', type_id: '35832', task_id: '2',
    })
    expect(report.html).toContain('Saved, but not attached to the task.')
    expect(report.response.headers.get('HX-Trigger')).toBeNull()

    answers['POST /api/structures/timers'] = () => json({ id: 9, task_linked: false })
    const timer = await render(TimerPartial, 'http://localhost/partials/structure_timer_add_component/', {
        go: 'send', system_name: 'Amamake', name: 'Fort', state: 'armor', structure_type: 'astrahus',
        timer: new Date(Date.now() + 86_400_000).toISOString(), corporation_name: 'Corp', task_id: '2',
    })
    expect(timer.html).toContain('Saved, but not attached to the task.')
    expect(timer.response.headers.get('HX-Trigger')).toBe('structure-timers-changed')
})

test('the empty done list and an unposted task say what they mean', async () => {
    answers['GET /api/intel/tasks'] = () => json(board({ done: [] }))
    answers['POST /api/intel/tasks'] = () => json({ tasks: [], posted_to_discord: false })
    const { html } = await render(BoardPartial, `${BOARD}?action=create`, { kind: 'scan_system', where: 'Amamake' })
    expect(html).toContain('Nothing done in 7 days.')
    expect(html).toContain('the Scouts group needs a Discord channel and the post switch on')
})

test('a fleet commander posts and removes tasks', async () => {
    features = ['intel.tasks.manage']
    const { response } = await render(TasksPage, 'http://localhost/intel/tasks/')
    expect(response.status).toBe(200)
    const { html } = await board_page()
    expect(html).toContain('New task')
    expect(html).toContain('Remove task')
})

test("a card's refetch asks for no scout activity", async () => {
    await board_page('?refresh=1')
    expect(calls.some((call) => call.url.pathname === '/api/intel/tasks/activity')).toBe(false)
})

test('a timer already on the board counts for the task and refreshes it', async () => {
    answers['POST /api/structures/timers'] = () => json({ detail: 'Already reported', timer: null, task_linked: true }, 409)
    const { response, html } = await render(TimerPartial, TIMER_URL, { ...TIMER, task_id: '2' })
    expect(response.headers.get('HX-Trigger')).toBe('intel-tasks-changed')
    expect(html).toContain('Already reported.')
    expect(html).toContain('Added to your task.')
})

test('a timer already on the board that the task did not take says so', async () => {
    answers['POST /api/structures/timers'] = () => json({ detail: 'Already reported', timer: null, task_linked: false }, 409)
    const { response, html } = await render(TimerPartial, TIMER_URL, { ...TIMER, task_id: '2' })
    expect(response.headers.get('HX-Trigger')).toBeNull()
    expect(html).toContain('Not attached to your task.')
})

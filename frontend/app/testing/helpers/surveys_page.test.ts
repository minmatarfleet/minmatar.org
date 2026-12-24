import { beforeEach, expect, test, vi } from 'vitest'

const api = vi.hoisted(() => ({
    create_campaign: vi.fn(),
    get_active_survey: vi.fn(),
    get_changelog: vi.fn(),
    get_corp_progress: vi.fn(),
    list_campaigns: vi.fn(),
    update_campaign: vi.fn(),
}))
vi.mock('@helpers/api.minmatar.org/surveys', () => api)

import { load_surveys_page } from '@helpers/fetching/surveys_page'

const OPEN = { id: 7, year: 2026, quarter: 4, status: 'open' }
const CLOSED = { id: 6, year: 2026, quarter: 3, status: 'closed' }

const page = new Request('https://my.minmatar.org/surveys/')
const post = (fields: Record<string, string>) =>
    new Request('https://my.minmatar.org/admin/surveys/', { method: 'POST', body: new URLSearchParams(fields) })

beforeEach(() => {
    vi.resetAllMocks()
    vi.spyOn(console, 'error').mockImplementation(() => {})
    api.get_active_survey.mockResolvedValue({ campaign: OPEN })
    api.get_changelog.mockResolvedValue([{ id: 1 }])
    api.list_campaigns.mockResolvedValue([OPEN, CLOSED])
    api.get_corp_progress.mockResolvedValue([{ corporation: 'Rattini Tribe' }])
})

test('a member sees the open survey and its changes, and no other', async () => {
    const data = await load_surveys_page(page, 'token', false)
    expect(data.cards).toEqual([OPEN])
    expect(data.changelog).toEqual([{ id: 1 }])
    expect(api.list_campaigns).not.toHaveBeenCalled()
})

test('a manager sees every survey, with progress for the open one only', async () => {
    const data = await load_surveys_page(page, 'token', true)
    expect(data.cards).toEqual([OPEN, CLOSED])
    expect(Object.keys(data.progress)).toEqual(['7'])
})

test('a manager creates, opens and closes a survey', async () => {
    await load_surveys_page(post({ action: 'create', year: '2027', quarter: '1', open_now: 'on' }), 'token', true)
    expect(api.create_campaign).toHaveBeenCalledWith('token', { year: 2027, quarter: 1, open_now: true })
    await load_surveys_page(post({ action: 'set_status', campaign_id: '7', status: 'closed' }), 'token', true)
    expect(api.update_campaign).toHaveBeenCalledWith('token', 7, { status: 'closed' })
})

test("a member's post changes nothing", async () => {
    await load_surveys_page(post({ action: 'set_status', campaign_id: '7', status: 'closed' }), 'token', false)
    expect(api.update_campaign).not.toHaveBeenCalled()
})

test('failures are reported and the rest of the page still loads', async () => {
    api.create_campaign.mockRejectedValue(new Error('That quarter exists already.'))
    api.get_changelog.mockRejectedValue(new Error('down'))
    api.get_corp_progress.mockRejectedValue(new Error('down'))
    const data = await load_surveys_page(post({ action: 'create', year: '2026', quarter: '4' }), 'token', true)
    expect(data.action_error).toBe('That quarter exists already.')
    expect(data.cards).toHaveLength(2)
    expect(data.changelog).toEqual([])
})

test('says when the surveys cannot be fetched at all', async () => {
    api.get_active_survey.mockRejectedValue(new Error('down'))
    api.list_campaigns.mockRejectedValue(new Error('down'))
    const data = await load_surveys_page(page, 'token', true)
    expect(data.data_fetching_error).toBeInstanceOf(Error)
    expect(data.cards).toEqual([])
})

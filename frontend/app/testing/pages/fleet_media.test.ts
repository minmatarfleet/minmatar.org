import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { beforeEach, describe, expect, test, vi } from 'vitest'
import { nothing_shared, plenty_shared } from '../../rust/fixtures/features/fleet_media'

const viewer = vi.hoisted(() => ({ auth_token: 'token' as string | false, user: { user_id: 1 } as { user_id: number } | false }))
const api = vi.hoisted(() => ({
    get: vi.fn(), video: vi.fn(), shots: vi.fn(), start: vi.fn(), link: vi.fn(), remove: vi.fn(), ask: vi.fn(), log: vi.fn(), characters: vi.fn(),
}))

vi.mock('@helpers/request_user', () => ({ get_request_user: () => viewer }))
vi.mock('@helpers/gates', () => ({ get_gates: async () => ({}), can: () => true }))
vi.mock('@helpers/api.minmatar.org/fleets', async (original) => ({
    ...(await original<typeof import('@helpers/api.minmatar.org/fleets')>()),
    get_fleet_media: api.get,
    share_fleet_video: api.video,
    share_fleet_screenshots: api.shots,
    start_fleet_screenshot: api.start,
    send_fleet_log_link: api.link,
    remove_fleet_media: api.remove,
    ask_fleet_media_change: api.ask,
}))
vi.mock('@helpers/api.minmatar.org/combatlog', () => ({ analize_log: api.log }))
vi.mock('@helpers/api.minmatar.org/characters', () => ({ get_characters: api.characters }))

import SharePartial from '@/pages/partials/fleet_share_component.astro'
import ItemPartial from '@/pages/partials/fleet_media_item_component.astro'
import { POST } from '@/pages/api/fleet_media_upload'
import { has_media, logs_title, share_tiles } from '@helpers/fleet_media'
import { i18n } from '@helpers/i18n'

const SITE = 'https://my.minmatar.org'
const { t, translatePath } = i18n(new URL(SITE))
const refused = (status: number, message: string) => Object.assign(new Error(message), { cause: status })

async function call(component: any, path: string, form?: Record<string, string | string[]>) {
    const container = await AstroContainer.create()
    const body = new FormData()
    for (const [name, value] of Object.entries(form ?? {}))
        for (const item of [value].flat()) body.append(name, item)
    const request = new Request(`${SITE}${path}`, form ? { method: 'POST', body, headers: { 'HX-Request': 'true' } } : {})
    return container.renderToResponse(component, { request })
}

beforeEach(() => {
    viewer.auth_token = 'token'
    viewer.user = { user_id: 1 }
    for (const mock of Object.values(api)) mock.mockReset()
    api.characters.mockResolvedValue([])
})

const share = (view: string, extra = '') => `/partials/fleet_share_component/?fleet_id=501&view=${view}${extra}`

describe('what the fleet page asks for', () => {
    test('a tick for each thing shared, and no card once all three are', () => {
        const done = (media: Partial<typeof nothing_shared>) => share_tiles(t, translatePath, { ...nothing_shared, ...media }).map((tile) => tile.done)
        expect(done({})).toEqual([false, false, false])
        expect(done({ shared_video: true })).toEqual([true, false, false])
        expect(done({ shared_video: true, shared_log: true, shared_screenshots: true })).toEqual([])
    })

    test('nobody who wasn\'t there is asked, and nothing from a fleet that never flew', () => {
        expect(share_tiles(t, translatePath, { ...nothing_shared, asks_me: false })).toEqual([])
        expect(share_tiles(t, translatePath, { ...nothing_shared, can_share: false })).toEqual([])
    })

    test('without somewhere to keep them, screenshots aren\'t asked for', () => {
        const media = { ...nothing_shared, can_add_screenshots: false }
        expect(share_tiles(t, translatePath, media).map((tile) => tile.name)).toEqual(['Video', 'Combat log'])
        expect(share_tiles(t, translatePath, { ...media, shared_video: true, shared_log: true })).toEqual([])
    })

    test('the Media tab waits for the first thing shared', () => {
        expect(has_media(null)).toBe(false)
        expect(has_media(nothing_shared)).toBe(false)
        expect(has_media({ ...nothing_shared, combat_logs: 1 })).toBe(true)
        expect(has_media(plenty_shared)).toBe(true)
    })

    test('combat logs are counted against the pilots only when that adds up', () => {
        expect(logs_title(t, { combat_logs: 31, pilots: 214 })).toBe('31 of 214 combat logs')
        expect(logs_title(t, { combat_logs: 3, pilots: 0 })).toBe('3 combat logs')
        expect(logs_title(t, { combat_logs: 3, pilots: 2 })).toBe('3 combat logs')
    })
})

describe('sharing a video', () => {
    test('a pasted link shows the video and shares nothing yet', async () => {
        api.video.mockResolvedValue({ video_id: 'k3Fq8Zt1xLw', title: 'Huola <ihub>' })
        const response = await call(SharePartial, share('video', '&check=1'), { url: ' https://youtu.be/k3Fq8Zt1xLw ' })
        expect(await response.text()).toContain('Huola &lt;ihub&gt;')
        expect(api.video).toHaveBeenCalledWith('token', 501, 'https://youtu.be/k3Fq8Zt1xLw', true)
        expect(response.headers.get('HX-Refresh')).toBeNull()
    })

    test('sharing it loads the fleet again', async () => {
        api.video.mockResolvedValue({ video_id: 'k3Fq8Zt1xLw', title: '' })
        const response = await call(SharePartial, share('video'), { url: 'https://youtu.be/k3Fq8Zt1xLw' })
        expect(response.headers.get('HX-Refresh')).toBe('true')
        expect(api.video.mock.calls[0][3]).toBe(false)
    })

    test('a private video says how to fix it; anything else never shows a stack trace', async () => {
        api.video.mockRejectedValueOnce(refused(400, 'private'))
        const response = await call(SharePartial, share('video'), { url: 'https://youtu.be/k3Fq8Zt1xLw' })
        expect(await response.text()).toContain('Set it to Unlisted or Public on YouTube, then try again.')
        expect(response.headers.get('HX-Refresh')).toBeNull()
        api.video.mockRejectedValueOnce(refused(500, 'stack trace'))
        const text = await (await call(SharePartial, share('video'), { url: 'https://youtu.be/k3Fq8Zt1xLw' })).text()
        expect(text).toContain('Try again in a minute.')
        expect(text).not.toContain('stack trace')
    })
})

describe('sharing combat logs', () => {
    const log = Buffer.from('zipped').toString('base64')

    test('each is saved on the fleet', async () => {
        api.log.mockResolvedValueOnce({ db_id: 11 }).mockResolvedValueOnce({ db_id: 12 })
        const response = await call(SharePartial, share('log'), { logs: [log, log] })
        expect(api.log).toHaveBeenCalledTimes(2)
        expect(api.log.mock.calls[0].slice(1, 3)).toEqual([true, { access_token: 'token', fleet_id: 501 }])
        expect(response.headers.get('HX-Redirect')).toBe('/fleets/history/501/?log=12#combat-log')
    })

    test('when one is refused, the form drops the ones already saved', async () => {
        api.log.mockResolvedValueOnce({}).mockRejectedValueOnce(refused(429, 'slow down'))
        const response = await call(SharePartial, share('log'), { logs: [log, log, log] })
        expect(JSON.parse(response.headers.get('HX-Trigger')!)).toEqual({ 'fleet-logs-sent': 1 })
        expect(response.headers.get('HX-Redirect')).toBeNull()
        expect(response.headers.get('HX-Refresh')).toBeNull()
        expect(await response.text()).toContain('Try again in a minute.')
        expect(api.log).toHaveBeenCalledTimes(2)
    })

    test('the form opens when the characters can\'t be read', async () => {
        api.characters.mockRejectedValue(refused(502, 'down'))
        expect(await (await call(SharePartial, share('log'))).text()).toContain('Share your combat log')
    })

    test('a phone gets the link by Discord, or is told why not', async () => {
        const sent = await call(SharePartial, share('log', '&send=1'), {})
        expect(await sent.text()).toContain('It\'s in your Discord messages.'.replace('\'', '&#39;'))
        expect(sent.headers.get('HX-Refresh')).toBeNull()
        expect(api.log).not.toHaveBeenCalled()
        api.link.mockRejectedValueOnce(refused(400, 'no_dm'))
        expect(await (await call(SharePartial, share('log', '&send=1'), {})).text()).toContain('on your PC instead')
    })
})

describe('sharing screenshots', () => {
    test('the uploads go on the fleet', async () => {
        const response = await call(SharePartial, share('screenshots'), { ids: ['7', '8', 'x'] })
        expect(api.shots).toHaveBeenCalledWith('token', 501, [7, 8])
        expect(response.headers.get('HX-Refresh')).toBe('true')
    })

    test('a refusal keeps the form and says why', async () => {
        api.shots.mockRejectedValueOnce(refused(400, 'You can share 30 screenshots at most.'))
        expect(await (await call(SharePartial, share('screenshots'), { ids: '7' })).text()).toContain('30 screenshots at most')
    })

    const upload = (body: string, type = 'application/json', query = '?fleet_id=501') => POST({
        request: new Request(`${SITE}/api/fleet_media_upload${query}`, { method: 'POST', body, headers: { 'Content-Type': type } }), cookies: {}, locals: {},
    } as any)

    test('an upload gets its signed link', async () => {
        api.start.mockResolvedValue({ id: 7, url: 'https://b2.test/x', content_type: 'image/jpeg' })
        const response = await upload('{"size":1200}')
        expect(response.status).toBe(201)
        expect(await response.json()).toMatchObject({ id: 7 })
        expect(api.start).toHaveBeenCalledWith('token', 501, 1200)
    })

    test('another site, a signed-out viewer and a wrong size get none', async () => {
        expect((await upload('{"size":1200}', 'text/plain')).status).toBe(400)
        expect((await upload('{"size":"big"}')).status).toBe(400)
        expect((await upload('not json')).status).toBe(400)
        expect((await upload('{"size":1}', 'application/json', '')).status).toBe(400)
        viewer.auth_token = false
        expect((await upload('{"size":1200}')).status).toBe(403)
        expect(api.start).not.toHaveBeenCalled()
    })

    test('the API\'s limit is passed on, any other failure isn\'t', async () => {
        api.start.mockRejectedValueOnce(refused(400, 'A screenshot can be 5 MB at most.'))
        expect(await (await upload('{"size":1200}')).json()).toEqual({ detail: 'A screenshot can be 5 MB at most.' })
        api.start.mockRejectedValueOnce(refused(500, 'stack trace'))
        const response = await upload('{"size":1200}')
        expect(response.status).toBe(500)
        expect(await response.text()).not.toContain('stack trace')
    })
})

describe('one video or screenshot', () => {
    const path = (id: number) => `/partials/fleet_media_item_component/?fleet_id=501&media_id=${id}`

    test('somebody else\'s video: ask, but not remove', async () => {
        api.get.mockResolvedValue(plenty_shared)
        const text = await (await call(ItemPartial, path(1))).text()
        expect(text).toContain('<lite-youtube')
        expect(text).toContain('Ask to be muted or removed')
        expect(text).not.toContain('Remove video')
    })

    test('your own video: remove, but not ask', async () => {
        const [video] = plenty_shared.videos
        api.get.mockResolvedValue({ ...plenty_shared, videos: [{ ...video, mine: true, can_remove: true }] })
        const text = await (await call(ItemPartial, path(1))).text()
        expect(text).toContain('Remove video')
        expect(text).not.toContain('Ask to be muted or removed')
    })

    test('a screenshot has nothing to mute', async () => {
        api.get.mockResolvedValue(plenty_shared)
        const text = await (await call(ItemPartial, path(101))).text()
        expect(text).toContain('Screenshot from')
        expect(text).not.toContain('Ask to be muted or removed')
    })

    test('one that was taken off says so', async () => {
        api.get.mockResolvedValue(plenty_shared)
        expect(await (await call(ItemPartial, path(999))).text()).toContain('on the fleet any more')
        api.get.mockResolvedValue(null)
        expect(await (await call(ItemPartial, path(1))).text()).toContain('on the fleet any more')
    })

    test('a failed read is tried again', async () => {
        api.get.mockRejectedValue(refused(502, 'down'))
        expect(await (await call(ItemPartial, path(1))).text()).toContain('error-refetch')
    })

    test('asking and removing', async () => {
        expect(await (await call(ItemPartial, path(3), { note: ' Mute me. ' })).text()).toContain('You asked to be muted or removed.')
        expect(api.ask).toHaveBeenCalledWith('token', 501, 3, 'Mute me.')
        expect(api.remove).not.toHaveBeenCalled()
        const removed = await call(ItemPartial, path(3), { action: 'remove' })
        expect(api.remove).toHaveBeenCalledWith('token', 501, 3)
        expect(removed.headers.get('HX-Refresh')).toBe('true')
        api.remove.mockRejectedValueOnce(refused(403, 'no'))
        const kept = await call(ItemPartial, path(3), { action: 'remove' })
        expect(kept.headers.get('HX-Refresh')).toBeNull()
        expect(await kept.text()).toContain('Try again in a minute.')
    })
})

test('a signed-out viewer, a missing fleet and an unknown form get nothing', async () => {
    expect((await call(SharePartial, share('dance'))).status).toBe(404)
    expect((await call(SharePartial, '/partials/fleet_share_component/?view=video')).status).toBe(404)
    expect((await call(ItemPartial, '/partials/fleet_media_item_component/?fleet_id=501')).status).toBe(404)
    viewer.user = false
    expect((await call(SharePartial, share('video'))).status).toBe(403)
    expect((await call(ItemPartial, '/partials/fleet_media_item_component/?fleet_id=501&media_id=3')).status).toBe(403)
})

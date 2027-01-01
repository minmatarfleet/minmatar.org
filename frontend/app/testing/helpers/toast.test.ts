import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import {
    add_toast, carried_toasts, carry_toasts, copied_named, copy_text, counted, failed_toast, only_trigger, repeat_request, toast_after_redirect,
    TOAST_EVENT, toast_place, toast_trigger,
    type ShownToast, type ToastMessage,
} from '@helpers/toast'

const toast = (id: number, tone: ShownToast['tone'] = 'done'): ShownToast => ({ id, text: `Toast ${id}`, tone })
const ids = (toasts: ShownToast[]) => toasts.map(({ id }) => id)

describe('add_toast', () => {
    it('keeps the newest two, newest last', () => {
        expect(ids(add_toast([], toast(1)))).toEqual([1])
        expect(ids(add_toast([toast(1), toast(2)], toast(3)))).toEqual([2, 3])
    })

    it('drops one that is done before one that failed', () => {
        expect(ids(add_toast([toast(1, 'failed'), toast(2)], toast(3)))).toEqual([1, 3])
        expect(ids(add_toast([toast(1, 'failed'), toast(2, 'failed')], toast(3)))).toEqual([2, 3])
    })

    it('puts a toast in place of the one with the same key, wherever that is', () => {
        const copy = (id: number) => ({ ...toast(id), key: 'copy' })
        expect(ids(add_toast([copy(1)], copy(2)))).toEqual([2])
        expect(ids(add_toast([copy(1), toast(2)], copy(3)))).toEqual([2, 3])
        expect(ids(add_toast([toast(1), toast(2)], copy(3)))).toEqual([2, 3])
    })

    it('says the same thing once: a form saved twice replaces its toast', () => {
        const saved = (id: number, tone?: ShownToast['tone']) => ({ id, text: 'Members view saved', tone })
        expect(ids(add_toast([saved(1)], saved(2)))).toEqual([2])
        expect(ids(add_toast([saved(1, 'failed')], saved(2)))).toEqual([1, 2])
    })
})

describe('the next page', () => {
    beforeEach(() => sessionStorage.clear())

    it('shows what was still on screen, for the time it had left, once', () => {
        carry_toasts([{ ...toast(1), text: 'Fleet copied', leaves_at: 4_000 }], 1_000)
        expect(carried_toasts(2_000)).toEqual([{ message: { text: 'Fleet copied', tone: 'done' }, left: 3_000 }])
        expect(carried_toasts(2_000)).toEqual([])
    })

    it('gives one that was pointed at its whole time', () => {
        carry_toasts([{ ...toast(1), leaves_at: null }], 1_000)
        expect(carried_toasts(1_000)[0].left).toBe(5_000)
    })

    it('leaves behind what failed and what only the old page can do', () => {
        const again = { label: 'Try again', run: () => {} }
        carry_toasts([toast(1, 'failed'), { ...toast(2), link: undefined, action: again }], 1_000)
        expect(carried_toasts(1_000)).toEqual([])
    })

    it('keeps Undo', () => {
        const action = { label: 'Undo', url: '/partials/x', failed: 'The fit is still retired' }
        carry_toasts([{ ...toast(1), link: undefined, action }], 1_000)
        expect(carried_toasts(1_000)[0].message.action).toEqual(action)
    })

    it('says nothing after a long way round, or when what is stored is not ours', () => {
        carry_toasts([toast(1)], 1_000)
        expect(carried_toasts(40_000)).toEqual([])
        sessionStorage.setItem('toasts:carried', 'not json')
        expect(carried_toasts()).toEqual([])
    })
})

describe('copying', () => {
    const labels = { failed: 'Nothing was copied', try_again: 'Try again' }
    const shown: ToastMessage[] = []
    const listen = (event: Event) => shown.push((event as CustomEvent<ToastMessage>).detail)
    const clipboard = (writeText: () => Promise<void>) => Object.defineProperty(navigator, 'clipboard', { configurable: true, value: { writeText } })

    beforeEach(() => {
        shown.length = 0
        window.addEventListener(TOAST_EVENT, listen)
    })
    afterEach(() => window.removeEventListener(TOAST_EVENT, listen))

    it('says what was copied', async () => {
        clipboard(async () => {})
        expect(await copy_text('[Wolf]', 'AC Wolf copied', labels)).toBe(true)
        expect(shown).toEqual([{ text: 'AC Wolf copied', key: 'copy' }])
    })

    it('says so when it did not work, and Try again copies the same', async () => {
        const write = vi.fn().mockRejectedValueOnce(new Error('denied')).mockResolvedValueOnce(undefined)
        clipboard(write)
        expect(await copy_text('[Wolf]', 'AC Wolf copied', labels)).toBe(false)
        expect(shown[0]).toMatchObject({ text: 'Nothing was copied', tone: 'failed', key: 'copy' })
        await (shown[0].action as { run: () => unknown }).run()
        expect(write.mock.calls).toEqual([['[Wolf]'], ['[Wolf]']])
        expect(shown[1]).toEqual({ text: 'AC Wolf copied', key: 'copy' })
    })

    it('takes a name as it is written', () => {
        expect(copied_named(() => '{name} copied', "$& 'Wolf'")).toBe("$& 'Wolf' copied")
    })
})

describe('toast_place', () => {
    afterEach(() => { document.body.innerHTML = '' })

    it('is home, or inside the native dialog opened last', () => {
        document.body.innerHTML = '<main></main><dialog id="closed"></dialog><dialog id="view" open><dialog id="module" open></dialog></dialog>'
        const home = document.querySelector('main')!
        expect(toast_place(home).parent.id).toBe('module')
        document.querySelectorAll('dialog').forEach((dialog) => dialog.removeAttribute('open'))
        expect(toast_place(home)).toEqual({ parent: home, lift: 0 })
    })
})

describe('toast_trigger', () => {
    it('is an ASCII header that reads back as it was', () => {
        const header = toast_trigger({ text: 'Zoë’s invite withdrawn' }, { 'tribe-invites:sent': true })
        expect(header).toMatch(/^[\x20-\x7e]+$/)
        expect(JSON.parse(header)).toEqual({ 'tribe-invites:sent': true, 'toast:show': { text: 'Zoë’s invite withdrawn' } })
    })

    it('can be an answer that swaps nothing', async () => {
        const response = only_trigger(toast_trigger({ text: 'Done' }))
        expect(response.headers.get('HX-Reswap')).toBe('none')
        expect(await response.text()).toBe('')
    })
})

describe('after a redirect', () => {
    it('shows what the server said, once', () => {
        const cookies = { set: (name: string, value: string) => { document.cookie = `${name}=${encodeURIComponent(value)}; path=/` } }
        toast_after_redirect(cookies as any, 'Zoé’s fleet; scheduled')
        expect(carried_toasts()).toEqual([{ message: { text: 'Zoé’s fleet; scheduled' }, left: 5_000 }])
        expect(carried_toasts()).toEqual([])
    })

    it('says nothing when the cookie is broken', () => {
        document.cookie = 'toast=%E0%A4%A; path=/'
        expect(carried_toasts()).toEqual([])
    })
})

describe('failed_toast', () => {
    const t = () => 'Try again'
    const error = (message: string, cause?: number) => Object.assign(new Error(message), { cause })

    it('offers Try again when that can work', () => {
        const again = { text: 'The link wasn’t saved', tone: 'failed', action: { label: 'Try again', repeat: true } }
        for (const failure of [undefined, error('fetch failed'), error('Down', 500), error('Slow down', 429), error('HTTP error! Status — 403', 403), error('Error updating fleet: HTTP error! Status — 404', 404)])
            expect(failed_toast(t, 'The link wasn’t saved', failure)).toEqual(again)
    })

    it('says why when it was refused, without what the code calls it', () => {
        expect(failed_toast(t, 'The link wasn’t saved', error('Error updating fleet: Only its FC can.', 403)))
            .toEqual({ text: 'The link wasn’t saved. Only its FC can.', tone: 'failed' })
    })
})

describe('repeat_request', () => {
    const ajax = vi.fn()
    const answered = (target: HTMLElement) => ({ target, requestConfig: { verb: 'patch', path: '/partials/x?a=1', parameters: { b: '2' } } })
    beforeEach(() => { ajax.mockReset(); (window as any).htmx = { ajax }; document.body.innerHTML = '<div hx-swap="outerHTML"><button id="go"></button></div><p id="into"></p>' })
    const button = () => document.getElementById('go')!
    const into = () => document.getElementById('into')!

    it('asks the same thing, into the same place, also once a confirm dialog has dropped its attributes', () => {
        const again = repeat_request(answered(into()), button())
        button().parentElement!.removeAttribute('hx-swap')
        again()
        expect(ajax).toHaveBeenCalledWith('patch', '/partials/x?a=1', { source: button(), target: into(), swap: 'outerHTML', values: { b: '2' } })
    })

    it('finds what replaced them', () => {
        const again = repeat_request(answered(into()), button())
        document.body.innerHTML = '<p id="into">new</p>'
        again()
        expect(ajax.mock.calls[0][2]).toMatchObject({ source: undefined, target: into(), swap: 'outerHTML' })
    })

    it('swaps nothing when the place is gone', () => {
        const again = repeat_request(answered(into()), button())
        document.body.innerHTML = ''
        again()
        expect(ajax.mock.calls[0][2]).toMatchObject({ target: document.body, swap: 'none' })
    })
})

it('counts in words', () => {
    const t = (key: string) => ({ one: '1 pilot added', many: '{n} pilots added' })[key]!
    expect(counted(t, 1, 'one', 'many')).toBe('1 pilot added')
    expect(counted(t, 1200, 'one', 'many')).toBe('1,200 pilots added')
})

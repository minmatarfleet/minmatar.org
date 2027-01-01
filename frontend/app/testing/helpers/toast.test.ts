import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import {
    add_toast, carried_toasts, carry_toasts, copied_named, copy_text, only_trigger, TOAST_EVENT, toast_place, toast_trigger,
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

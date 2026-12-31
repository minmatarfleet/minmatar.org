import { describe, expect, it } from 'vitest'

import { add_toast, only_trigger, toast_trigger, type ShownToast } from '@helpers/toast'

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

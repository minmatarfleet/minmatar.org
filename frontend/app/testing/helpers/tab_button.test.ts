/** A button beside the title that belongs to one of the page's hash tabs. */
import { afterEach, describe, expect, it, vi } from 'vitest'

import { tab_button } from '@helpers/tab_button'

const TABS = ['locations', 'timers']
function start(tab: string, hash = '') {
    window.location.hash = hash
    const data = new Function(`return (${tab_button(tab, TABS, { 'timer-': 'timers' })})`)()
    Object.assign(data, { $nextTick: (run: () => void) => run(), $dispatch: vi.fn() })
    data.init()
    return data
}

afterEach(() => { window.location.hash = '' })

describe('tab_button', () => {
    it('shows on the first tab when the address has no tab', () => {
        expect(start('locations').shown).toBe(true)
        expect(start('timers').shown).toBe(false)
    })

    it('shows on the tab in the address, and on one that a link inside it opens', () => {
        expect(start('timers', '#timers').shown).toBe(true)
        expect(start('timers', '#timer-12').shown).toBe(true)
        expect(start('locations', '#timer-12').shown).toBe(false)
    })

    it('follows the page and tells the header, but not tabs inside a tab', () => {
        const data = start('timers')
        data.follow('timers')
        expect(data.shown).toBe(true)
        expect(data.$dispatch).toHaveBeenLastCalledWith('page-heading:buttons')
        data.follow('some-inner-tab')
        expect(data.shown).toBe(true)
        data.follow('locations')
        expect(data.shown).toBe(false)
    })
})

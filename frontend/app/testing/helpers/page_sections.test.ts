import { beforeAll, beforeEach, describe, expect, it, vi } from 'vitest'

import { fold_is_open, reveal_section, set_fold, start_page_sections } from '@helpers/page_sections'

const fold = (id:string) => `<section id="${id}" data-fold><h2><button data-fold-button aria-expanded="false">${id}</button></h2><div data-fold-body><p id="in-${id}">text</p></div></section>`
const by_id = (id:string) => document.getElementById(id)!

describe('page sections', () => {
    beforeEach(() => { document.body.innerHTML = `<div data-fold-group>${fold('a')}${fold('b')}</div>${fold('c')}` })

    it('closes the open row of a group when another opens, and leaves rows outside it alone', () => {
        set_fold(by_id('c'), true)
        set_fold(by_id('a'), true)
        set_fold(by_id('b'), true)

        expect(['a', 'b', 'c'].map((id) => fold_is_open(by_id(id)))).toEqual([false, true, true])
        expect(by_id('a').querySelector('button')!.getAttribute('aria-expanded')).toBe('false')
        expect(by_id('b').querySelector('button')!.getAttribute('aria-expanded')).toBe('true')
    })

    it('opens the row a linked element is inside', () => {
        expect(reveal_section(document, 'in-b')).toBe(true)
        expect(fold_is_open(by_id('b'))).toBe(true)
    })

    it('says no to an id the page does not have, or none', () => {
        expect(reveal_section(document, 'gone')).toBe(false)
        expect(reveal_section(document, '')).toBe(false)
    })
})

describe('on a page', () => {
    beforeAll(() => {
        start_page_sections()
        // A second start (every page that shows a section asks for one) adds nothing.
        start_page_sections()
    })
    beforeEach(() => {
        document.body.innerHTML = `${fold('a')}${fold('b')}
            <a id="link" href="#b">b</a>
            <div class="content-viewer__body"><a id="viewer-link" href="#a">a</a></div>
            <button role="tab" aria-controls="panel-ships"></button>
            <div id="panel-ships" role="tabpanel" hidden><details data-section="ships losses"></details></div>`
    })

    it('opens a row on a press and closes it on the next, once each', () => {
        const button = by_id('a').querySelector('button')!
        button.click()
        expect(fold_is_open(by_id('a'))).toBe(true)
        button.click()
        expect(fold_is_open(by_id('a'))).toBe(false)
    })

    it('opens the row a link on the page points at, and leaves links in the viewer to it', () => {
        by_id('link').click()
        expect(fold_is_open(by_id('b'))).toBe(true)
        by_id('viewer-link').click()
        expect(fold_is_open(by_id('a'))).toBe(false)
    })

    it('keeps a pressed row in place when the one above it closes', () => {
        const row = by_id('b')
        const tops = [500, 200]
        vi.spyOn(row, 'getBoundingClientRect').mockImplementation(() => ({ top: tops.shift() ?? 0 }) as DOMRect)
        const scroll = vi.spyOn(window, 'scrollBy').mockImplementation(() => {})
        row.querySelector('button')!.click()
        expect(scroll).toHaveBeenCalledWith(0, -300)
        scroll.mockRestore()
    })

    it('opens the tab and folded text of the section the address names', () => {
        const pressed = vi.fn()
        document.querySelector('[role="tab"]')!.addEventListener('click', pressed)
        location.hash = '#losses'
        window.dispatchEvent(new Event('hashchange'))
        expect(pressed).toHaveBeenCalled()
        expect(document.querySelector('details')!.hasAttribute('open')).toBe(true)
    })

    it('ignores an address that names nothing here, or is not readable', () => {
        for (const hash of ['#gone', '#%E0%A4%A']) {
            location.hash = hash
            window.dispatchEvent(new Event('hashchange'))
        }
        expect(document.querySelector('.is-open')).toBeNull()
    })
})

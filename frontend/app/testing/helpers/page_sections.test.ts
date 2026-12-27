import { beforeEach, describe, expect, it } from 'vitest'

import { fold_is_open, reveal_section, set_fold } from '@helpers/page_sections'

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

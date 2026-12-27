// @vitest-environment happy-dom
import { afterEach, describe, expect, test } from 'vitest'
import { find_dialog_title, keyboard_height, sync_dialog_title } from '@helpers/drawer'

/** A Dialog as Dialog.astro draws it, around `content`. */
const dialog = (content:string, dialog_title = '') => {
    document.body.innerHTML = `
        <div class="dialog open">
            <div class="dialog-bar"><h2 class="dialog-bar__title" ${dialog_title ? `data-title="${dialog_title}"` : ''}>${dialog_title}</h2></div>
            <div class="wrapper">${content}</div>
        </div>`
    return document.querySelector('.dialog') as HTMLElement
}
const bar_title = () => document.querySelector('.dialog-bar__title')?.textContent
const hidden = () => [...document.querySelectorAll('[data-in-dialog-bar]')]

afterEach(() => { document.body.innerHTML = '' })

describe('the drawer title', () => {
    test('is the first heading, which leaves the content', () => {
        sync_dialog_title(dialog('<form><h3 id="t">Copy this fleet</h3><p>Same type</p><h3>Date</h3></form>'))
        expect(bar_title()).toBe('Copy this fleet')
        expect(hidden().map((element) => element.id)).toEqual(['t'])
    })

    test('takes the wrapper that held only the heading, so no gap is left', () => {
        sync_dialog_title(dialog('<div id="box"><div><h3>Filters</h3></div></div><p>Sell to</p>'))
        expect(hidden().map((element) => element.id)).toEqual(['box'])
    })

    test('leaves what stands beside the heading', () => {
        sync_dialog_title(dialog('<div id="box"><h3 id="t">Filters</h3><button>Clear</button></div>'))
        expect(hidden().map((element) => element.id)).toEqual(['t'])
    })

    test('skips headings the page hides, and follows a step that changes them', () => {
        const box = dialog('<section id="a"><h3>Paste</h3><p>1</p></section><section id="b" style="display: none;"><h3>Check</h3><p>2</p></section>')
        sync_dialog_title(box)
        expect(bar_title()).toBe('Paste')
        ;(document.getElementById('a') as HTMLElement).style.display = 'none'
        ;(document.getElementById('b') as HTMLElement).style.display = ''
        sync_dialog_title(box)
        expect(bar_title()).toBe('Check')
        expect(hidden()).toHaveLength(1)
    })

    test('reads without screen reader labels, and with a space between parts', () => {
        sync_dialog_title(dialog('<h3>Amamake<span class="visually-hidden">Security status</span><span>⇄</span><b>Jita</b></h3>'))
        expect(bar_title()).toBe('Amamake ⇄ Jita')
    })

    test('is dialog_title when there is one, and the content keeps its headings', () => {
        sync_dialog_title(dialog('<h3>Recent</h3>', 'Quick navigation'))
        expect(bar_title()).toBe('Quick navigation')
        expect(hidden()).toEqual([])
    })

    test('is empty for content without a heading, or not loaded yet', () => {
        const box = dialog('<h3> </h3><p>Loading</p>')
        expect(find_dialog_title(box)).toBeNull()
        sync_dialog_title(box)
        expect(bar_title()).toBe('')
    })

    test('data-dialog-title picks another element', () => {
        sync_dialog_title(dialog('<h3>Kicker</h3><p data-dialog-title>Siege of Auga</p>'))
        expect(bar_title()).toBe('Siege of Auga')
    })
})

describe('keyboard_height', () => {
    test('is what the keyboard covers', () => {
        expect(keyboard_height(844, { height: 508, offsetTop: 0, scale: 1 })).toBe(336)
        expect(keyboard_height(844, { height: 508, offsetTop: 100, scale: 1 })).toBe(236)
    })
    test('is nothing without one, or when the page is pinched larger', () => {
        expect(keyboard_height(844, { height: 844, offsetTop: 0, scale: 1 })).toBe(0)
        expect(keyboard_height(844, { height: 860, offsetTop: 0, scale: 1 })).toBe(0)
        expect(keyboard_height(844, { height: 422, offsetTop: 0, scale: 2 })).toBe(0)
    })
})

// @vitest-environment happy-dom
import { afterEach, beforeEach, describe, expect, test, vi } from 'vitest'
import { find_dialog_title, keyboard_height, start_drawers, sync_dialog_title, watch_dialog, focus_in_dialog } from '@helpers/drawer'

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

afterEach(() => {
    document.body.innerHTML = ''
    vi.unstubAllGlobals()
    delete window.watch_dialog
})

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

/** Lets a MutationObserver report. */
const observed = () => new Promise((resolve) => setTimeout(resolve, 5))

describe('watch_dialog', () => {
    test('follows content that arrives while the dialog is open, and stops when it closes', async () => {
        const box = dialog('<p>Loading</p>')
        const content = box.querySelector('.wrapper') as HTMLElement
        box.classList.remove('open')
        watch_dialog(box.querySelector('.dialog-bar') as Element)
        expect(bar_title()).toBe('')

        box.classList.add('open')
        await observed()
        content.innerHTML = '<h3>What to bring</h3><p>Rifter</p>'
        await observed()
        expect(bar_title()).toBe('What to bring')

        box.classList.remove('open')
        await observed()
        content.innerHTML = '<h3>Form-up</h3>'
        await observed()
        expect(bar_title()).toBe('What to bring')
    })
})

describe('start_drawers', () => {
    test('picks up dialogs already on the page, and moves drawers above the keyboard', () => {
        const visible = Object.assign(new EventTarget(), { height: window.innerHeight, offsetTop: 0, scale: 1 })
        vi.stubGlobal('visualViewport', visible)
        dialog('<h3>Add a timer</h3><p>Paste</p>')
        start_drawers()
        expect(bar_title()).toBe('Add a timer')
        expect(window.watch_dialog).toBe(watch_dialog)

        visible.height -= 300
        visible.dispatchEvent(new Event('resize'))
        expect(document.documentElement.style.getPropertyValue('--keyboard-height')).toBe('300px')
    })
})

describe('focus_in_dialog', () => {
    test('tries again until a field that is still hidden takes the focus, and gives up in the end', async () => {
        document.body.innerHTML = '<input>'
        const field = document.querySelector('input') as HTMLInputElement
        const real_focus = field.focus.bind(field)
        let calls = 0
        field.focus = () => { if (++calls === 3) real_focus() }

        focus_in_dialog(field)
        await vi.waitFor(() => expect(document.activeElement).toBe(field))
        expect(calls).toBe(3)

        field.blur()
        calls = 10
        focus_in_dialog(field, 2)
        await vi.waitFor(() => expect(calls).toBe(13))
        focus_in_dialog(null)
        expect(document.activeElement).not.toBe(field)
    })
})

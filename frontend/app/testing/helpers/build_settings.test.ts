import { describe, expect, test, vi } from 'vitest'
import {
    BUILD_SETTINGS_COOKIE, DEFAULT_BUILD_SETTINGS, changed_in_dialog, form_build_settings, read_build_settings, save_build_settings,
    with_page_choices,
} from '@helpers/build_settings'

const cookies = (value?: string) => ({ get: () => value === undefined ? undefined : { value } })
const form = (values: Record<string, string>) => {
    const data = new FormData()
    Object.entries(values).forEach(([name, value]) => data.set(name, value))
    return data
}

describe('reading the cookie', () => {
    test.each([undefined, '', 'not json', 'null', '[]', '7'])('%s is the defaults', (value) => {
        expect(read_build_settings(cookies(value))).toEqual(DEFAULT_BUILD_SETTINGS)
    })

    test('numbers are held to what the API accepts', () => {
        expect(read_build_settings(cookies(JSON.stringify({
            sell_in: 'dodixie', max_job_hours: 9999, jita_percent: -80, refining_tax_percent: 'x',
        })))).toEqual({ ...DEFAULT_BUILD_SETTINGS, max_job_hours: 720, jita_percent: -50 })
    })
})

describe('the form', () => {
    test('as it opens, with nothing changed, is the defaults', () => {
        const settings = form_build_settings(form({
            buy_ore: 'on', use_stock: 'on', max_job_hours: '', jita_percent: '0', refining_tax_percent: '',
        }), DEFAULT_BUILD_SETTINGS)
        expect(settings).toEqual(DEFAULT_BUILD_SETTINGS)
        expect(changed_in_dialog(settings)).toBe(0)
    })

    test('every setting of its own counts, a tax of 0 too, and the page\'s choices stay', () => {
        const settings = form_build_settings(form({
            max_job_hours: '48', jita_percent: '-2.5', refining_tax_percent: '0',
        }), { ...DEFAULT_BUILD_SETTINGS, sell_in: 'jita', freight: false })
        expect(settings).toEqual({ sell_in: 'jita', freight: false, buy_ore: false, max_job_hours: 48, jita_percent: -2.5, refining_tax_percent: 0, use_stock: false })
        expect(changed_in_dialog(settings)).toBe(5)
    })
})

describe('where it sells and who hauls it', () => {
    const jita = { ...DEFAULT_BUILD_SETTINGS, sell_in: 'jita' as const, freight: false }

    test.each([
        ['sell_in=jita_buy&hauler=me', { sell_in: 'jita_buy', freight: false }],
        ['sell_in=staging&hauler=alliance', { sell_in: 'staging', freight: true }],
        // The usual market sends nothing picked.
        ['sell_in=&hauler=alliance', { sell_in: '', freight: true }],
        ['sell_in=dodixie', { sell_in: '', freight: false }],
        ['type_id=644', { sell_in: 'jita', freight: false }],
    ])('%s', (query, expected) => {
        expect(with_page_choices(jita, new URLSearchParams(query))).toEqual({ ...DEFAULT_BUILD_SETTINGS, ...expected })
    })
})

test('saved settings are read back, and the defaults leave no cookie', () => {
    const jar = { set: vi.fn(), delete: vi.fn() }
    const settings = { ...DEFAULT_BUILD_SETTINGS, freight: false }
    save_build_settings(jar, settings)
    const [name, value] = jar.set.mock.calls[0]
    expect(name).toBe(BUILD_SETTINGS_COOKIE)
    expect(read_build_settings(cookies(value))).toEqual(settings)
    save_build_settings(jar, DEFAULT_BUILD_SETTINGS)
    expect(jar.delete).toHaveBeenCalledWith(BUILD_SETTINGS_COOKIE, { path: '/' })
    expect(jar.set).toHaveBeenCalledTimes(1)
})

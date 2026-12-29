import { describe, expect, it } from 'vitest'
import { ago, assistant_areas, request_by, request_path, request_title, request_values, shared_reason, ticked_changes } from '@helpers/admin_requests'
import { admin_assistant_actions, admin_request, admin_request_explained, admin_request_one_off, admin_requests } from '../../rust/fixtures/features/admin'
import { i18n } from '@helpers/i18n'

const { t } = i18n(new URL('https://my.minmatar.org/admin/approve/'))

describe('admin requests', () => {
    it('says a reason once only when every change has it', () => {
        const { changes } = admin_request_explained
        const other = { ...changes[0], why: { ...changes[0].why!, reason: 'Something else' } }

        expect(shared_reason(admin_request_explained)).toMatch(/^Fuel went up/)
        expect(shared_reason({ changes: [other, changes[1]] })).toBe('')
        expect(shared_reason({ changes: [admin_request.changes[0], changes[1]] })).toBe('')
        expect(shared_reason(admin_request)).toBe('')
    })

    it('names a request by its area and how many changes it has', () => {
        expect(admin_requests.map((request) => request_title(request, t))).toEqual([
            'Freight, 3 changes', 'Ship Reimbursement amounts, Guardian', 'Doctrines and fittings, 2 changes',
        ])
        expect(request_title({ screen: 'doctrines', count: 1, title: '' }, t)).toBe('Doctrines and fittings, 1 change')
    })

    it('sends doctrine requests to their own review page', () => {
        expect(admin_requests.map((request) => request_path(request.id))).toEqual([
            '/admin/approve/1/', '/admin/approve/2/', '/ships/doctrines/review/',
        ])
    })

    it('says how long ago in the largest whole unit', () => {
        const now = new Date('2026-12-24T12:00:00Z')
        expect(ago('2026-12-24T11:48:00Z', 'en', now)).toBe('12 minutes ago')
        expect(ago('2026-12-24T09:59:00Z', 'en', now)).toBe('2 hours ago')
        expect(ago('2026-12-23T09:00:00Z', 'en', now)).toBe('yesterday')
        // A clock that is a little ahead.
        expect(ago('2026-12-24T12:00:30Z', 'en', now)).toBe('this minute')
    })

    it('names the assistant on the request itself only', () => {
        const row = { ...admin_request, created_at: new Date().toISOString() }
        expect(request_by(row, t, 'en')).toBe('Tovi Karsk, this minute')
        expect(request_by(row, t, 'en', true)).toBe('Tovi Karsk with Claude, this minute')
    })

    it('says what a value was only when it moved since', () => {
        expect(admin_request.changes.map((change) => request_values(change, t, 'en'))).toEqual([
            { now: '300', new: '350', unit: 'ISK per m³', was: '' },
            { now: '310', new: '350', unit: 'ISK per m³', was: '300' },
            { now: '200', new: '250', unit: 'ISK per m³', was: '' },
        ])
        // The backend sends decimals as text, so "300.00" is still 300.
        expect(request_values({ ...admin_request.changes[0], now: '300.00' }, t, 'en').was).toBe('')
        // Shares of one read as percentages.
        expect(request_values({ ...admin_request.changes[0], unit: '%', now: '0.80', asked_from: 0.8, new: 0.755 }, t, 'en'))
            .toEqual({ now: '80%', new: '75.5%', unit: '', was: '' })
    })

    it('shows the sentences of a one-off action as they are', () => {
        const [change] = admin_request_one_off.changes
        const values = request_values(change, t, 'en')
        // It starts with a date, which a setting's value would show as a day.
        expect(values.now).toBe('2026-08-15 at 18:00 EVE time, 90 minutes')
        expect(values.new).toBe(change.new)
        expect(values.unit).toBe('')
        expect(values.was).toBe('')
        expect(request_title(admin_request_one_off, t)).toBe('Tribes, Mining: fleet on Saturday')
    })

    it('posts only what is ticked, with the value the page showed', () => {
        const form = new FormData()
        form.append('change', '11')
        form.append('change', '13')
        form.append('now_11', '300')
        form.append('now_12', '310')
        form.append('now_13', '"1.50"')
        expect(ticked_changes(form)).toEqual([{ id: 11, now: 300 }, { id: 13, now: '1.50' }])
        form.append('change', '14')
        expect(ticked_changes(form)).toHaveLength(2)
    })

    it('shows a whole percentage as it is, and a share as a percentage', () => {
        const change = { ...admin_request.changes[0], now: 10, asked_from: 10, new: 12, unit: 'whole %' }
        expect(request_values(change, t, 'en')).toMatchObject({ now: '10%', new: '12%', unit: '' })
        expect(request_values({ ...change, now: 0.8, asked_from: 0.8, new: 0.85, unit: '%' }, t, 'en')).toMatchObject({ now: '80%', new: '85%' })
    })

    it('groups the actions by area and counts what needs approval', () => {
        expect(assistant_areas(admin_assistant_actions).map(({ area, on, actions }) => [area, on, actions.length])).toEqual([
            ['ships', 1, 1], ['market', 1, 2],
        ])
    })
})

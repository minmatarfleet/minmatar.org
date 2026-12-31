import { existsSync } from 'fs'
import { expect, test } from 'vitest'

import { campaign_reports, latest_report, month_name, report_month, report_months } from '@helpers/content_reports'

test('a report belongs to the month in its slug', () => {
    expect(report_month('yc128-11')).toEqual({ year: 128, month: 11 })
    expect(() => report_month('november')).toThrow('No month')
})

test('one row a month, newest first, with every kind of report in its own column', () => {
    const months = report_months()
    const ids = months.map(({ id }) => id)
    expect(ids).toEqual([...ids].sort().reverse())
    expect(new Set(ids).size).toBe(ids.length)

    const november = months.find(({ id }) => id === '128-11')?.reports
    expect(november?.minmatar_amarr).toMatchObject({ path: '/warzone/yc128-11/', headline: 'Minmatar took three systems. Amamake cost 3.9 trillion.' })
    expect(november?.gallente_caldari?.headline).toBeTruthy()
    expect(november?.amamake_market).toMatchObject({ headline: null, isk_sold: '1.43T\u00a0ISK' })
    expect(november?.newsletter?.headline).toBeTruthy()
})

test('every report says something and has a cover that exists', () => {
    for (const { reports } of report_months())
        for (const report of Object.values(reports)) {
            expect(report.headline || report.isk_sold, report.path).toBeTruthy()
            expect(existsSync(`public${report.cover}`), report.cover).toBe(true)
        }
})

test('the latest report of a kind is from its newest month', () => {
    const newest = report_months().find(({ reports }) => reports.newsletter)
    expect(latest_report('newsletter')).toMatchObject({ month: newest?.month, path: newest?.reports.newsletter?.path })
})

test('campaigns are newest first, and months are named', () => {
    const years = campaign_reports().map(({ year }) => year)
    expect(years).toEqual([...years].sort((a, b) => b - a))
    expect(month_name('en', 12)).toBe('December')
})

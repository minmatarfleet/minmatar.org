import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { expect, test } from 'vitest'

import WarzoneReportIssue from '@components/blocks/warzone/WarzoneReportIssue.astro'
import { get_issue, get_latest_issue } from '@/data/warzone'

test('WarzoneReportIssue renders the latest issue sections', async () => {
    const container = await AstroContainer.create()
    const issue = get_latest_issue()
    const result = await container.renderToString(WarzoneReportIssue, {
        props: { issue },
    })

    expect(result).toContain('Scoreboard')
    expect(result).toContain('Active pilots')
    expect(result).toContain('Focus of the month')
    expect(result).toContain('Amamake')
    if (!issue.focus) throw new Error('latest Amarr–Minmatar issue includes a focus') // pragma: allowlist secret
    expect(result).toContain(issue.focus.title)
    expect(result).toContain('Where the ships died')
    expect(result).toContain('Ships lost by side')
    expect(result).toContain('About the numbers')
    expect(result).toContain('Previous owner')
    expect(result).toContain('Top ships')
})

test('group rows show month-over-month ticks on every metric', async () => {
    const container = await AstroContainer.create()
    const issue = get_latest_issue()
    const result = await container.renderToString(WarzoneReportIssue, {
        props: { issue },
    })

    const groups = result.slice(result.indexOf('id="groups"'))
    expect(groups.startsWith('id="groups"')).toBe(true)

    const row = (id: number, next_id: number) => {
        const marker = `/alliance/${id}/`
        const start = groups.indexOf(marker)
        const end = groups.indexOf(`/alliance/${next_id}/`, start + marker.length)
        expect(start).toBeGreaterThan(-1)
        expect(end).toBeGreaterThan(start)
        return groups.slice(start, end)
    }

    const [first, second, third, , , sixth] = issue.groups.rows
    const fleet = row(first.id, second.id)
    expect(fleet).toContain('title="Up 48% vs October"')
    expect(fleet).toContain('▲48%')
    expect(fleet).toContain('title="Up 47% vs October"')
    expect(fleet).toContain('▲47%')
    expect(fleet).toContain('title="Up 26% vs October"')
    expect(fleet).toContain('▲26%')
    expect(fleet).toContain('title="Up 3 percentage points vs October"')
    expect(fleet).toContain('▲3%')

    const spaghetti = row(second.id, third.id)
    expect(spaghetti).toContain('title="Up 80% vs October"')
    expect(spaghetti).toContain('▲80%')
    expect(spaghetti).toContain('title="Up 133% vs October"')
    expect(spaghetti).toContain('▲133%')
    expect(spaghetti).toContain('title="Up 82% vs October"')
    expect(spaghetti).toContain('▲82%')
    expect(spaghetti).toContain('title="Down 1 percentage point vs October"')

    const new_on_board = row(sixth.id, issue.groups.rows[6].id)
    expect(new_on_board).toContain('▲305%')
    expect(new_on_board).not.toContain('percentage points')

    const july = get_issue('yc128-07')!
    const july_html = await container.renderToString(WarzoneReportIssue, {
        props: { issue: july },
    })
    const july_groups = july_html.slice(july_html.indexOf('id="groups"'))
    const july_row = july_groups.slice(
        july_groups.indexOf(`/alliance/${july.groups.rows[0].id}/`),
        july_groups.indexOf(`/alliance/${july.groups.rows[1].id}/`),
    )
    expect(july_row).toContain('▲31%')
    expect(july_row).not.toContain('percentage points')
})

test('system ISK shows a month-over-month tick', async () => {
    const container = await AstroContainer.create()
    const issue = get_latest_issue()
    const prior = get_issue('yc128-10')!
    const result = await container.renderToString(WarzoneReportIssue, { props: { issue } })
    const systems = result.slice(result.indexOf('id="systems"'), result.indexOf('id="fronts"'))
    const traffic = systems.slice(systems.indexOf('wz-table--traffic'))

    const row_for = (id: number) => {
        const marker = `/system/${id}/`
        const start = traffic.indexOf(marker)
        const next = traffic.indexOf('/system/', start + marker.length)
        expect(start).toBeGreaterThan(-1)
        return traffic.slice(start, next === -1 ? undefined : next)
    }

    const tick = (id: number) => {
        const row = issue.traffic.find((entry) => entry.system_id === id)!
        const previous = prior.system_stats.find((entry) => entry.system === row.system)!.isk
        const delta = row.isk! - previous
        const amount = Math.abs(delta)
        const label = amount >= 1e12 ? `${(amount / 1e12).toFixed(2)}T`
            : amount >= 100e9 ? `${Math.round(amount / 1e9)}B`
            : amount >= 1e9 ? `${(amount / 1e9).toFixed(1)}B`
            : `${Math.round(amount / 1e6)}M`
        const html = row_for(id)
        expect(html).toContain(delta < 0 ? 'wz-delta--down' : 'wz-delta--up')
        expect(html).toContain(label)
        expect(html).toContain(`title="${delta < 0 ? 'Down' : 'Up'} ${label} vs October"`)
    }

    tick(issue.traffic[0].system_id!)
    const off_the_prior_board = issue.traffic.find((row) => !prior.traffic.some((entry) => entry.system_id === row.system_id))!
    tick(off_the_prior_board.system_id!)

    const july = await container.renderToString(WarzoneReportIssue, {
        props: { issue: get_issue('yc128-07')! },
    })
    const july_systems = july.slice(july.indexOf('id="systems"'), july.indexOf('id="fronts"'))
    expect(july_systems).not.toContain('wz-delta--fit')
})

test('group rows show the character count on the faction line', async () => {
    const container = await AstroContainer.create()
    const issue = get_latest_issue()
    const result = await container.renderToString(WarzoneReportIssue, { props: { issue } })
    const groups = result.slice(result.indexOf('id="groups"'))

    const [first, second] = issue.groups.rows
    if (first.pilots == null) throw new Error('latest issue has a character count for the top group')
    const row = groups.slice(groups.indexOf(`/alliance/${first.id}/`), groups.indexOf(`/alliance/${second.id}/`))
    const faction_line = row.slice(row.indexOf('wz-group-faction'))

    expect(faction_line).toMatch(new RegExp(`>${first.faction}</span>\\s*<span class="\\[ wz-group-pilots \\]"[^>]*>· ${first.pilots.toLocaleString('en-US')} characters</span>`))
    expect(row).not.toContain(' pilots</small>')
})

test('the phone overview opens with the month in one line, and a story only when there was one', async () => {
    const container = await AstroContainer.create()
    const overview = async (slug: string) => {
        const issue = get_issue(slug)!
        const html = await container.renderToString(WarzoneReportIssue, { props: { issue } })
        const doc = new DOMParser().parseFromString(html, 'text/html')
        return { issue, panel: doc.querySelector('.phone-report [role="tabpanel"]')! }
    }

    const amarr = await overview('yc128-11')
    expect(amarr.panel.textContent).toContain(amarr.issue.who_won)
    expect(amarr.panel.querySelector('[data-section="focus"]')).not.toBeNull()

    const caldari = await overview('gallente-caldari-yc128-11')
    expect(caldari.issue.focus).toBeFalsy()
    expect(caldari.panel.textContent).toContain(caldari.issue.who_won)
    expect(caldari.panel.querySelector('[data-section="focus"]')).toBeNull()
})

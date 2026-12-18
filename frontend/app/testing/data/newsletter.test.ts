import { existsSync } from 'node:fs'
import { join } from 'node:path'

import { describe, expect, it } from 'vitest'

import { get_issue, get_latest_issue, ISSUES } from '@/data/newsletter'
import type { NewsletterIssue } from '@/data/newsletter/types'

const PUBLIC_DIR = join(__dirname, '..', '..', 'public')

function local_images(issue: NewsletterIssue): string[] {
    const paths: string[] = []
    if (issue.lead_video) paths.push(issue.lead_video.thumbnail)
    for (const section of issue.sections) {
        if (section.kind === 'feature') paths.push(...(section.figures ?? []).map((figure) => figure.src))
        if (section.kind === 'hits') {
            paths.push(...(section.figures ?? []).map((figure) => figure.src))
            paths.push(...(section.figures_after_orders ?? []).map((figure) => figure.src))
        }
        if (section.kind === 'video') paths.push(section.video.thumbnail)
    }
    return paths
}

describe('newsletter issue registry', () => {
    it('lists yc128-12 as the latest issue', () => {
        expect(get_latest_issue().slug).toBe('yc128-12')
        expect(get_issue('yc128-10')?.permalink_path).toBe('/newsletter/yc128-10/')
        expect(get_issue('yc128-11')?.permalink_path).toBe('/newsletter/yc128-11/')
        expect(get_issue('yc128-12')?.permalink_path).toBe('/newsletter/yc128-12/')
        expect(ISSUES).toHaveLength(3)
    })

    it('returns undefined for an unknown slug', () => {
        expect(get_issue('yc128-99')).toBeUndefined()
    })
})

describe('newsletter issue content', () => {
    it.each(ISSUES.map((issue) => [issue.slug, issue] as const))('%s has unique section anchors', (_slug, issue) => {
        const ids = issue.sections.map((section) => section.id)
        expect(new Set(ids).size).toBe(ids.length)
    })

    it.each(ISSUES.map((issue) => [issue.slug, issue] as const))('%s ships every local image it references', (_slug, issue) => {
        for (const src of local_images(issue)) {
            expect(existsSync(join(PUBLIC_DIR, src)), src).toBe(true)
        }
    })

    it.each(ISSUES.map((issue) => [issue.slug, issue] as const))('%s keeps brief lists in full rows', (_slug, issue) => {
        // Two columns, or exactly three in one row.
        for (const section of issue.sections) {
            if (section.kind === 'hits') expect(section.items.length % 2 === 0 || section.items.length === 3, section.id).toBe(true)
        }
    })
})

describe('newsletter open chief seats', () => {
    const roles = ISSUES.flatMap((issue) => issue.sections.filter((section) => section.kind === 'roles').map((section) => [issue, section] as const))

    it('the December issue has a tribes section', () => {
        expect(roles.map(([issue]) => issue.slug)).toContain('yc128-12')
    })

    it.each(roles.map(([issue, section]) => [issue.slug, issue, section] as const))('%s counts the same open seats in its dek as in its tribes section', (_slug, issue, section) => {
        const open = section.tribes.flatMap((tribe) => tribe.groups).reduce((sum, group) => sum + group.seats.length, 0)
        expect(issue.dek).toContain(`${open} chief seats`)
    })

    it.each(roles.map(([issue, section]) => [issue.slug, section] as const))('%s lists each group once, with one or two different seats, linked to its Members tab', (_slug, section) => {
        const groups = section.tribes.flatMap((tribe) => tribe.groups)
        expect(new Set(groups.map((group) => group.group)).size).toBe(groups.length)
        for (const group of groups) {
            expect(group.seats.length, group.group).toBeGreaterThan(0)
            expect(new Set(group.seats).size, group.group).toBe(group.seats.length)
            expect(group.href, group.group).toMatch(/^\/alliance\/tribes\/\d+\/\d+\/members\/$/)
        }
    })

    it.each(roles.map(([issue, section]) => [issue.slug, section] as const))('%s has no empty changelog block', (_slug, section) => {
        for (const change of section.changes) expect(change.items.length, change.title).toBeGreaterThan(0)
    })
})

import { existsSync, readdirSync } from 'node:fs'
import { join } from 'node:path'

import { describe, expect, it } from 'vitest'

import { get_issue, get_latest_issue, ISSUES } from '@/data/newsletter'
import type { NewsletterIssue, NewsletterRolesSection } from '@/data/newsletter/types'
import { YC128_12 } from '@/data/newsletter/yc128-12'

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

    it('ships no December image the issue does not show', () => {
        const used = new Set([...local_images(YC128_12), YC128_12.share_image].map((src) => src.split('/').pop()))
        const folder = join(PUBLIC_DIR, 'images', 'newsletter', YC128_12.slug)
        expect(readdirSync(folder).filter((file) => !used.has(file))).toEqual([])
    })

    it('keeps brief lists in full rows: two columns, or exactly three in one row', () => {
        for (const issue of ISSUES) {
            for (const section of issue.sections) {
                if (section.kind === 'hits') expect(section.items.length % 2 === 0 || section.items.length === 3, `${issue.slug} ${section.id}`).toBe(true)
                if (section.kind === 'features') {
                    for (const block of section.blocks) {
                        const count = block.items?.length ?? 0
                        expect(count % 2 === 0 || count === 3, `${issue.slug} ${block.title}`).toBe(true)
                    }
                }
            }
        }
    })
})

describe('newsletter December features', () => {
    it('puts every new feature in one Features section, after the tribes', () => {
        const kinds = YC128_12.sections.map((section) => section.kind)
        expect(kinds).not.toContain('hits')
        const shipped = YC128_12.sections.filter((section) => section.kind === 'features' && section.id !== 'roadmap')
        expect(shipped).toHaveLength(1)
        const features = shipped[0]
        if (features?.kind !== 'features') throw new Error('December has no features section')
        expect(features.blocks.map((block) => block.title)).toEqual(['Fleets moved to our own Mumble', 'See enemy capitals before you undock', 'Small things that save you time'])
        expect(YC128_12.sections.indexOf(features)).toBe(kinds.indexOf('roles') + 1)
    })
})

describe('newsletter December roadmap', () => {
    const ids = YC128_12.sections.map((section) => section.id)
    const roadmap = YC128_12.sections.find((section) => section.id === 'roadmap')

    it('has a roadmap of what is being built now and what is next, just before the help section', () => {
        if (roadmap?.kind !== 'features') throw new Error('December has no roadmap section')
        expect(roadmap.toc_label).toBe('Roadmap')
        expect(roadmap.blocks.map((block) => block.kicker)).toEqual(['In the works', 'Up next'])
        for (const block of roadmap.blocks) expect(block.items?.length, block.kicker).toBeGreaterThan(0)
        expect(ids.indexOf('roadmap')).toBe(ids.indexOf('help') - 1)
    })

    it('links no roadmap item to a page, since none has shipped yet', () => {
        if (roadmap?.kind !== 'features') throw new Error('December has no roadmap section')
        for (const item of roadmap.blocks.flatMap((block) => block.items ?? [])) expect(item.href, item.title).toBeUndefined()
    })
})

describe('newsletter December FCs', () => {
    const rollup = YC128_12.sections.find((section) => section.kind === 'rollup')

    it('groups the December FCs by strategic, non-strategic and tribe fleets, adding up to the fleets flown', () => {
        if (rollup?.kind !== 'rollup') throw new Error('December has no fleets section')
        const groups = rollup.fc_groups ?? []
        expect(groups.map((group) => group.title)).toEqual(['Strategic fleets', 'Non-strategic fleets', 'Supply fleets'])
        const led = groups.flatMap((group) => group.fcs).reduce((sum, fc) => sum + fc.fleets, 0)
        expect(String(led)).toBe(rollup.stats[0]?.value)
        for (const group of groups) {
            const names = group.fcs.map((fc) => fc.character_name)
            expect(new Set(names).size, group.title).toBe(names.length)
        }
    })
})

describe('newsletter open chief seats', () => {
    const issue = YC128_12
    const section = issue.sections.find((candidate): candidate is NewsletterRolesSection => candidate.kind === 'roles')

    it('the December issue has a tribes section', () => {
        expect(section).toBeDefined()
    })

    it('counts the same open seats in the December dek as in its tribes section', () => {
        const open = section!.tribes.flatMap((tribe) => tribe.groups).reduce((sum, group) => sum + group.seats.length, 0)
        expect(issue.dek).toContain(`${open} chief seats`)
    })

    it('lists each group once, with one or two different seats, linked to its Members tab', () => {
        const groups = section!.tribes.flatMap((tribe) => tribe.groups)
        expect(new Set(groups.map((group) => group.group)).size).toBe(groups.length)
        for (const group of groups) {
            expect(group.seats.length, group.group).toBeGreaterThan(0)
            expect(new Set(group.seats).size, group.group).toBe(group.seats.length)
            expect(group.href, group.group).toMatch(/^\/alliance\/tribes\/\d+\/\d+\/members\/$/)
        }
    })

    it('has no empty changelog block', () => {
        for (const change of section!.changes) expect(change.items.length, change.title).toBeGreaterThan(0)
    })
})

describe('newsletter December war, voice and links', () => {
    const war = YC128_12.sections.find((section) => section.id === 'war')
    const features = YC128_12.sections.find((section) => section.kind === 'features')

    it('plays the war declaration cinematic post in the content viewer, with the new lede', () => {
        if (war?.kind !== 'feature') throw new Error('December has no war section')
        expect(war.lede).toBe('We’re at war in Providence! There have been two big nights so far, and thousands of kills. Got a gaming session? Come hang out with us in fleet!')
        expect(war.figures?.[0].post?.post_id).toBe(279)
        expect(war.cta?.links.map((link) => link.href)).not.toContain('https://www.youtube.com/watch?v=Ac0J9tuAY-g')
    })

    it('makes Mumble a card with the voice page and the Mumble guide as buttons', () => {
        if (features?.kind !== 'features') throw new Error('December has no features section')
        const mumble = features.blocks[0]
        expect(mumble.items).toBeUndefined()
        expect(mumble.text).toBeTruthy()
        expect(mumble.cta?.links.map((link) => link.href)).toEqual(['/voice/', '/learning/guides/mumble-guide/'])
    })

    it('links each small feature to its page, with no account button', () => {
        if (features?.kind !== 'features') throw new Error('December has no features section')
        const also_new = features.blocks[2]
        expect(also_new.cta).toBeUndefined()
        const unlinked = (also_new.items ?? []).filter((item) => !item.href).map((item) => item.title)
        expect(unlinked).toEqual(['Faster and safer'])
    })

    it('signs off with BearThatCares', () => {
        expect(YC128_12.footer.thanks).toBe('BearThatCares')
    })
})

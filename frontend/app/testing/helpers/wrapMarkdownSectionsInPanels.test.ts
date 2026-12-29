import { describe, expect, it } from 'vitest'

import {
    parseMarkdownWithSections,
    split_guide_tables,
    wrapMarkdownSectionsInPanels,
} from '@helpers/pageProgress/markdown'

describe('wrapMarkdownSectionsInPanels', () => {
    it('wraps tagged h2 sections into guide-md panels', () => {
        const html = parseMarkdownWithSections(`## Overview

Hello.

## Systems

World.
`)
        const wrapped = wrapMarkdownSectionsInPanels(html)

        expect(wrapped).toContain('class="guide-md-section guide-md-panel"')
        expect(wrapped).toContain('id="overview" data-section-id="overview"')
        expect(wrapped).toContain('id="systems" data-section-id="systems"')
        expect(wrapped).toContain('class="guide-md-section__title">Overview</h2>')
        expect(wrapped).not.toMatch(/<h2[^>]*data-section-id=/)
    })

    it('gives each section a closed row for phones when asked, and keeps its heading for wide screens', () => {
        const html = parseMarkdownWithSections('Lead-in\n\n## Site *rewards*\n\nPoints.\n\n## Systems\n\nWorld.\n')
        const doc = new DOMParser().parseFromString(wrapMarkdownSectionsInPanels(html, { folds: true }), 'text/html')
        const folds = [...doc.querySelectorAll('section[data-fold]')]

        expect(folds).toHaveLength(2)
        const button = folds[0].querySelector('[data-fold-button]')!
        const body = folds[0].querySelector('[data-fold-body]')!
        expect(button.textContent).toBe('Site rewards')
        expect(button.getAttribute('aria-expanded')).toBe('false')
        expect(button.getAttribute('aria-controls')).toBe(body.id)
        expect(body.textContent).toContain('Points.')
        expect(folds[0].querySelector('[data-fold-title]')?.textContent).toBe('Site rewards')
        expect(doc.querySelector('[data-fold] ~ p, [data-fold] .guide-md-preamble')).toBeNull()
        expect(wrapMarkdownSectionsInPanels(html)).not.toContain('data-fold')
    })

    it('preserves preamble before the first section', () => {
        const html = '<p>Lead-in</p>\n<h2 id="overview" data-section-id="overview">Overview</h2>\n<p>Body</p>\n'
        const wrapped = wrapMarkdownSectionsInPanels(html)

        expect(wrapped).toContain('class="guide-md-preamble"')
        expect(wrapped).toContain('Lead-in')
        expect(wrapped).toContain('data-section-id="overview"')
    })

    it('splits a guide at its tables, each named after the heading above it, and loses nothing', () => {
        const table = '| Ship | ISK |\n| --- | --- |\n| Rifter | 1M |\n'
        const markdown = `${table}\n## The "short" *answer*\n\n${table}\n### Ships & fits\n\n${table}\nLast words.\n`
        const html = wrapMarkdownSectionsInPanels(parseMarkdownWithSections(markdown))
        const parts = split_guide_tables(html)
        const tables = parts.filter((part) => part.table_label)

        expect(parts.map((part) => part.html).join('')).toBe(html)
        expect(tables.map((part) => part.table_label)).toEqual(['Table', 'The "short" answer table', 'Ships & fits table'])
        expect(tables.every((part) => /^<table>[\s\S]*<\/table>$/.test(part.html))).toBe(true)
        expect(split_guide_tables('')).toEqual([])
        expect(split_guide_tables('<p>No table.</p>')).toEqual([{ html: '<p>No table.</p>' }])
    })
})

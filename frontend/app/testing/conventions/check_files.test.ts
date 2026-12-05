// The edit hook's per-file check (check_files.ts) applies the ratchet's rules and baseline.

import { describe, expect, it } from 'vitest'

import { check } from './check_files'

const file = (text: string) => ({ path: 'src/components/blocks/Fixture.astro', text })
const HEX = '---\n---\n<div class="a"></div>\n<style>.a { color: #fff; border-color: #000 }</style>\n'

describe('check_files', () => {
    it('reports a ratchet rule over the file baseline, with the rule and the line', () => {
        const [report, ...rest] = check([file(HEX)], {})
        expect(rest).toEqual([])
        expect(report).toMatch(/^hex_colour: /)
        expect(report).toContain('src/components/blocks/Fixture.astro:4')
    })

    it('stays quiet while the file is within its baseline', () => {
        expect(check([file(HEX)], { hex_colour: { 'src/components/blocks/Fixture.astro': 2 } })).toEqual([])
    })

    it('says how many hits the baseline allows when a file goes over it', () => {
        const [report] = check([file(HEX)], { hex_colour: { 'src/components/blocks/Fixture.astro': 1 } })
        expect(report).toContain('(2 hits, 1 allowed)')
    })

    it('passes a file that follows the rules', () => {
        expect(check([file('---\n---\n<div class="a"></div>\n<style>.a { color: var(--highlight) }</style>\n')], {})).toEqual([])
    })
})

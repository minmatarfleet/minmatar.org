import { expect, test } from 'vitest'

import { corporation_returned_section, corporation_settings_groups } from '@helpers/corporations/settings_nav'
import { i18n } from '@helpers/i18n'

const { t } = i18n(new URL('https://my.minmatar.org/admin/'))

const items = (search = '', requirements: unknown[] | null = null) => corporation_settings_groups(t, (path) => path, {
    corporation: { corporation_id: 98726134, corporation_name: 'Rattini Tribe', requirements },
    params: new URLSearchParams(search),
    href: (section) => `?section=${section}`,
}).flatMap((group) => group.items)
const item = (id: string, ...args: Parameters<typeof items>) => items(...args).find((entry) => entry.id === id)

test('coming back from Reddit or the Discord bot opens the section that says how it went', () => {
    expect(corporation_returned_section(new URLSearchParams('reddit_error=denied'))).toBe('reddit')
    expect(corporation_returned_section(new URLSearchParams('discord_bot=ok'))).toBe('discord')
    expect(corporation_returned_section(new URLSearchParams('section=page'))).toBeNull()
})

test('each section loads its partial for this corporation, with the answer it came back with', () => {
    expect(item('requirements')).toMatchObject({ href: '?section=requirements' })
    expect(item('requirements')?.url).toContain('corporation_id=98726134')
    expect(item('reddit', 'reddit_error=denied')?.url).toContain('reddit_error=denied')
    expect(item('requirements', 'reddit_error=denied')?.url).not.toContain('reddit_error')
})

test('requirements say so when there are none', () => {
    expect(item('requirements')?.flag).toBeTruthy()
    expect(item('requirements', '', [{}])?.flag).toBeUndefined()
})

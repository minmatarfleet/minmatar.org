// Fixtures for Corporation applications > Links. Made-up pilots and counts.
import type { NamedLink } from '@dtypes/api.minmatar.org'

export const named_link = (link: Partial<NamedLink>): NamedLink => ({
    code: 'k7m2xq',
    name: 'r/evejobs, Dec 23',
    place: 'evejobs',
    url: `https://my.minmatar.org/go/${link.code ?? 'k7m2xq'}/quiz`,
    made_by: 'Mira Tash',
    created_at: '2026-12-23T18:00:00Z',
    opened: 0,
    finished: 0,
    applied: 0,
    accepted: 0,
    matched: [],
    ...link,
})

export const quiz_links: NamedLink[] = [
    named_link({
        opened: 60,
        finished: 45,
        applied: 8,
        accepted: 5,
        matched: [
            { corporation_id: 98741376, corporation_name: 'Soltech Armada', pilots: 14 },
            { corporation_id: 98530454, corporation_name: 'Rattini Tribe', pilots: 12 },
            { corporation_id: 98726134, corporation_name: 'Minmatar Fleet Academy', pilots: 11 },
            { corporation_id: 98838663, corporation_name: 'Minmatar Extraction Company', pilots: 8 },
        ],
    }),
    named_link({ code: 'apply', name: 'Typing "apply" in #public', place: 'discord', made_by: null, opened: 40, finished: 0, applied: 6, accepted: 4 }),
    named_link({ code: 'fr4m9t', name: 'EVE forums, our own thread', place: 'forums', opened: 20, finished: 12, applied: 3, accepted: 2 }),
    named_link({ code: 'r4hw9t', name: 'Jorn Vask', place: 'pilot', opened: 1, finished: 1, applied: 1, accepted: 1 }),
    named_link({ code: 'x3hn8e', name: 'r/eve, holiday roam video', place: 'eve', opened: 30, finished: 22, applied: 1 }),
    named_link({ code: 'p8vn3d', name: 'Fanfest flyer', place: 'other' }),
]

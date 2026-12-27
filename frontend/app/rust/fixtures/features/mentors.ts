import type { MentorRequest } from '@dtypes/api.minmatar.org'

const person = (name: string, character_id: number) => ({
    user_id: character_id,
    name,
    character_id,
    portrait: '',
    corp: 'FL33T',
    corporation_id: 98726134,
    discord_handle: name.toLowerCase().replace(' ', '.'),
    discord_id: `90000000000${character_id}`,
})

/** Eskil Brandt asks Torvald Ironside for a class. Both are invented. */
export const mentor_request = (overrides: Partial<MentorRequest> = {}) => ({
    id: 1,
    status: 'asked',
    mentor_class: { id: 1, slug: 'fleet-basics', title: 'Fleet basics', minutes: 60, where: 'voice', status: 'published', cover_image_url: '' },
    pilot: person('Eskil Brandt', 2112625428),
    mentor: person('Torvald Ironside', 93672441),
    mentor_id: 7,
    note: '',
    starts_at: null,
    bring: '',
    created_at: '2026-12-20T18:00:00Z',
    answered_at: null,
    availability: { weekday_brackets: ['USTZ'], weekend_brackets: ['USTZ'], days: [0, 1, 2, 3, 4, 5, 6] },
    passed_from_name: '',
    answer_text: 'In about a day',
    pilot_rating: '',
    mentor_outcome: '',
    can_give_feedback: false,
    calendar: null,
    ...overrides,
}) as MentorRequest

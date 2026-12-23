import { expect, test, vi } from 'vitest'

import { get_associates_data } from '@helpers/pages/associates'
import { get_corporations_list, get_user_corporation_id, get_corporations_list_auth } from '@helpers/fetching/corporations'

vi.mock('@helpers/fetching/corporations')

const associate = (corporation_name: string, member_count: number, trial = false) => ({
    corporation_id: member_count,
    corporation_name,
    alliance_id: 99012009,
    alliance_name: 'Minmatar Fleet Associates',
    corporation_type: 'associate' as const,
    active: true,
    status: 'unauth' as const,
    member_count,
    trial,
})

test('the associates are listed largest first, with trials last', async () => {
    vi.mocked(get_corporations_list).mockResolvedValue([
        associate('Trial', 300, true),
        associate('Small', 27),
        associate('Large', 188),
    ])

    const { corporations } = await get_associates_data(null, 'en', null)

    expect(corporations?.map((item) => item.corporation_name)).toEqual(['Large', 'Small', 'Trial'])
})

test("the viewer's own corporation comes first", async () => {
    vi.mocked(get_user_corporation_id).mockResolvedValue(4)
    vi.mocked(get_corporations_list_auth).mockResolvedValue([associate('Large', 188), associate('Mine', 4), associate('Small', 27)])

    const { corporations } = await get_associates_data('token', 'en', 1)

    expect(corporations?.map((item) => item.corporation_name)).toEqual(['Mine', 'Large', 'Small'])
})

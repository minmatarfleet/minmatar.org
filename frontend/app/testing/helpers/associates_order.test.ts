import { expect, test, vi } from 'vitest'

import { get_associates_data } from '@helpers/pages/associates'
import { get_corporations_list } from '@helpers/fetching/corporations'

vi.mock('@helpers/fetching/corporations')

test('the associates are listed largest first, with trials last', async () => {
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
    vi.mocked(get_corporations_list).mockResolvedValue([
        associate('Trial', 300, true),
        associate('Small', 27),
        associate('Large', 188),
    ])

    const { corporations } = await get_associates_data(null, 'en', null)

    expect(corporations?.map((item) => item.corporation_name)).toEqual(['Large', 'Small', 'Trial'])
})

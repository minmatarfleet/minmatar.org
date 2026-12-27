import type { MentorsMe } from '@dtypes/api.minmatar.org'
import { get_mentors_me } from '@helpers/api.minmatar.org/mentors'
import { get_request_user } from '@helpers/request_user'

/** What the pilot can do with mentors, for the Learning Center tabs. Null for a visitor, or without an answer: the tabs are then the plain four. */
export async function get_learning_mentor(context: Parameters<typeof get_request_user>[0]): Promise<MentorsMe | null> {
    const { auth_token, user } = get_request_user(context)
    return auth_token && user ? get_mentors_me(auth_token).catch(() => null) : null
}

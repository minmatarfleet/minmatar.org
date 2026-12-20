import type {
    PublishingCopy,
    PublishingDone,
    PublishingSetup,
    PublishingSetupTest,
    PublishingStatus,
    PublishingSubmission,
    PublishingSubmissionCreated,
    PublishingSubmissionRequest,
    PublishingStory,
    PublishingStoryApproval,
    PublishingStoryDone,
    PublishingTikTokCreator,
    PublishingSchedule,
    PublishingOut,
} from '@dtypes/api.minmatar.org'
import { api_request } from '@helpers/api.minmatar.org/client'

// Member media publishing (#3607). A refused action throws with the API's
// sentence as its message and the status as its cause.
const API_ENDPOINT = `${import.meta.env.API_URL}/api/publishing`

export async function get_publishing_status(access_token: string) {
    return await api_request<PublishingStatus>(`${API_ENDPOINT}/status`, {
        token: access_token,
    })
}

export async function create_submission(access_token: string, payload: PublishingSubmissionRequest) {
    return await api_request<PublishingSubmissionCreated>(`${API_ENDPOINT}/submissions`, {
        method: 'POST',
        token: access_token,
        body: payload,
    })
}

export async function mark_uploaded(access_token: string, submission_id: number) {
    return await api_request<PublishingDone>(`${API_ENDPOINT}/submissions/${submission_id}/uploaded`, {
        method: 'POST',
        token: access_token,
    })
}

export async function get_my_submissions(access_token: string) {
    return await api_request<PublishingSubmission[]>(`${API_ENDPOINT}/submissions/mine`, {
        token: access_token,
    })
}

export async function get_stories(access_token: string) {
    return await api_request<PublishingStory[]>(`${API_ENDPOINT}/stories`, {
        token: access_token,
    })
}

/** The TikTok account as it may post now, for the approve form's
 * direct-post choices; direct is false while clips go to the drafts. */
export async function get_tiktok_creator(access_token: string) {
    return await api_request<PublishingTikTokCreator>(`${API_ENDPOINT}/tiktok/creator`, {
        token: access_token,
    })
}

export type StoryAction = 'approve' | 'send-back' | 'move' | 'pull-back'

/** One decision on a whole story (#3654). approve takes every channel's
 * switch, time and copy; send-back a note; move the new time. */
export async function decide_story(
    access_token: string,
    story_id: number,
    action: StoryAction,
    body: PublishingStoryApproval | { note: string } | { scheduled_for: string } | null = null,
) {
    return await api_request<PublishingStoryDone>(`${API_ENDPOINT}/stories/${story_id}/${action}`, {
        method: 'POST',
        token: access_token,
        ...(body && { body: body }),
    })
}

/** One week from Monday `week` (YYYY-MM-DD, EVE time); this week without it. */
export async function get_schedule(access_token: string, week: string | null = null) {
    const query = week ? `?week=${encodeURIComponent(week)}` : ''
    return await api_request<PublishingSchedule>(`${API_ENDPOINT}/schedule${query}`, {
        token: access_token,
    })
}

export async function get_out(access_token: string) {
    return await api_request<PublishingOut>(`${API_ENDPOINT}/out`, {
        token: access_token,
    })
}

export type ApprovalAction = 'make-public' | 'discard' | 'retry' | 'posted'

export type PublishingPlatform = 'youtube' | 'instagram' | 'tiktok'

/** One approver decision. approve takes the final copy; deny and discard a
 * note; posted the TikTok post's link. */
export async function decide_submission(
    access_token: string,
    submission_id: number,
    action: ApprovalAction,
    body: PublishingCopy | { note: string } | { url: string } | null = null,
) {
    return await api_request<PublishingDone>(`${API_ENDPOINT}/submissions/${submission_id}/${action}`, {
        method: 'POST',
        token: access_token,
        ...(body && { body: body }),
    })
}

export async function get_publishing_setup(access_token: string) {
    return await api_request<PublishingSetup>(`${API_ENDPOINT}/setup`, {
        token: access_token,
    })
}

export async function test_setup_step(access_token: string, step: string) {
    return await api_request<PublishingSetupTest>(`${API_ENDPOINT}/setup/test/${encodeURIComponent(step)}`, {
        method: 'POST',
        token: access_token,
    })
}

export async function save_publishing_channels(
    access_token: string,
    youtube_channel_id: string,
    instagram_channel_id: string,
    tiktok_channel_id: string,
    news_channel_id: string | null = null,
) {
    return await api_request<PublishingSetup>(`${API_ENDPOINT}/setup/discord`, {
        method: 'PUT',
        token: access_token,
        body: { youtube_channel_id, instagram_channel_id, tiktok_channel_id, news_channel_id },
    })
}

export async function unlink_platform(access_token: string, platform: PublishingPlatform) {
    return await api_request<PublishingSetupTest>(`${API_ENDPOINT}/credentials/${platform}`, {
        method: 'DELETE',
        token: access_token,
    })
}

/** Browser-navigation URL that starts signing in to YouTube, Instagram or TikTok. */
export function publishing_connect_url(api_url: string, platform: PublishingPlatform, access_token: string) {
    return `${api_url}/api/publishing/connect/${platform}?token=${encodeURIComponent(access_token)}`
}

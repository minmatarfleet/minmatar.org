import type { ActiveSurvey, ChangelogEntry, SurveyCampaign } from '@dtypes/survey'
import {
    create_campaign,
    get_active_survey,
    get_changelog,
    get_corp_progress,
    list_campaigns,
    update_campaign,
} from '@helpers/api.minmatar.org/surveys'

/**
 * What the surveys page shows, for /surveys/ and for Admin's Surveys
 * (/admin/surveys/). Runs the managers' create, open and close first, when
 * the page was posted to.
 */
export async function load_surveys_page(request: Request, auth_token: string, can_manage: boolean) {
    let action_error: string | null = null

    // Leadership actions (create / open / close) handled inline — no separate page.
    if (request.method === 'POST' && can_manage) {
        try {
            const data = await request.formData()
            const action = data.get('action')
            if (action === 'create') {
                await create_campaign(auth_token, {
                    year: parseInt(data.get('year') as string),
                    quarter: parseInt(data.get('quarter') as string),
                    open_now: data.get('open_now') === 'on',
                })
            } else if (action === 'set_status') {
                await update_campaign(
                    auth_token,
                    parseInt(data.get('campaign_id') as string),
                    { status: data.get('status') as string },
                )
            }
        } catch (error: any) {
            action_error = error?.message || 'Action failed.'
        }
    }

    let active: ActiveSurvey | null = null
    let changelog: ChangelogEntry[] = []
    let campaigns: SurveyCampaign[] = []
    let data_fetching_error: any

    try {
        active = await get_active_survey(auth_token)
    } catch (error) {
        data_fetching_error = error
    }
    if (active?.campaign) {
        try {
            changelog = await get_changelog(auth_token, active.campaign.id)
        } catch (error) {
            console.error('survey changelog fetch failed', error)
        }
    }
    if (can_manage) {
        try {
            campaigns = await list_campaigns(auth_token)
        } catch (error) {
            console.error('campaign list fetch failed', error)
        }
    }

    // Cards to render: leadership sees every campaign; members see the active one.
    const cards: SurveyCampaign[] = can_manage
        ? campaigns
        : active?.campaign
          ? [active.campaign]
          : []

    // Current quarter, for the "create this quarter's survey" prompt.
    const now = new Date()
    const current_year = now.getFullYear()
    const current_quarter = Math.floor(now.getMonth() / 3) + 1
    const has_current_quarter = campaigns.some(
        (c) => c.year === current_year && c.quarter === current_quarter,
    )

    // Per-corp fill-out progress for open campaigns (leadership only).
    const progress: Record<number, any> = {}
    if (can_manage) {
        for (const c of cards) {
            if (c.status !== 'open') continue
            try {
                progress[c.id] = await get_corp_progress(auth_token, c.id)
            } catch (error) {
                console.error('corp progress fetch failed', error)
            }
        }
    }

    return {
        action_error,
        active,
        changelog,
        cards,
        current_year,
        current_quarter,
        has_current_quarter,
        progress,
        data_fetching_error,
    }
}

export type SurveysPageData = Awaited<ReturnType<typeof load_surveys_page>>

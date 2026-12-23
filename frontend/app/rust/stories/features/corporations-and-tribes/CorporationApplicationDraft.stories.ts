import { expect, waitFor, within } from 'storybook/test'
import CorporationApplicationDraft from '@components/blocks/CorporationApplicationDraft.astro'
import { corporation_page } from '../../../fixtures/features/corporation_page'
import { application_drafts_key } from '@helpers/corporations/application_drafts'

const USER = 7
const CORPORATION = corporation_page().corporation_id

export default {
    title: 'Features/Corporations and tribes/CorporationApplicationDraft',
    component: CorporationApplicationDraft,
    parameters: {
        docs: {
            description: {
                component: "\"Application not sent\", above the tabs of a corporation's page, for a pilot who left the form with answers in it. The answers are in the browser only (`application_drafts.ts`), so it shows once the script finds them.",
            },
        },
    },
    argTypes: {
        corporation_id: { control: 'number' },
        user_id: { control: 'number', description: 'Drafts are kept per pilot.' },
        href: { control: 'text', description: 'The form, past the requirements.' },
    },
    args: { corporation_id: CORPORATION, user_id: USER, href: '/alliance/corporations/rattini-tribe/apply/#about-you' },
}

type Play = { canvasElement: HTMLElement }

const keep = (drafts: object) => () => {
    localStorage.setItem(application_drafts_key(USER), JSON.stringify({ drafts, last: null }))
}

// The answers are put in the browser before it renders, which only the browser run does.
export const Kept = {
    tags: ['browser'],
    beforeEach: keep({ [CORPORATION]: { answers: {}, left: 1 } }),
    play: async ({ canvasElement }: Play) => {
        await waitFor(() => expect(within(canvasElement).getByText("We kept your answers. There's 1 left.")).toBeVisible())
        await expect(within(canvasElement).getByRole('link', { name: 'Finish it' })).toBeVisible()
    },
}

export const NothingKept = {
    beforeEach: keep({}),
    play: async ({ canvasElement }: Play) => {
        await waitFor(() => expect(canvasElement.querySelector('.application-draft')).not.toBeVisible())
    },
}

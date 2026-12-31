import { expect, within } from 'storybook/test'
import CorporationApplicationItem from '@components/blocks/CorporationApplicationItem.astro'
import {
    application_accepted,
    application_corporation,
    application_orphan,
    application_rejected_orphan,
    application_pending,
    application_second,
} from '../../../fixtures/features/corporations-and-tribes'
import { eve_day_short } from '@helpers/date'

export default {
    title: 'Features/Corporations and tribes/CorporationApplicationItem',
    component: CorporationApplicationItem,
    // The item binds its root id to `id`, which the parent block's x-data supplies per application.
    decorators: [(Story: () => string) => `<div x-data="{ id: 'corporation-application-item-1' }">${Story()}</div>`],
    parameters: {
        docs: {
            description: {
                component: [
                    'One pending application in the recruiter view of a corporation (`/alliance/corporations/applications/`): the applicant\'s badge with their current corporation, and a button to open the application.',
                    'An application whose character no longer resolves (id 0) is named by its id ("Application #4414") and still has View, plus a Deny button that opens a confirm dialog posting to a partial.',
                    'A decided application (accepted or rejected, on the records page) shows its outcome and the date it was decided, and only View: there is nothing left to deny.',
                ].join('\n\n'),
            },
        },
    },
    argTypes: {
        application: { control: 'object' },
        corporation: { control: 'object', description: 'The corporation being applied to.' },
    },
    args: { application: application_pending, corporation: application_corporation },
}

export const PendingApplication = {
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText("Kel'dar Atram")).toBeVisible()
        await expect(canvas.getByText('Minmatar Fleet Academy')).toBeVisible()
        const view = canvas.getByRole('link', { name: 'View application' })
        await expect(view.getAttribute('href')).toContain('/alliance/corporations/application/98726134/4412')
        await expect(canvas.queryByRole('button', { name: 'Deny' })).toBeNull()
    },
}

export const FromNpcUniversity = {
    args: { application: application_second },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText('Vaska Tennen')).toBeVisible()
        await expect(canvas.getByText('University of Caille')).toBeVisible()
        await expect(canvas.getByRole('link', { name: 'View application' }).getAttribute('href')).toContain('/4413')
    },
}

export const PilotGoneShowsIdAndView = {
    name: 'Pilot gone: named by id, View and Deny',
    args: { application: application_orphan },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText('Application #4414')).toBeVisible()
        await expect(canvas.queryByText('University of Caille')).toBeNull()
        await expect(canvas.getByRole('link', { name: 'View application' }).getAttribute('href')).toContain('/4414')
        await expect(canvas.getByRole('button', { name: 'Deny' })).toBeVisible()
    },
}

export const DecidedShowsOutcomeAndDate = {
    name: 'Decided: outcome and date, no Deny',
    args: { application: application_accepted },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText('Accepted')).toBeVisible()
        await expect(canvas.getByText(`Decided ${eve_day_short('en', '2026-11-04')}`)).toBeVisible()
        await expect(canvas.getByRole('link', { name: 'View application' }).getAttribute('href')).toContain('/4380')
        await expect(canvas.queryByRole('button', { name: 'Deny' })).toBeNull()
    },
}

export const RejectedPilotGone = {
    name: 'Rejected, pilot gone: no Deny',
    args: { application: application_rejected_orphan },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText('Rejected')).toBeVisible()
        await expect(canvas.getByText('Application #4371')).toBeVisible()
        await expect(canvas.getByText(`Decided ${eve_day_short('en', '2026-10-30')}`)).toBeVisible()
        await expect(canvas.queryByRole('button', { name: 'Deny' })).toBeNull()
    },
}

import { expect, userEvent, within } from 'storybook/test'
import MembershipReview from '@components/blocks/MembershipReview.astro'
import {
    membership_review_member,
    membership_review_open,
    membership_review_request,
} from '../../../fixtures/features/corporations-and-tribes'

export default {
    title: 'Features/Corporations and tribes/MembershipReview',
    component: MembershipReview,
    parameters: {
        docs: {
            description: {
                component: [
                    "One pilot on a tribe group's membership page (`/alliance/tribes/<tribe>/<group>/members/`, chiefs only): who they are, Approve and Deny (or Mark inactive and Remove for a member), then tabs.",
                    'A request shows Qualifications (every required hull on the account and where it is, every required skill per character, the trial rule), Background (characters, activity against their own corp over 90 days, the trial week by week) and History. A member shows Capabilities, Activity (in the group, then in the alliance) and History. History is left out when empty.',
                ].join('\n\n'),
            },
        },
    },
    argTypes: {
        review: { control: 'object', description: 'MembershipReview from the review API.' },
        tribe_id: { control: 'number' },
        group_id: { control: 'number' },
        action_url: { control: 'text', description: 'The review partial for this pilot; actions add `&action=`.' },
    },
    args: {
        review: membership_review_request,
        tribe_id: 1,
        group_id: 3,
        action_url: '/partials/tribe_group_membership_review_component/?tribe_id=1&group_id=3&membership_id=9102',
    },
}

export const Request = {
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('heading', { name: membership_review_request.character_name })).toBeVisible()
        await expect(canvas.getByText('Waiting 19 days')).toBeVisible()
        await expect(canvas.getByRole('tab', { name: /Qualifications/ })).toBeVisible()
        await expect(canvas.getByText('Naglfar on staging')).toBeVisible()
        // The hull in Jita is listed but doesn't count.
        await expect(canvas.getByText('Jita IV - Moon 4 - Caldari Navy Assembly Plant')).toBeVisible()
        await expect(canvas.getByText('II · short')).toBeVisible()
        await expect(canvas.getByRole('button', { name: 'Approve' })).toBeVisible()
        await expect(canvas.getByRole('button', { name: 'Deny' })).toBeVisible()
    },
}

export const RequestBackground = {
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const canvas = within(canvasElement)
        await userEvent.click(canvas.getByRole('tab', { name: /Background/ }))
        await expect(await canvas.findByText('Laz Scout')).toBeVisible()
        await expect(canvas.getByText('vs Soltech Armada full members, last 90 days')).toBeVisible()
        await expect(canvas.getByText('43 days · corp average 52')).toBeVisible()
        await expect(canvas.getByText('23 of 25')).toBeVisible()
    },
}

export const Member = {
    args: { review: membership_review_member },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText('Member for 66 days')).toBeVisible()
        await expect(canvas.getByRole('tab', { name: /Capabilities/ })).toBeVisible()
        await expect(canvas.getByRole('button', { name: 'Mark inactive' })).toBeVisible()
        await expect(canvas.getByRole('button', { name: 'Remove' })).toBeVisible()
        await userEvent.click(canvas.getByRole('tab', { name: /Activity/ }))
        await expect(await canvas.findByText('In Dreads')).toBeVisible()
        await expect(canvas.getByText('In the alliance')).toBeVisible()
    },
}

export const NoRequirementsNoHistory = {
    args: { review: membership_review_open },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText('No requirements')).toBeVisible()
        await expect(canvas.queryByRole('tab', { name: /History/ })).toBeNull()
    },
}

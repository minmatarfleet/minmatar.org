import { expect, userEvent, waitFor, within } from 'storybook/test'
import FleetScouting from '@components/blocks/FleetScouting.astro'
import * as fixtures from '../../../fixtures/features/fleet_scouting'

export default {
    title: 'Features/Fleets/FleetScouting',
    component: FleetScouting,
    parameters: {
        docs: {
            description: {
                component: 'The Scouting tab of an upcoming fleet. The FC picks what Recon watches and reads what they found; a scout takes one, pastes Local and sends it. From seven waiting rows up, locations lose their picture and rows pair up.',
            },
        },
    },
    argTypes: {
        scouting: { control: 'object', description: 'What was asked and found, and what this viewer may do (FleetScouting).' },
        refusal: { control: 'text', description: 'Why the last button did nothing, e.g. someone else took it.' },
    },
    args: { scouting: fixtures.nothing_asked },
}

type Play = { canvasElement: HTMLElement }

export const FcAsks = {
    play: async ({ canvasElement }: Play) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('heading', { name: 'What should Recon watch?' })).toBeVisible()
        await userEvent.click(canvas.getByRole('checkbox', { name: /Siseide/ }))
        await expect(canvas.getByRole('checkbox', { name: /Siseide/ })).toBeChecked()
        await expect(canvas.getByText('Fortizar, armor timer 18:45')).toBeVisible()
    },
}

export const FcAsksForMore = {
    args: { scouting: fixtures.just_asked },
    play: async ({ canvasElement }: Play) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('heading', { name: '3 without a scout' })).toBeVisible()
        await userEvent.click(await canvas.findByRole('button', { name: 'Ask for more' }))
        await waitFor(() => expect(canvas.getByRole('button', { name: 'Ask Recon' })).toBeVisible())
    },
}

export const FcReads = {
    args: { scouting: fixtures.fc_reads },
    play: async ({ canvasElement }: Play) => {
        const siseide = within(within(canvasElement).getByRole('article', { name: 'Siseide' }))
        await expect(siseide.getByText('of 231 in Local')).toBeVisible()
        await expect(siseide.getByRole('list', { name: 'Hostiles over time, EVE time' })).toBeVisible()
        await expect(siseide.getByRole('button', { name: 'See all 231 pilots' })).toBeVisible()
        // One count is no change.
        const auga = within(within(canvasElement).getByRole('article', { name: 'Auga' }))
        await expect(auga.queryByRole('list', { name: 'Hostiles over time, EVE time' })).toBeNull()
    },
}

export const ReconOpens = {
    args: { scouting: fixtures.recon_opens },
    play: async ({ canvasElement }: Play) => {
        const canvas = within(canvasElement)
        await expect(canvas.getAllByRole('button', { name: /^Take / })).toHaveLength(3)
        await expect(canvas.queryByRole('button', { name: /^Stop asking/ })).toBeNull()
    },
}

export const ReconReports = {
    args: { scouting: fixtures.recon_reports },
    play: async ({ canvasElement }: Play) => {
        const canvas = within(canvasElement)
        await expect(within(canvas.getByRole('form', { name: 'Report on Siseide' })).queryByLabelText('Where are they?')).toBeNull()
        await expect(within(canvas.getByRole('form', { name: 'Report on Fraternity.' })).getByLabelText('Where are they?')).toBeVisible()
    },
}

export const ReconSendsAnUpdate = {
    args: { scouting: fixtures.recon_sent },
    play: async ({ canvasElement }: Play) => {
        const canvas = within(canvasElement)
        await userEvent.click(await canvas.findByRole('button', { name: 'Send an update' }))
        await waitFor(() => expect(canvas.getByRole('textbox', { name: 'Paste Local' })).toBeVisible())
    },
}

export const CapitalsWait = {
    args: { scouting: fixtures.capitals_asked },
    play: async ({ canvasElement }: Play) => {
        const card = within(within(canvasElement).getByRole('article', { name: 'Capitals, Fraternity.' }))
        await expect(card.getByText('Waiting for a scout')).toBeVisible()
        await expect(card.getByText('in Siseide last time')).toBeVisible()
        await expect(card.getByText(/^Clear the Siseide plex/)).toBeVisible()
        await expect(card.getByRole('button', { name: 'Stop asking for Capitals, Fraternity.' })).toBeVisible()
        await expect(card.queryByRole('button', { name: /^See/ })).toBeNull()
    },
}

export const CapitalsCounted = {
    args: { scouting: fixtures.capitals_counted },
    play: async ({ canvasElement }: Play) => {
        const canvas = within(canvasElement)
        const cards = canvas.getAllByRole('article')
        await expect(cards[0]).toHaveAccessibleName('Capitals, Fraternity.')
        const card = within(cards[0])
        await expect(card.getByText('capital pilots in Siseide')).toBeVisible()
        await expect(card.getByText('of 104 active')).toBeVisible()
        await expect(card.getByText('Now')).toBeVisible()
        await expect(card.getByText('Super')).toBeVisible()
        await expect(card.getByRole('button', { name: 'See all 14 pilots' })).toBeVisible()
        await expect(card.getByRole('link', { name: 'All their capital pilots' })).toHaveAttribute('href', expect.stringContaining('/universe/affiliations/alliance/99003581/#capitals'))
    },
}

export const ReconCountsCapitals = {
    args: { scouting: fixtures.capitals_taken },
    play: async ({ canvasElement }: Play) => {
        const canvas = within(canvasElement)
        const form = within(canvas.getByRole('form', { name: 'Report on Capitals, Fraternity.' }))
        await expect(form.getByLabelText('Where are they?')).toBeVisible()
        await expect(form.getByRole('button', { name: 'No sign of them' })).toBeVisible()
        await expect(canvas.queryByRole('article')).toBeNull()
    },
}

export const NobodyThere = {
    args: { scouting: fixtures.nobody_there },
    play: async ({ canvasElement }: Play) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText('Nobody there')).toBeVisible()
        await expect(canvas.getByText('No sign of them')).toBeVisible()
        await expect(canvas.getAllByText("EVE didn't answer, so sides aren't known.")).toHaveLength(2)
        // Nobody knows whether the group is among them, so it isn't "no sign".
        await expect(within(canvas.getByRole('article', { name: 'Pandemic Horde' })).getByText('40')).toBeVisible()
    },
}

export const ManyAsked = {
    args: { scouting: fixtures.many_asked },
    play: async ({ canvasElement }: Play) => {
        await expect(within(canvasElement).getByRole('heading', { name: '12 without a scout' })).toBeVisible()
        await expect(canvasElement.querySelector('.scouting__rows--many')).not.toBeNull()
    },
}

export const ReconHasNoChannel = {
    args: { scouting: fixtures.no_channel, refusal: 'Somebody took that one.' },
    play: async ({ canvasElement }: Play) => {
        await expect(within(canvasElement).getByRole('alert')).toHaveTextContent('Somebody took that one.')
        await expect(within(canvasElement).getByText('Recon has no Discord channel. Tell them yourself.')).toBeVisible()
    },
}

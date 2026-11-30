import { expect, within } from 'storybook/test'
import AllianceHealthTimezoneRoles from '@components/blocks/AllianceHealthTimezoneRoles.astro'
import { timezone_roles } from '../../../fixtures/features/corporations-and-tribes'

export default {
    title: 'Features/Corporations and tribes/AllianceHealthTimezoneRoles',
    component: AllianceHealthTimezoneRoles,
    parameters: {
        docs: {
            description: {
                component: 'The bracket Discord roles on Alliance Health (#3003): each role, the hours it stands for, how many pilots have it and how many should. The site creates and syncs these roles every 6 hours (`docs/timezones.md`), so the panel is read-only. A role whose holders are not the pilots who should have it (`missing` or `extra`, even when the counts match) says it catches up at the next sync; a role not created yet says so.',
            },
        },
    },
    argTypes: {
        roles: { control: 'object', description: 'One row per bracket, in bracket order.' },
    },
    args: { roles: timezone_roles },
}

export const Synced = {
    name: 'Mostly in sync',
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const canvas = within(canvasElement)
        await expect(canvas.getAllByRole('row')).toHaveLength(7)
        await expect(canvas.getByRole('rowheader', { name: /^USTZ\+/ })).toHaveTextContent('Catching up at the next sync')
        await expect(canvas.getByRole('rowheader', { name: /^AUTZ\+/ })).toHaveTextContent('Not created yet')
        // Equal counts, but one pilot left and another joined.
        await expect(canvas.getByRole('rowheader', { name: /^EUTZ(?!\+)/ })).toHaveTextContent('Catching up at the next sync')
        await expect(canvas.getByRole('rowheader', { name: /^EUTZ\+$/ })).toBeVisible()
    },
}

export const AllInSync = {
    args: { roles: timezone_roles.map((role) => ({ ...role, discord_role: role.code, holders: role.expected, missing: 0, extra: 0 })) },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const canvas = within(canvasElement)
        await expect(canvas.queryByText('Catching up at the next sync')).toBeNull()
        await expect(canvas.queryByText('Not created yet')).toBeNull()
    },
}

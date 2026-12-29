import { expect, userEvent, waitFor, within } from 'storybook/test'
import BuildTabs from '@components/blocks/build_planner/BuildTabs.astro'
import { DEFAULT_BUILD_SETTINGS } from '@helpers/build_settings'
import { build_choice, build_invention, build_loss, build_own, build_profit, build_refining, build_refining_choice } from '../../../fixtures/features/industry'

type Ctx = { canvasElement: HTMLElement }

export default {
    title: 'Features/Industry/BuildTabs',
    component: BuildTabs,
    parameters: {
        docs: {
            description: {
                component: 'Under `BuildHeader`: where to build it, what to build or buy, how to invent it, who refines the ore, and the settings. The tabs are links; what is picked in them goes into the header\'s form. A tab with nothing to decide isn\'t there.',
            },
        },
    },
    argTypes: {
        choice: { control: 'object', description: 'What the address asks for; `tab` is the one shown.' },
        profit: { control: 'object', description: 'What `get_build_profit()` returned, with at least one location.' },
        settings: { control: 'object', description: 'The pilot\'s settings, from their cookie.' },
        signed_in: { control: 'boolean', description: 'Signed out, the Refining tab offers to sign in, and the settings leave out the pilot\'s stock.' },
    },
    args: { choice: build_choice, profit: build_profit, settings: DEFAULT_BUILD_SETTINGS },
}

export const Where = {
    play: async ({ canvasElement }: Ctx) => {
        await expect(within(canvasElement).getByRole('radio', { name: /Amamake/ })).toBeChecked()
    },
}

/** The cheaper way is picked until the pilot switches a part over. */
export const BuildOrBuy = {
    args: { choice: { ...build_choice, tab: 'parts' } },
    play: async ({ canvasElement }: Ctx) => {
        const thruster = within(within(canvasElement).getByRole('group', { name: 'Ion Thruster' }))
        await expect(thruster.getByRole('radio', { name: 'Build' })).toBeChecked()
        await userEvent.click(thruster.getByRole('radio', { name: 'Buy' }))
        await expect(thruster.getByRole('radio', { name: 'Buy' })).toBeChecked()
    },
}

/** A long list starts with the parts that save most. */
export const ManyParts = {
    args: {
        choice: { ...build_choice, tab: 'parts' },
        profit: { ...build_profit, parts: Array.from({ length: 11 }, (_, index) => ({ ...build_profit.parts[3], type_id: 11530 + index, name: `Part ${index + 1}` })) },
    },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await userEvent.click(canvas.getByRole('button', { name: 'All 11' }))
        await waitFor(() => expect(canvas.getByRole('group', { name: 'Part 11' })).toBeVisible())
    },
}

export const Invention = {
    args: { choice: { ...build_choice, tab: 'invention' }, profit: build_invention },
    play: async ({ canvasElement }: Ctx) => {
        await expect(within(canvasElement).getByRole('radio', { name: /Accelerant/ })).toBeChecked()
    },
}

/** The pilot's own copies: nothing to invent, only their ME and TE. */
export const OwnCopies = {
    args: {
        choice: { ...build_choice, items: [{ type_id: 22456, quantity: 20, blueprint: 'me3-6' }], tab: 'invention' },
        profit: build_invention,
    },
    play: async ({ canvasElement }: Ctx) => {
        await expect(within(canvasElement).getByLabelText('ME')).toHaveValue(3)
    },
}

/** Copies the pilot has in EVE count until they choose to invent. */
export const CopiesInEve = {
    args: { choice: { ...build_choice, tab: 'invention' }, profit: build_own, signed_in: true },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('radio', { name: 'Use your copies' })).toBeChecked()
        await expect(canvas.getByLabelText('ME')).toHaveValue(5)
    },
}

/** What the pilot has at a location comes off its materials. */
export const OwnStock = {
    args: { choice: { ...build_choice, open: 'amamake' }, profit: build_own, signed_in: true },
    play: async ({ canvasElement }: Ctx) => {
        await expect(within(canvasElement).getByRole('row', { name: /Your stock .240M/ })).toBeVisible()
    },
}

/** Signed in, the settings also have the pilot's stock. */
export const StockSettings = {
    args: { profit: build_own, signed_in: true },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await userEvent.click(canvas.getByRole('button', { name: 'Settings' }))
        const dialog = within(document.body)
        await waitFor(() => expect(dialog.getByRole('button', { name: 'Paste stock' })).toBeVisible())
        await expect(dialog.getByRole('checkbox', { name: 'Use your stock' })).toBeChecked()
    },
}

/** Settings changed: their number shows. This item has a blueprint of its own to set. */
export const Settings = {
    args: { profit: build_loss, settings: { ...DEFAULT_BUILD_SETTINGS, jita_percent: 5, max_job_hours: 48 } },
    play: async ({ canvasElement }: Ctx) => {
        await expect(within(canvasElement).getByRole('button', { name: 'Settings (2)' })).toBeVisible()
    },
}

/** The best of the pilot's characters refines; members who offered can be asked. */
export const Refining = {
    args: { choice: build_refining_choice, profit: build_refining, signed_in: true },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        const [first] = build_refining.refiners!.characters
        await expect(canvas.getByRole('radio', { name: new RegExp(first.character_name) })).toBeChecked()
        await userEvent.click(canvas.getByRole('button', { name: `Skills of ${first.character_name}` }))
        await waitFor(() => expect(canvas.getAllByText('Reprocessing')[0]).toBeVisible())
        await expect(canvas.getAllByRole('button', { name: /^Ask / })).toHaveLength(2)
    },
}

/** Signed out: the best skills are assumed, and signing in uses the pilot's own. */
export const RefiningSignedOut = {
    args: {
        choice: build_refining_choice,
        profit: { ...build_refining, refiner: null, refiners: { characters: [], helpers: [], can_ask: false } },
        signed_in: false,
    },
    play: async ({ canvasElement }: Ctx) => {
        await expect(within(canvasElement).getByRole('button', { name: 'Sign in to use yours' })).toBeVisible()
    },
}

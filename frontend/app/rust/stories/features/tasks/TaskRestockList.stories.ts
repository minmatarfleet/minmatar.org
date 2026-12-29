import { expect, within } from 'storybook/test'
import TaskRestockList from '@components/blocks/tasks/TaskRestockList.astro'
import { restock_empty_slot, restock_five_ships } from '../../../fixtures/features/tasks'

type PlayArgs = { canvasElement: HTMLElement }

export default {
    title: 'Features/Tasks/TaskRestockList',
    component: TaskRestockList,
    parameters: {
        docs: {
            description: {
                component: 'What an opened restock task shows on Your tasks (`/tasks/`): one list to buy, then what each ship at the deployment gets.',
            },
        },
    },
    argTypes: {
        restock: { control: false, description: 'What the pilot\'s ships need (`restock` of the task).' },
        id: { control: false, description: 'Id of the hidden text the copy button copies.' },
    },
    args: { restock: restock_five_ships, id: 'task-1-multibuy' },
}

export const RunningLow = {
    play: async ({ canvasElement }: PlayArgs) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText('These doctrine ships of yours are docked in Assah with a quarter or less of these supplies left.')).toBeVisible()
        await expect(canvas.getByText('375 Nanite Repair Paste')).toBeVisible()
        await expect(canvas.getByText('3 × Oneiros').closest('li')).toHaveTextContent(/0 of 50 left each.*50 each/)
        await expect(canvasElement.querySelector('#task-1-multibuy')?.textContent?.trim()).toMatch(/^Nanite Repair Paste 375\s+Einherji I 18$/)
    },
}

export const EmptySlot = {
    args: { restock: restock_empty_slot, id: 'task-2-multibuy' },
    play: async ({ canvasElement }: PlayArgs) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText('This doctrine ship of yours is docked in Assah with an empty slot, or a quarter or less of these supplies left.')).toBeVisible()
        await expect(canvas.getByText('Empty slot')).toBeVisible()
        await expect(canvas.getByText(/500 of 2,000/)).toBeVisible()
    },
}

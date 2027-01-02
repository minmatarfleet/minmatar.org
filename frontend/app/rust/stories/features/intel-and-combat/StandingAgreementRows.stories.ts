import { expect, within } from 'storybook/test'
import StandingAgreementRows from '@components/blocks/affiliations/StandingAgreementRows.astro'
import * as fixtures from '../../../fixtures/features/affiliations'

export default {
    title: 'Features/Intel and combat/StandingAgreementRows',
    component: StandingAgreementRows,
    parameters: {
        docs: {
            description: {
                component: 'Every agreement the pilot may see, on `/universe/affiliations/agreements/`, the one that ends first on top. The whole row opens the group\'s Agreements tab. On phones a row is stacked, and is one line, "Both sides", when both promised the same. Nothing says that there may be more.',
            },
        },
    },
    argTypes: { agreements: { control: 'object', description: 'IntelStandingAgreement[], in the order the API sends them.' } },
    args: { agreements: fixtures.agreements },
}

type Play = { canvasElement: HTMLElement }

export const EveryAgreement = {
    play: async ({ canvasElement }: Play) => {
        const rows = within(within(canvasElement).getByRole('list', { name: 'Every agreement' })).getAllByRole('link')
        await expect(rows).toHaveLength(4)
        await expect(rows[0]).toHaveAttribute('href', '/universe/affiliations/alliance/101/#agreements')
        await expect(rows[0]).toHaveTextContent(/Harbor Lights.*Don.t shoot structures and drills.*Don.t shoot M structures.*14 Mar 2028/s)
        await expect(within(rows[0]).queryByText('Not everyone can see this')).toBeNull()
        await expect(rows[2]).toHaveTextContent(/Lowland\. and Overtide\..*Not everyone can see this.*No promise/s)
        await expect(rows[3]).toHaveAttribute('href', '/universe/affiliations/coalition/9/#agreements')
        await expect(rows[3]).toHaveTextContent(/XL and L structures.*No warmongering.*No end date/s)
    },
}

export const NothingToShow = {
    args: { agreements: [] },
    play: async ({ canvasElement }: Play) => {
        await expect(within(canvasElement).getByText('No agreements to show')).toBeVisible()
    },
}

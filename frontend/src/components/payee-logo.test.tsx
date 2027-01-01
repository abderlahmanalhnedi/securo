import { screen, waitFor } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { renderWithProviders } from '@/test/utils'
import type { Transaction } from '@/types'

const { logo } = vi.hoisted(() => ({ logo: vi.fn() }))
vi.mock('@/lib/api', () => ({ payees: { logo } }))

import { TransactionCategoryIcon } from './category-lines-display'

const tx = {
  category: { icon: 'shopping-cart', color: '#123456' },
  has_category_lines: false,
  category_lines: [],
  currency: 'EUR',
  payee_logo_id: 'logo-1',
} as unknown as Transaction

beforeEach(() => vi.resetAllMocks())

describe("a transaction's icon", () => {
  it("is its payee's logo, asked for once however many rows show it", async () => {
    logo.mockResolvedValue('data:image/png;base64,AA==')
    renderWithProviders(
      <>
        <TransactionCategoryIcon tx={tx} />
        <TransactionCategoryIcon tx={tx} />
      </>,
    )

    expect(await screen.findAllByTestId('payee-logo')).toHaveLength(2)
    expect(logo).toHaveBeenCalledTimes(1)
  })

  it("stays the category's when the logo can't be read", async () => {
    logo.mockRejectedValue(new Error('404'))
    const { container } = renderWithProviders(<TransactionCategoryIcon tx={tx} />)

    await waitFor(() => expect(logo).toHaveBeenCalled())
    expect(screen.queryByTestId('payee-logo')).not.toBeInTheDocument()
    expect(container.querySelector('svg')).toBeInTheDocument()
  })

  it('asks for nothing when the payee has no logo', () => {
    const { container } = renderWithProviders(
      <TransactionCategoryIcon tx={{ ...tx, payee_logo_id: null }} />,
    )

    expect(container.querySelector('svg')).toBeInTheDocument()
    expect(logo).not.toHaveBeenCalled()
  })
})

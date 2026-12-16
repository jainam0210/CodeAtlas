import { render, screen, within } from '@testing-library/react'
import { expect, it } from 'vitest'

import { groundedAnswer } from '@/mocks/fixtures/ai'
import { sourceColumn } from './common'
import { Answer } from './ui'

it('shows which claim lacks evidence alongside cited claims', () => {
  render(<Answer answer={{
    ...groundedAnswer,
    claims: [groundedAnswer.claims[0]!, {
      text: 'The queue retries forever.',
      kind: 'repository',
      validation: 'unverified',
      validation_notes: [],
      citations: [],
    }],
  }} open={() => {}} />)
  const claims = within(screen.getByRole('list', { name: 'Claim evidence' }))
  expect(claims.getByText('The queue retries forever.')).toBeVisible()
  expect(claims.getByText('unverified')).toBeVisible()
  expect(screen.getByText(/Model summary.*unchecked/)).toBeVisible()
})

it('counts non-BMP characters once in source navigation columns', () => {
  const text = '"😀🔧"; f()'
  expect(sourceColumn(text, text.indexOf('f'))).toBe(6)
})

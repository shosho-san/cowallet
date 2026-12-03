import { describe, expect, it } from 'vitest'
import { monthlyAmount } from '../src/utils/budgetSchedule'

describe('expense schedule', () => {
  it('retains existing monthly amounts and converts recurring payments', () => {
    expect(monthlyAmount(18, null)).toBe(18)
    expect(monthlyAmount(18, { frequency: 'weekly' })).toBe(78)
    expect(monthlyAmount(60, { frequency: 'quarterly' })).toBe(20)
    expect(monthlyAmount(216, { frequency: 'yearly' })).toBe(18)
  })
  it('limits one-off and four-part payments to the correct months', () => {
    const plan = { frequency: 'four_times', start_month: '2026-11' }
    expect(['2026-10', '2026-11', '2026-12', '2027-01', '2027-02', '2027-03']
      .map(m => monthlyAmount(130.69, plan, m))).toEqual([0, 32.68, 32.67, 32.67, 32.67, 0])
    expect(monthlyAmount(80, { frequency: 'once', start_month: '2026-11' }, '2026-12')).toBe(0)
  })
})

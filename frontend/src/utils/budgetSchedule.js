export function currentMonth(date = new Date()) {
  return `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, '0')}`
}

function monthIndex(month) {
  const [year, number] = month.split('-').map(Number)
  return year * 12 + number - 1
}

export function monthlyAmount(amount, plan, month = currentMonth()) {
  const cents = Math.round(amount * 100)
  switch (plan?.frequency) {
    case 'weekly': return Math.round(cents * 52 / 12) / 100
    case 'quarterly': return Math.round(cents / 3) / 100
    case 'yearly': return Math.round(cents / 12) / 100
    case 'once': return month === plan.start_month ? amount : 0
    case 'four_times': {
      const index = monthIndex(month) - monthIndex(plan.start_month)
      if (index < 0 || index >= 4) return 0
      const base = Math.floor(cents / 4)
      return (base + (index < cents % 4 ? 1 : 0)) / 100
    }
    default: return amount
  }
}

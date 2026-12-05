export function repaymentLabel(t, viewer, debtor, recipient, names, amount) {
  if (viewer != null && viewer === debtor) return t('design.youOwe', { name: names[recipient], amount })
  if (viewer != null && viewer === recipient) return t('design.owedToYou', { name: names[debtor], amount })
  return t('repay.owes', { from: names[debtor], to: names[recipient], amount })
}

export function balanceLabel(t, viewer, report, fmt, balance = report.balance) {
  if (!balance) return t('repay.balanced')
  const { first, second, members } = report
  return repaymentLabel(t, viewer, balance > 0 ? second : first, balance > 0 ? first : second, members, fmt(Math.abs(balance) / 100))
}

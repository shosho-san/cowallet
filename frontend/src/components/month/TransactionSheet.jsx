import { Link } from 'react-router-dom'
import PaypalPlan from './PaypalPlan'
import RefundPurchase from './RefundPurchase'
import ManualAssociation from './ManualAssociation'
import BankDetails from '../BankDetails'
import CategoryIcon from '../CategoryIcon'
import { useState, useEffect } from 'react'
import { useTranslation } from 'react-i18next'
import { useAuth } from '../../context/AuthContext'
import { useFmt } from '../../hooks/useFmt'
import { useArm } from '../../hooks/useArm'
import PaypalDetail from './PaypalDetail'
import BottomSheet from '../BottomSheet'
import { repaymentLabel } from '../../utils/repaymentLabel'
import { sepaDebit } from './sepa'
import { transactionListLabel, txKindLabel, txDay, dayLabel } from './transactions'

function PaypalRepair({ tx, onComplete, t }) {
  const validDate = /^\d{4}-\d{2}-\d{2}$/.test(tx.date) && !Number.isNaN(Date.parse(tx.date))
  const [date, setDate] = useState(validDate ? tx.date : '')
  const [merchant, setMerchant] = useState(tx.description || '')
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState(false)
  if (tx.paypal_id || (tx.source_provider && !/^paypal\b/i.test(tx.source_provider)) ||
      (validDate && tx.description?.trim())) return null
  return <form className="space-y-2" onSubmit={async event => {
    event.preventDefault()
    setSaving(true)
    try { await onComplete({ date, merchant: merchant.trim() }) }
    catch { setSaving(false); setError(true) }
  }}>
    <p className="text-sm font-semibold">{t('month_detail.repair_paypal')}</p>
    <label className="block text-sm">{t('month_detail.payment_date')}
      <input type="date" required disabled={validDate} value={date} onChange={e => setDate(e.target.value)}
        className="block w-full rounded-xl border p-2" /></label>
    <label className="block text-sm">{t('month_detail.merchant')}
      <input required maxLength={300} disabled={Boolean(tx.description?.trim())} value={merchant}
        onChange={e => setMerchant(e.target.value)} className="block w-full rounded-xl border p-2" /></label>
    <button disabled={saving || !merchant.trim() || !date} className="min-h-11 rounded-xl bg-violet-600 px-4 font-medium text-white disabled:opacity-50">
      {t('month_detail.save_paypal')}</button>
    {error && <p role="alert">{t('month_detail.update_failed')}</p>}
  </form>
}

// Une transaction touchée : une note libre (à quoi correspond un prélèvement PayPal), sa catégorie en gros boutons,
// et sa suppression rangée ici plutôt que sur chaque ligne. La note s'enregistre en fermant la fenêtre ou en
// choisissant une catégorie, sans bouton à part.
export default function TransactionSheet({ tx, monthId, categories, onRefundLinked, onCompletePaypal, onManualLink, onMatchPaypal, onMatchTransfer, onSave, onDelete, onClose, t }) {
  const fmt = useFmt()
  const { config, user } = useAuth()
  const { i18n } = useTranslation()
  const [armed, confirm] = useArm()
  const savedChoice = tx?.expense_beneficiary_id != null ? String(tx.expense_beneficiary_id) : tx?.expense_type || ''
  const [choice, setChoice] = useState(savedChoice)
  const [share, setShare] = useState('')
  const [note, setNote] = useState('')
  const [labelDraft, setLabelDraft] = useState(null)
  const [allMerchantPurchases, setAllMerchantPurchases] = useState(false)
  const [mandateNote, setMandateNote] = useState('')
  const [professional, setProfessional] = useState(false)
  const [refund, setRefund] = useState(false)
  const [detail, setDetail] = useState('')
  const [contributor, setContributor] = useState(null)
  const [counterpart, setCounterpart] = useState('')
  useEffect(() => {
    setContributor(tx?.contribution_user_id ?? null)
    setChoice(savedChoice)
    setShare(tx?.expense_share == null ? '' : String(tx.expense_share))
    setRefund(Boolean(tx?.is_refund))
    setDetail(tx?.budget_detail ?? '')
    setCounterpart(tx?.counterpart_account ?? '')
    setNote(tx?.note ?? '')
    setLabelDraft(null)
    setAllMerchantPurchases(false)
    setMandateNote(tx?.mandate_note ?? '')
    setProfessional(Boolean(tx?.is_professional))
  }, [tx?.id, tx?.contribution_user_id, savedChoice, tx?.expense_share, tx?.note, tx?.mandate_note, tx?.transaction_label, tx?.merchant_alias, tx?.is_professional, tx?.is_refund, tx?.budget_detail, tx?.counterpart_account])
  if (!tx) return <BottomSheet open={false} onClose={onClose} />
  const transferOptions = tx.transfer_candidates?.length > 0
  const options = transferOptions ? tx.transfer_candidates : tx.paypal_candidates
  const noteChanged = note.trim() !== (tx.note ?? '')
  const edits = {}
  if (tx.can_assign_contribution && contributor !== (tx.contribution_user_id ?? null)) edits.contribution_user_id = contributor
  const beneficiary = Number(choice) || null
  const shared = choice === 'shared' || (!choice && tx.is_joint_account)
  const active = shared ? 'shared' : beneficiary || tx.payer_id
  if (choice !== savedChoice) {
    edits.expense_type = beneficiary ? 'personal' : choice || null
    if (beneficiary) edits.expense_beneficiary_id = beneficiary
  }
  if (share !== String(tx.expense_share ?? '')) edits.expense_share = share === '' ? null : Number(share)
  if (noteChanged) edits.note = note.trim() || null
  const merchantScope = tx.can_rename_merchant && allMerchantPurchases
  const labelValue = labelDraft ?? tx.transaction_label ?? (merchantScope ? tx.merchant_alias : '') ?? ''
  if (merchantScope) {
    if (labelValue.trim() !== (tx.merchant_alias ?? '')) edits.merchant_alias = labelValue.trim() || null
    if (tx.transaction_label) edits.transaction_label = null
  } else if (labelValue.trim() !== (tx.transaction_label ?? '')) {
    edits.transaction_label = labelValue.trim() || null
  }
  if ((tx.has_mandate || tx.recurring_reference) && mandateNote.trim() !== (tx.mandate_note ?? '')) edits.mandate_note = mandateNote.trim() || null
  if (professional !== Boolean(tx.is_professional)) edits.is_professional = professional
  const selected = categories.find(c => c.name === tx.category)
  const role = selected?.budget_group ?? 'expense'
  if (refund !== Boolean(tx.is_refund)) edits.is_refund = refund
  if (detail !== (tx.budget_detail ?? '')) edits.budget_detail = detail || null
  if (counterpart.trim() !== (tx.counterpart_account ?? '')) edits.counterpart_account = counterpart.trim() || null
  function selectCategory(c) {
    const category = c.name === tx.category ? null : c.name
    const fields = { ...edits, category }
    if (c.budget_group !== 'transfer') delete fields.contribution_user_id
    delete fields.budget_detail
    if (c.budget_group !== 'transfer' || !category) delete fields.counterpart_account
    if (c.budget_group !== 'expense' && c.budget_group) delete fields.is_refund
    onSave(fields)
  }
  const close = () => Object.keys(edits).length ? onSave(edits) : onClose()
  const date = dayLabel(tx.date, i18n.language, t('month_detail.missing_date'))
  const sepa = sepaDebit(tx)
  const kind = txKindLabel(tx, t)
  const first = config?.user1_id
  const second = config?.user2_id
  const debtor = tx.payer_id === first ? second : first
  const names = { [first]: config?.user1_username, [second]: config?.user2_username }
  const splitChanged = choice !== savedChoice || edits.expense_share !== undefined
  let shareMessage
  if (tx.eligible && tx.payer_id && debtor && !tx.paypal_plan?.purchase) {
    if (!splitChanged && tx.remaining > 0) {
      shareMessage = repaymentLabel(t, user?.userId, debtor, tx.payer_id, names, fmt(tx.remaining / 100))
    } else if (splitChanged) {
      const gross = Math.round(Math.abs(tx.amount) * 100)
      const firstPart = Math.floor((gross * Number(share === '' ? tx.month_share : share) + 50) / 100)
      const portion = shared ? (tx.payer_id === first ? gross - firstPart : firstPart)
        : beneficiary && beneficiary !== tx.payer_id ? gross : 0
      shareMessage = t('design.purchaseShare', { name: names[debtor], amount: fmt(portion / 100) })
    } else {
      shareMessage = tx.state ? t('repay.' + tx.state) : t('design.noRepayment')
    }
  }
  return (
    <BottomSheet open onClose={close} footer={
      <button type="button" className="cw-primary w-full" onClick={close}>
        {t(Object.keys(edits).length ? 'repay.save' : 'common.close')}
      </button>}>
      <div className="px-4 pb-safe space-y-4">
        <div className="flex justify-between gap-3 items-start">
          <div className="min-w-0">
            <p className="cw-title break-words">{transactionListLabel(tx) || t('month_detail.missing_merchant')}</p>
            <PaypalDetail tx={tx} />
            <p className="text-sm text-slate-500 mt-0.5 first-letter:uppercase">{date}{kind && ` · ${kind}`}</p>
          </div>
          <p className={`text-lg font-extrabold tabular-nums whitespace-nowrap ${tx.amount < 0 ? 'text-emerald-600' : 'text-slate-900'}`}>
            {tx.amount < 0 ? `+${fmt(-tx.amount)}` : fmt(tx.transfer?.amount ?? tx.amount)}
          </p>
        </div>
        <details className="cw-disclosure compact" key={'label-' + tx.id}>
          <summary>{t('sepa.editLabel')}</summary>
          <label className="block text-sm">{t(merchantScope ? 'sepa.aliasScope' : 'sepa.labelScope')}
            <input maxLength={100} value={labelValue} onChange={event => setLabelDraft(event.target.value)}
              placeholder={transactionListLabel({ ...tx, transaction_label: null, merchant_alias: merchantScope ? null : tx.merchant_alias })}
              className="mt-1 block w-full rounded-xl border p-2" />
          </label>
          {tx.can_rename_merchant && <label className="flex min-h-11 items-center gap-2 text-sm">
            <input type="checkbox" checked={allMerchantPurchases} onChange={event => setAllMerchantPurchases(event.target.checked)} />
            {t('sepa.allPurchases')}
          </label>}
        </details>
        {onRefundLinked && <PaypalPlan key={tx.id} tx={tx} t={t} disabled={Object.keys(edits).length > 0} onChanged={onRefundLinked} />}
        {tx.can_assign_contribution && <fieldset className="space-y-2 rounded-xl border p-3">
          <legend className="px-1 font-semibold">{t('joint.assignReceipt')}</legend>
          <div className="flex flex-wrap gap-2">
            {[second, first].filter(id => id != null).map(id => <button key={id} type="button"
              aria-pressed={contributor === id} onClick={() => setContributor(id)}
              className="min-h-11 flex-1 rounded-xl border px-3 font-semibold aria-pressed:bg-emerald-900 aria-pressed:text-white">
              {names[id]}
            </button>)}
          </div>
          {contributor != null && <button type="button" className="min-h-9 text-sm underline"
            onClick={() => setContributor(null)}>{t('joint.autoAssign')}</button>}
        </fieldset>}
        {tx.amount < 0 && !tx.is_joint_account && !tx.can_assign_contribution &&
          categories.some(c => c.name === tx.category && c.budget_group === 'transfer') &&
          <p className="text-sm">{t('joint.checkDestination')} <a className="underline" href="/settings/bank">{t('settings.account_profiles')}</a></p>}
        {(tx.has_mandate || tx.recurring_reference) && <details className="cw-disclosure compact" key={'mandate-' + tx.id}>
          <summary>{t(tx.recurring_reference ? 'sepa.referenceNote' : 'sepa.note')}{tx.mandate_note && ' · ' + tx.mandate_note}</summary>
          <label htmlFor="mandate-note" className="block text-sm">{t(tx.recurring_reference ? 'sepa.referenceScope' : 'sepa.noteScope', { ref: tx.recurring_reference })}</label>
          <textarea id="mandate-note" rows={3} maxLength={300} value={mandateNote}
            onChange={event => setMandateNote(event.target.value)} className="w-full rounded-xl border p-2" />
        </details>}
        {tx.purchase && <div className="space-y-2 bg-slate-50 p-3 rounded-xl">
          <p className="text-xs text-slate-600 break-words">{[tx.bank_display_name, tx.is_joint_account ? t('month_detail.joint_account_tag') : user?.userId != null && user.userId === tx.payer_id ? t('design.yourAccount') : tx.payer_name].filter(Boolean).join(' · ')}</p>
          <fieldset>
            <legend className="mb-1 text-sm font-medium">{t('design.forWhom')}</legend>
            <div className="flex gap-1">
              {[[config?.user2_id, config?.user2_username], ['shared', t('repay.shared')], [config?.user1_id, config?.user1_username]]
                .filter(([id]) => id != null).map(([id, name]) =>
                  <button type="button" key={id} aria-pressed={active === id}
                    className="min-w-0 flex-1 min-h-11 break-words rounded-xl border px-1 text-sm font-semibold aria-pressed:bg-violet-700 aria-pressed:text-white"
                    onClick={() => { setChoice(String(id)); if (id !== 'shared') setShare('') }}>{name}</button>)}
            </div>
          </fieldset>
          {tx.eligible && monthId && !Object.keys(edits).length && <Link className="hit underline text-sm"
            to={`/months/${monthId}?tab=reimbursements&split=${tx.id}`}>{t('split.open')}</Link>}
          {shareMessage && <p className="font-semibold" aria-live="polite">{shareMessage}</p>}
          {shared && tx.eligible && <details className="cw-disclosure compact"><summary>{t('design.adjustShare')} · {share === '' ? tx.month_share : share}% / {100 - Number(share === '' ? tx.month_share : share)}%</summary>
            <label className="block text-sm">{t('repay.percent', { name: tx.user1_name })}
              <input className="ml-2 w-20 min-h-11 rounded-xl border px-2" inputMode="numeric" placeholder={String(tx.month_share)}
                value={share} onChange={e => { if (/^\d{0,3}$/.test(e.target.value) && Number(e.target.value) <= 100) setShare(e.target.value) }} />
            </label>
          </details>}
          {choice && <button type="button" className="min-h-9 text-xs text-slate-600 underline"
            onClick={() => { setChoice(''); setShare('') }}>{t('repay.inherit')}</button>}
          {!splitChanged && tx.state && <>
            {tx.offset > 0 && <p className="text-xs text-slate-600">{t('repay.offset')} · {fmt(tx.offset / 100)}</p>}
            {tx.claim > tx.remaining && <p className="text-sm">{t('design.originalClaim', { amount: fmt(tx.claim / 100) })}</p>}
          </>}
          {(shared || beneficiary) && !tx.eligible && <p className="text-xs text-slate-600">
            {t(tx.is_joint_account ? 'repay.jointExcluded' : 'repay.ineligible')}</p>}
        </div>}
        <details key={tx.id} className="cw-disclosure" open={!tx.category || undefined}>
          <summary>{t('search.category')} · {tx.category || t('search.uncategorized')}</summary>
          <div className="space-y-2">
        {['expense', 'income', 'transfer'].map(group => {
          const choices = categories.filter(c => (c.budget_group ?? 'expense') === group)
          if (!choices.length) return null
          return <fieldset key={group} className="space-y-2">
            <legend className="text-sm font-semibold">{t('month_detail.group_' + group)}</legend>
            <div role="radiogroup" aria-label={t('month_detail.group_' + group)} className="grid grid-cols-2 gap-2">
          {choices.map(c => {
            const on = tx.category === c.name
            return (
              <button key={c.id} role="radio" aria-checked={on} disabled={Boolean(tx.transfer)} onClick={() => selectCategory(c)}
                className={`min-h-12 py-2 px-2 rounded-xl flex items-center gap-2 text-sm font-semibold text-left transition active:scale-[0.98] ${on ? 'border-2 border-violet-600 bg-violet-50 text-slate-900' : 'border border-slate-200 bg-white text-slate-800'}`}>
                <CategoryIcon name={c.name} category={c} />
                <span className="flex-1 min-w-0 leading-tight break-words">{c.name}</span>
                {on && (
                  <svg xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24" strokeWidth={3} stroke="currentColor" className="w-4 h-4 text-violet-700 shrink-0" aria-hidden="true">
                    <path strokeLinecap="round" strokeLinejoin="round" d="M5 12.5l4.5 4.5L19 7" />
                  </svg>
                )}
              </button>
            )
          })}
            </div>
          </fieldset>
        })}
        {!tx.category && <p className="text-sm text-slate-600 bg-violet-50 rounded-xl px-3 py-2.5">{t('month_detail.same_merchant_hint')}</p>}
          </div>
        </details>
        {tx.amount < 0 && !tx.transfer && onRefundLinked && <RefundPurchase key={tx.id} tx={tx} t={t}
          disabled={Object.keys(edits).length > 0} onLinked={onRefundLinked} />}
        {!sepa && (tx.description || tx.detail) && <details className="cw-disclosure compact"><summary>{t('design.originalLabel')}</summary>
          {tx.purchase_date && tx.purchase_date !== tx.date && <p>{t('month_detail.payment_date')} · {dayLabel(txDay(tx), i18n.language, t('month_detail.missing_date'))}</p>}
          <p className="whitespace-pre-line break-words">{tx.description}</p>{tx.detail && <p>{tx.detail}</p>}
        </details>}
        <BankDetails sepa={sepa} original={[tx.description, tx.detail].filter(Boolean).join('\n')} details={tx.bank_details} paypal={/^paypal\b/i.test(tx.source_provider || '')} />
        {tx.transfer && <section className="space-y-1">
          <p className="font-semibold">{tx.account_name || tx.source_provider} → {tx.transfer.account}</p>
          <p>{tx.transfer.date} · {tx.transfer.description}</p>
          {tx.transfer.detail && <p>{tx.transfer.detail}</p>}
          <BankDetails details={tx.transfer.bank_details} />
        </section>}
        <BankDetails details={tx.paypal_details} paypal />
        {tx.manual_sources?.map(source => <p key={source.id} className="text-sm text-slate-600">
          {t('month_detail.linked_entry')} · {source.date} · {source.description}
        </p>)}
        {tx.amount !== 0 && onManualLink && <ManualAssociation key={`manual-${tx.id}`} tx={tx} t={t}
          disabled={Object.keys(edits).length > 0} onLink={onManualLink} />}
        <PaypalRepair key={`paypal-${tx.id}`} tx={tx} onComplete={onCompletePaypal} t={t} />
        {options?.length > 0 && (
          <fieldset className="space-y-2" disabled={Object.keys(edits).length > 0}>
            <legend className="font-semibold">{t(transferOptions ? 'month_detail.choose_transfer' : 'month_detail.choose_paypal')}</legend>
            {options.map(w => (
              <button key={w.id} type="button" onClick={() => (transferOptions ? onMatchTransfer : onMatchPaypal)(w.id)}
                className="flex w-full flex-wrap items-center gap-3 rounded-xl border border-violet-200 bg-violet-50 p-3 text-left hover:bg-violet-100 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-violet-700 disabled:opacity-50">
                <span className="min-w-0 flex-1 basis-32 break-words">
                  <span className="block font-semibold text-slate-900">{w.merchant}</span>
                  <span className="block text-sm text-slate-600">
                    {new Date(w.date + 'T00:00:00').toLocaleDateString(i18n.language)} · {fmt(tx.amount)}{w.account && ` · ${w.account}`}
                  </span>
                </span>
                <span className="inline-flex min-h-11 items-center justify-center rounded-xl bg-violet-700 px-4 font-semibold text-white">
                  {t(transferOptions ? 'month_detail.link_transfer' : 'month_detail.link_paypal')}
                </span>
              </button>
            ))}
          </fieldset>
        )}
        <details className="cw-disclosure compact" key={'notes-' + tx.id}>
          <summary>{t('design.notes')}</summary>
        <div>
          <label htmlFor="tx-note" className="block text-sm font-medium text-slate-600 mb-1.5">{t('month_detail.tx_note')}</label>
          <input id="tx-note" type="text" value={note} maxLength={200} enterKeyHint="done"
            onChange={e => setNote(e.target.value)}
            onKeyDown={e => { if (e.key === 'Enter') { e.preventDefault(); close() } }}
            className="w-full h-12 px-4 rounded-xl border border-slate-200 bg-slate-50 text-slate-900 placeholder-slate-400 focus:outline-none focus:ring-2 focus:ring-violet-500 focus:border-transparent text-sm" />
        </div>
        </details>
        {(tx.is_professional || (tx.amount > 0 && role === 'expense' && !tx.transfer && !tx.paypal_plan?.purchase)) &&
          <label className="flex min-h-11 items-center gap-3 text-sm font-medium text-slate-800">
            <input type="checkbox" checked={professional} onChange={event => setProfessional(event.target.checked)}
              className="w-5 h-5 accent-violet-600" />
            <span>{t('dashboard.label')}{professional && <small className="block">{t('dashboard.hint')}</small>}</span>
          </label>}
        {tx.is_professional && tx.amount > 0 && !tx.transfer && monthId && !Object.keys(edits).length &&
          <Link className="hit text-sm underline" to={`/months/${monthId}?tab=pending&case=${tx.id}`}>{t('caseFile.open')}</Link>}
        {tx.amount < 0 && role === 'expense' && (
          <label className="flex items-center gap-3 min-h-11 text-sm font-medium">
            <input type="checkbox" checked={refund} onChange={e => setRefund(e.target.checked)} />
            {t('month_detail.refund')}
          </label>
        )}
        {selected?.subcategories?.length > 0 && (
          <label className="block text-sm">{t('month_detail.budget_detail')}
            <select className="mt-1 block w-full min-h-11 rounded-xl border px-3" value={detail}
              onChange={e => setDetail(e.target.value)}>
              <option value="">—</option>
              {selected.subcategories.map(value => <option key={value}>{value}</option>)}
            </select>
          </label>
        )}
        {role === 'transfer' && !tx.transfer && (
          <label className="block text-sm">{t(tx.amount < 0 ? 'month_detail.from_account' : 'month_detail.to_account')}
            <input className="mt-1 block w-full min-h-11 rounded-xl border px-3" maxLength={100}
              value={counterpart} onChange={e => setCounterpart(e.target.value)} />
          </label>
        )}
        <details className="cw-disclosure compact" key={'actions-' + tx.id}><summary>{t('design.otherActions')}</summary>
        <button onClick={() => confirm('del') && onDelete()}
          className={`w-full h-12 rounded-xl text-sm font-semibold transition ${armed ? 'bg-red-500 text-white' : 'border border-red-200 text-red-600 active:bg-red-50'}`}>
          {armed ? t('month_detail.confirm_delete_tx') : t('month_detail.aria_delete_tx')}
        </button></details>
      </div>
    </BottomSheet>
  )
}

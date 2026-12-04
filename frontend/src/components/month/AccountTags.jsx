export default function AccountTags({ bank, shared, owner, beneficiary, t }) {
  return <>
    {bank && <span className="max-w-full break-words rounded-full bg-sky-50 px-2 py-0.5 text-xs text-sky-800">{bank}</span>}
    {shared && <span className="rounded-full bg-emerald-50 px-2 py-0.5 text-xs text-emerald-800">{t('repay.shared')}</span>}
    {owner && <span className="max-w-full break-words rounded-full bg-violet-50 px-2 py-0.5 text-xs text-violet-800">{owner}</span>}
    {beneficiary && <span className="max-w-full break-words rounded-full bg-indigo-50 px-2 py-0.5 text-xs text-indigo-800">{t('repay.forMember', { name: beneficiary })}</span>}
  </>
}

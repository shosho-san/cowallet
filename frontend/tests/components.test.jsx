import { describe, it, expect, vi } from 'vitest'
import { render, screen, fireEvent, within } from '@testing-library/react'
import i18n from '../src/i18n/i18n'
import TransferButton from '../src/components/month/TransferButton'
import SpentStrip from '../src/components/month/SpentStrip'
import BudgetVsActualCard from '../src/components/month/BudgetVsActualCard'
import TransactionSheet from '../src/components/month/TransactionSheet'
import NotifRow from '../src/components/settings/NotifRow'

// useFmt lit la devise du groupe : pas de groupe chargé, donc l'euro
vi.mock('../src/context/AuthContext', () => ({ useAuth: () => ({ config: null }) }))

const t = i18n.t.bind(i18n)

describe('TransferButton', () => {
  it('à virer : prénom et montant, un appui bascule', () => {
    const onToggle = vi.fn()
    render(<TransferButton name="alex" amount={612.5} done={false} onToggle={onToggle} />)
    expect(screen.getByText('alex')).toBeInTheDocument()
    expect(screen.getByText('612,50 € à virer')).toBeInTheDocument()
    expect(screen.queryByText(/à recevoir/)).not.toBeInTheDocument()
    fireEvent.click(screen.getByRole('button'))
    expect(onToggle).toHaveBeenCalledTimes(1)
  })

  it('viré : le montant laisse place à « Viré »', () => {
    render(<TransferButton name="sam" amount={612.5} done onToggle={() => {}} />)
    expect(screen.getByText('Viré')).toBeInTheDocument()
    expect(screen.queryByText(/à virer/)).not.toBeInTheDocument()
    expect(screen.getByRole('button')).toHaveClass('bg-emerald-50')
  })

  it('a avancé plus que sa part : ce que le compte commun lui doit', () => {
    render(<TransferButton name="sam" amount={0} toReceive={40} done={false} onToggle={() => {}} />)
    expect(screen.getByText('40,00 € à recevoir')).toBeInTheDocument()
  })

  it('pendant l\'enregistrement, le bouton est inactif', () => {
    render(<TransferButton name="sam" amount={10} done={false} onToggle={() => {}} loading />)
    expect(screen.getByRole('button')).toBeDisabled()
  })
})

describe('SpentStrip', () => {
  const bva = {
    has_transactions: true,
    total_actual: 450,
    total_budget: 400,
    uncategorized: 25.5,
    first_date: '2026-09-01',
    last_date: '2026-09-28',
  }

  it('mois passé au-dessus du prévu', () => {
    const { container } = render(<SpentStrip bva={bva} isCurrent={false} />)
    expect(screen.getByText('Dépensé')).toBeInTheDocument()
    expect(screen.getByText('+50,00 € au-dessus')).toHaveClass('bg-red-100')
    expect(screen.getByText('/ 400,00 € prévus').parentElement).toHaveTextContent('450,00 € / 400,00 € prévus')
    expect(screen.getByText('Transactions du 1 sept. au 28 sept.')).toBeInTheDocument()
    expect(screen.getByText('dont 25,50 € encore sans catégorie')).toBeInTheDocument()
    // Barre pleine en rouge, et un trait à l'endroit du prévu
    const bar = container.querySelector('.bg-red-300')
    expect(bar).toHaveStyle({ width: '100%' })
    expect(bar.nextSibling).toHaveStyle({ left: `${(400 / 450) * 100}%` })
  })

  it('mois en cours sous le prévu', () => {
    const { container } = render(<SpentStrip bva={{ ...bva, total_actual: 300, uncategorized: 0 }} isCurrent />)
    expect(screen.getByText('Dépensé à ce jour')).toBeInTheDocument()
    expect(screen.getByText('−100,00 € sous le prévu')).toHaveClass('bg-emerald-100')
    expect(screen.queryByText(/^Transactions du/)).not.toBeInTheDocument()
    expect(screen.queryByText(/sans catégorie/)).not.toBeInTheDocument()
    expect(container.querySelector('.bg-emerald-300')).toHaveStyle({ width: '75%' })
    expect(container.querySelector('.bg-white.w-0\\.5')).toBeNull()
  })

  it('pile au prévu : pas de pastille d\'écart', () => {
    render(<SpentStrip bva={{ ...bva, total_actual: 400 }} isCurrent={false} />)
    expect(screen.queryByText(/au-dessus|sous le prévu/)).not.toBeInTheDocument()
  })

  it.each([
    [20, '20,00 €'],
    [0, '0,00 €'],
  ])('sans budget prévu, affiche %s € de dépenses sans alerte ni jauge', (actual, formatted) => {
    const { container } = render(<SpentStrip bva={{ ...bva, total_budget: 0, total_actual: actual, uncategorized: 0 }} isCurrent />)
    const amounts = screen.getByText('/ 0,00 € prévus').parentElement
    expect(amounts).toHaveTextContent(formatted + ' / 0,00 € prévus')
    expect(screen.queryByText(/au-dessus|sous le prévu/)).not.toBeInTheDocument()
    expect(container.querySelector('.h-2')).not.toBeInTheDocument()
  })
})

describe('BudgetVsActualCard', () => {
  it('reste vide sans catégorie', () => {
    const { container } = render(<BudgetVsActualCard spending={{ rows: [] }} />)
    expect(container).toBeEmptyDOMElement()
  })

  it('compare les deux titulaires et filtre les opérations au toucher', () => {
    const onSelect = vi.fn()
    const onSelectTodo = vi.fn()
    render(<BudgetVsActualCard spending={{
      members: [{ id: 8, name: 'Shosho' }, { id: 3, name: 'Marcy' }],
      rows: [
        { category: 'Courses', amounts: { 8: 3000, 3: 1000, joint: 400 } },
        { category: 'Logement', amounts: { joint: 70000 } },
        { category: null, amounts: { 3: -512, unassigned: 125 } },
      ],
      totals: { 8: 3000, 3: 488, joint: 70400, unassigned: 125 },
    }} onSelect={onSelect} onSelectTodo={onSelectTodo} />)
    const courses = screen.getByRole('button', { name: /Courses/ })
    expect(courses).toHaveTextContent(/Shosho.*30,00.*Compte commun.*4,00.*Marcy.*10,00/)
    const segments = courses.querySelectorAll('[aria-hidden="true"] > span')
    expect(segments[0]).toHaveClass('bg-red-600')
    expect(segments[0].style.flexGrow).toBe('3000')
    expect(segments[1]).toHaveClass('bg-slate-500')
    expect(segments[1].style.flexGrow).toBe('400')
    expect(segments[2]).toHaveClass('bg-blue-600')
    expect(segments[2].style.flexGrow).toBe('1000')
    const rent = screen.getByRole('button', { name: /Logement/ })
    const rentSegments = rent.querySelectorAll('[aria-hidden="true"] > span')
    expect(Array.from(rentSegments, part => part.style.flexGrow)).toEqual(['0', '70000', '0'])
    expect(within(screen.getByText('Total').closest('footer')).getByText('704,00 €')).toBeInTheDocument()
    const other = screen.getByRole('button', { name: /Sans catégorie/ })
    expect(other).toHaveTextContent('-5,12 €')
    fireEvent.click(courses)
    fireEvent.click(other)
    expect(onSelect).toHaveBeenCalledWith('Courses')
    expect(onSelectTodo).toHaveBeenCalledOnce()
  })
})

describe('TransactionSheet', () => {
  const categories = [
    { id: 1, name: 'Courses', color: '#10b981' },
    { id: 2, name: 'Maison', color: '#3b82f6' },
  ]
  const tx = { id: 7, description: 'PRLV SEPA Boulangerie du coin', amount: 12.4, date: '2026-09-15', category: null }

  it('libellé, date, nature et montant ; une catégorie se choisit d\'un appui', () => {
    const onSave = vi.fn()
    render(<TransactionSheet tx={tx} categories={categories} onSave={onSave} onDelete={() => {}} onClose={() => {}} t={t} />)
    expect(screen.getByText('Boulangerie du coin')).toBeInTheDocument()
    expect(screen.getByText('mardi 15 septembre · Prélèvement')).toBeInTheDocument()
    expect(screen.getByText('12,40 €')).toBeInTheDocument()
    expect(screen.getByText(/suivront le même choix/)).toBeInTheDocument()
    fireEvent.click(screen.getByRole('radio', { name: 'Maison' }))
    expect(onSave).toHaveBeenCalledWith({ category: 'Maison' })
  })

  it('affiche une action Associer pour chaque paiement PayPal proposé', () => {
    const onMatchPaypal = vi.fn()
    const candidates = [
      { id: 8, merchant: 'Librairie', date: '2026-09-10', account: 'Perso' },
      { id: 9, merchant: 'Cinéma', date: '2026-09-11', account: 'Perso' },
    ]
    render(<TransactionSheet tx={{ ...tx, paypal_candidates: candidates }} categories={categories}
      onMatchPaypal={onMatchPaypal} onClose={() => {}} t={t} />)
    const buttons = screen.getAllByRole('button', { name: /Associer/ })
    expect(buttons).toHaveLength(2)
    expect(buttons[1]).toHaveTextContent('Cinéma')
    fireEvent.click(buttons[1])
    expect(onMatchPaypal).toHaveBeenCalledWith(9)
  })

  it('retoucher la catégorie choisie la retire', () => {
    const onSave = vi.fn()
    render(<TransactionSheet tx={{ ...tx, category: 'Courses' }} categories={categories} onSave={onSave} onDelete={() => {}} onClose={() => {}} t={t} />)
    fireEvent.click(screen.getByText(/Catégorie · Courses/))
    expect(screen.getByRole('radio', { name: 'Courses' })).toHaveAttribute('aria-checked', 'true')
    expect(screen.queryByText(/suivront le même choix/)).not.toBeInTheDocument()
    fireEvent.click(screen.getByRole('radio', { name: 'Courses' }))
    expect(onSave).toHaveBeenCalledWith({ category: null })
  })

  it('la note part avec la catégorie choisie, ou seule à la fermeture ; inchangée, rien n\'est envoyé', () => {
    const onSave = vi.fn(), onClose = vi.fn()
    const { unmount } = render(<TransactionSheet tx={tx} categories={categories} onSave={onSave} onDelete={() => {}} onClose={onClose} t={t} />)
    fireEvent.change(screen.getByLabelText('Note'), { target: { value: '  Canapé, échéance 2 sur 4 ' } })
    fireEvent.click(screen.getByRole('radio', { name: 'Maison' }))
    expect(onSave).toHaveBeenLastCalledWith({ category: 'Maison', note: 'Canapé, échéance 2 sur 4' })
    unmount()

    render(<TransactionSheet tx={{ ...tx, note: 'Canapé' }} categories={categories} onSave={onSave} onDelete={() => {}} onClose={onClose} t={t} />)
    expect(screen.getByLabelText('Note')).toHaveValue('Canapé')
    fireEvent.keyDown(screen.getByLabelText('Note'), { key: 'Enter' })
    expect(onClose).toHaveBeenCalledTimes(1)
    fireEvent.change(screen.getByLabelText('Note'), { target: { value: ' ' } })
    fireEvent.keyDown(screen.getByLabelText('Note'), { key: 'Enter' })
    expect(onSave).toHaveBeenLastCalledWith({ note: null })
  })

  it('un remboursement s\'affiche en positif', () => {
    render(<TransactionSheet tx={{ ...tx, amount: -8 }} categories={categories} onSave={() => {}} onDelete={() => {}} onClose={() => {}} t={t} />)
    expect(screen.getByText('+8,00 €')).toHaveClass('text-emerald-600')
  })

  it('suppression en deux touches', () => {
    const onDelete = vi.fn()
    render(<TransactionSheet tx={tx} categories={categories} onSave={() => {}} onDelete={onDelete} onClose={() => {}} t={t} />)
    fireEvent.click(screen.getByText('Autres actions'))
    fireEvent.click(screen.getByText('Supprimer la transaction'))
    expect(onDelete).not.toHaveBeenCalled()
    fireEvent.click(screen.getByText('Confirmer : supprimer la transaction'))
    expect(onDelete).toHaveBeenCalledTimes(1)
  })
})

describe('NotifRow', () => {
  it('libellé, explication et interrupteur', () => {
    const onToggle = vi.fn()
    render(<NotifRow label="Budget dépassé" hint="Quand le réel passe au-dessus du prévu" on onToggle={onToggle} />)
    expect(screen.getByText('Quand le réel passe au-dessus du prévu')).toBeInTheDocument()
    const sw = screen.getByRole('switch', { name: 'Budget dépassé' })
    expect(sw).toHaveAttribute('aria-checked', 'true')
    expect(sw).toHaveClass('bg-violet-600')
    fireEvent.click(sw)
    expect(onToggle).toHaveBeenCalledTimes(1)
  })

  it('éteint quand on ne dit rien', () => {
    render(<NotifRow label="Rappel" hint="…" onToggle={() => {}} />)
    expect(screen.getByRole('switch')).toHaveAttribute('aria-checked', 'false')
    expect(screen.getByRole('switch')).toHaveClass('bg-slate-200')
  })

  it('inactif : un appui ne fait rien ; le contenu ajouté s\'affiche dessous', () => {
    const onToggle = vi.fn()
    render(<NotifRow label="Cet appareil" hint="…" disabled onToggle={onToggle}><p>Notifications bloquées</p></NotifRow>)
    expect(screen.getByRole('switch')).toBeDisabled()
    fireEvent.click(screen.getByRole('switch'))
    expect(onToggle).not.toHaveBeenCalled()
    expect(screen.getByText('Notifications bloquées')).toBeInTheDocument()
  })
})

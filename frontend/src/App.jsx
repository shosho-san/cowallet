import { lazy, Suspense } from 'react'
import { Routes, Route, Navigate } from 'react-router-dom'
import { useAuth } from './context/AuthContext'
import CurrentMonthPage from './pages/CurrentMonthPage'
import TestAccountBanner from './components/TestAccountBanner'
import Layout from './components/Layout'
const LoginPage = lazy(() => import('./pages/LoginPage'))
const MonthDetailPage = lazy(() => import('./pages/MonthDetailPage'))

// Chargées à la demande : les graphiques (Historique, Budget) pèsent plus que tout le reste,
// le premier écran du mois s'ouvre sans les attendre
const historyPage = () => import('./pages/HistoryPage')
const budgetPage  = () => import('./pages/BudgetPage')
const HistoryPage      = lazy(historyPage)
const BudgetPage       = lazy(budgetPage)
const LandingPage      = lazy(() => import('./pages/LandingPage'))
const InvitePage       = lazy(() => import('./pages/InvitePage'))
const RegisterPage     = lazy(() => import('./pages/RegisterPage'))
const GroupSetupPage   = lazy(() => import('./pages/GroupSetupPage'))
const SetupPage        = lazy(() => import('./pages/SetupPage'))
const SettingsPage     = lazy(() => import('./pages/SettingsPage'))
const BankCallbackPage = lazy(() => import('./pages/BankCallbackPage'))
const BankImportPage   = lazy(() => import('./pages/BankImportPage'))
const SearchPage       = lazy(() => import('./pages/SearchPage'))

function LoadingScreen() {
  return <div role="status" aria-busy="true" className="flex justify-center py-16"><span className="w-8 h-8 border-4 border-violet-200 border-t-violet-600 rounded-full animate-spin" /></div>
}

function PrivateRoute({ children }) {
  const { user, config, ready } = useAuth()
  if (!ready) return <LoadingScreen />
  if (!user) return <Navigate to="/" replace />
  if (config && !config.has_group) return <Navigate to="/group-setup" replace />
  return <Layout><Suspense fallback={<LoadingScreen />}>{children}</Suspense></Layout>
}

function PublicRoute({ children }) {
  const { user, ready } = useAuth()
  if (!ready) return <LoadingScreen />
  if (user) return <Navigate to="/home" replace />
  return children
}

export default function App() {

  return (
    <>
    <TestAccountBanner />
    <Suspense fallback={<LoadingScreen />}>
    <Routes>
      <Route path="/"            element={<PublicRoute><LandingPage /></PublicRoute>} />
      <Route path="/setup"       element={<SetupPage />} />
      <Route path="/login"       element={<PublicRoute><LoginPage /></PublicRoute>} />
      <Route path="/register"    element={<PublicRoute><RegisterPage /></PublicRoute>} />
      <Route path="/group-setup" element={<GroupSetupPage />} />
      <Route path="/invite/:code" element={<InvitePage />} />
      <Route path="/home" element={<PrivateRoute><CurrentMonthPage tab="overview" /></PrivateRoute>} />
      <Route path="/operations" element={<PrivateRoute><CurrentMonthPage tab="transactions" /></PrivateRoute>} />
      <Route path="/together" element={<PrivateRoute><CurrentMonthPage tab="reimbursements" /></PrivateRoute>} />
      <Route path="/months"      element={<Navigate to="/home" replace />} />
      <Route path="/months/:id"  element={<PrivateRoute><MonthDetailPage /></PrivateRoute>} />
      <Route path="/history"     element={<PrivateRoute><HistoryPage /></PrivateRoute>} />
      <Route path="/search"      element={<PrivateRoute><SearchPage /></PrivateRoute>} />
      <Route path="/budget"      element={<PrivateRoute><BudgetPage /></PrivateRoute>} />
      <Route path="/settings/:section?" element={<PrivateRoute><SettingsPage /></PrivateRoute>} />
      <Route path="/bank/callback" element={<PrivateRoute><BankCallbackPage /></PrivateRoute>} />
      <Route path="/bank/import/:monthId" element={<PrivateRoute><BankImportPage /></PrivateRoute>} />
      <Route path="*"            element={<Navigate to="/" replace />} />
    </Routes>
    </Suspense>
    </>
  )
}

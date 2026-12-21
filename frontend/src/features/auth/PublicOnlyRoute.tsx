import { Navigate } from 'react-router-dom'
import type { ReactNode } from 'react'
import { Spinner } from '../../components/ui/Spinner'
import { useAuth } from './useAuth'

export function PublicOnlyRoute({ children }: { children: ReactNode }) {
  const { user, loading } = useAuth()
  if (loading) return <div className="flex justify-center py-20"><Spinner /></div>
  if (user) return <Navigate to="/" replace />
  return <>{children}</>
}

import { Route, Routes } from 'react-router-dom'
import { ProtectedRoute } from '../features/auth/ProtectedRoute'
import { PublicOnlyRoute } from '../features/auth/PublicOnlyRoute'
import { AppLayout } from '../features/layout/AppLayout'
import { notFoundElement, routes } from './routes.config'

export function AppRouter() {
  return (
    <Routes>
      <Route element={<AppLayout />}>
        {routes.map((r) => (
          <Route
            key={r.path}
            path={r.path}
            element={r.protected ? <ProtectedRoute>{r.element}</ProtectedRoute> : <PublicOnlyRoute>{r.element}</PublicOnlyRoute>}
          />
        ))}
        <Route path="*" element={notFoundElement} />
      </Route>
    </Routes>
  )
}

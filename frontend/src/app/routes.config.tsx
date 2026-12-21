import type { ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { LoginPage } from '../features/auth/LoginPage'
import { ChatPage } from '../features/chat/ChatPage'
import { HomePage } from '../features/home/HomePage'

export interface RouteConfig {
  path: string
  element: ReactNode
  /** true: needs a session. false: public only (redirects to / when logged in). */
  protected: boolean
}

function NotFoundPage() {
  return (
    <div className="py-20 text-center">
      <h1 className="text-xl font-semibold">Page not found</h1>
      <Link to="/" className="mt-3 inline-block text-indigo-600 underline">Go home</Link>
    </div>
  )
}

export const routes: RouteConfig[] = [
  { path: '/login', element: <LoginPage />, protected: false },
  { path: '/', element: <HomePage />, protected: true },
  { path: '/chat', element: <ChatPage />, protected: true },
]

export const notFoundElement = <NotFoundPage />

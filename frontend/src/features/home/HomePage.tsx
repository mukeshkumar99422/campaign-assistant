import { Link } from 'react-router-dom'
import { env } from '../../config/env'
import { useAuth } from '../auth/useAuth'

export function HomePage() {
  const { user } = useAuth()
  return (
    <div className="rounded-xl border border-gray-200 bg-white p-8 shadow-sm">
      <h1 className="text-2xl font-semibold">Welcome, {user?.name}</h1>
      <p className="mt-1 text-sm text-gray-500">{user?.brand_name}</p>
      <p className="mt-4 max-w-prose text-gray-700">
        {env.appName} is an AI assistant for your campaigns. Ask about participants, their attendance and reviews, look up earlier
        campaigns, or describe an audience and the assistant drafts a campaign for you. You review every draft: edit it, approve it or
        reject it. Nothing is sent without your approval.
      </p>
      <Link
        to="/chat"
        className="mt-6 inline-flex rounded-lg bg-indigo-600 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-700 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-indigo-600"
      >
        Open chat
      </Link>
    </div>
  )
}

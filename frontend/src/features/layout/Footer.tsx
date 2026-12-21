import { env } from '../../config/env'

export function Footer() {
  return (
    <footer className="border-t border-gray-200 bg-white py-4 text-center text-xs text-gray-500">
      {env.appName} · {new Date().getFullYear()}
    </footer>
  )
}

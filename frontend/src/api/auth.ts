import { api } from './client'
import type { User } from './types'

export const login = (identifier: string, password: string) =>
  api<{ user: User }>('/auth/login', { method: 'POST', body: { identifier, password }, skipUnauthorizedHandler: true })

export const logout = () => api<{ ok: boolean }>('/auth/logout', { method: 'POST', skipUnauthorizedHandler: true })

export const me = () => api<{ user: User }>('/auth/me', { skipUnauthorizedHandler: true })

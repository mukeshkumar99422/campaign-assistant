import { env } from '../config/env'

export class ApiError extends Error {
  status: number
  code: string

  constructor(status: number, code: string, message: string) {
    super(message)
    this.status = status
    this.code = code
  }
}

let unauthorizedHandler: (() => void) | null = null

/** AuthContext registers a handler so any 401 sends the user back to /login. */
export function setUnauthorizedHandler(handler: (() => void) | null) {
  unauthorizedHandler = handler
}

interface Options {
  method?: 'GET' | 'POST' | 'PATCH'
  body?: unknown
  skipUnauthorizedHandler?: boolean
}

export async function api<T>(path: string, { method = 'GET', body, skipUnauthorizedHandler }: Options = {}): Promise<T> {
  let response: Response
  try {
    response = await fetch(`${env.apiBaseUrl}${path}`, {
      method,
      credentials: 'include',
      headers: body === undefined ? undefined : { 'Content-Type': 'application/json' },
      body: body === undefined ? undefined : JSON.stringify(body),
    })
  } catch {
    throw new ApiError(0, 'NETWORK_ERROR', 'Cannot reach the server. Please try again.')
  }
  const data = await response.json().catch(() => null)
  if (!response.ok) {
    const err = data?.error
    if (response.status === 401 && !skipUnauthorizedHandler) unauthorizedHandler?.()
    throw new ApiError(response.status, err?.code ?? 'ERROR', err?.message ?? 'Something went wrong')
  }
  return data as T
}

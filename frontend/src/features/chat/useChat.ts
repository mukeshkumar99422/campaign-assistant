import { useCallback, useEffect, useRef, useState } from 'react'
import { getTranscript, sendMessage } from '../../api/chat'
import type { CardRef, ChatError } from '../../api/types'

export interface UiMessage {
  id: number
  role: 'user' | 'assistant'
  content: string
  cards: CardRef[]
  error: ChatError | null
}

const KEY = 'conversation_id'

export function useChat() {
  const [messages, setMessages] = useState<UiMessage[]>([])
  const [conversationId, setConversationId] = useState<string | null>(() => sessionStorage.getItem(KEY))
  const [sending, setSending] = useState(false)
  const [restoring, setRestoring] = useState(Boolean(sessionStorage.getItem(KEY)))
  const nextId = useRef(1)

  const add = useCallback((m: Omit<UiMessage, 'id'>) => setMessages((prev) => [...prev, { ...m, id: nextId.current++ }]), [])

  // Reload the transcript from the API after a refresh.
  useEffect(() => {
    const stored = sessionStorage.getItem(KEY)
    if (!stored) return
    getTranscript(stored)
      .then((r) => setMessages(r.messages.map((m) => ({ ...m, id: nextId.current++ }))))
      .catch(() => {
        sessionStorage.removeItem(KEY)
        setConversationId(null)
      })
      .finally(() => setRestoring(false))
  }, [])

  const send = useCallback(
    async (text: string) => {
      const content = text.trim()
      if (!content || sending) return
      add({ role: 'user', content, cards: [], error: null })
      setSending(true)
      try {
        const r = await sendMessage(content, conversationId)
        sessionStorage.setItem(KEY, r.conversation_id)
        setConversationId(r.conversation_id)
        add({ role: 'assistant', content: r.reply, cards: r.cards, error: r.error })
      } catch (e) {
        const message = e instanceof Error ? e.message : 'Something went wrong'
        add({ role: 'assistant', content: message, cards: [], error: { code: 'REQUEST_FAILED', message } })
      } finally {
        setSending(false)
      }
    },
    [add, conversationId, sending],
  )

  const newChat = useCallback(() => {
    sessionStorage.removeItem(KEY)
    setConversationId(null)
    setMessages([])
  }, [])

  return { messages, sending, restoring, send, newChat }
}

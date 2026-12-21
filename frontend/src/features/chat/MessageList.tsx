import { useEffect, useRef } from 'react'
import { Spinner } from '../../components/ui/Spinner'
import { MessageBubble } from './MessageBubble'
import type { UiMessage } from './useChat'

export function MessageList({ messages, thinking }: { messages: UiMessage[]; thinking: boolean }) {
  const endRef = useRef<HTMLDivElement>(null)
  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: 'smooth', block: 'end' })
  }, [messages, thinking])

  return (
    <div className="flex-1 space-y-3 overflow-y-auto p-4" aria-live="polite">
      {messages.length === 0 && !thinking && (
        <p className="py-10 text-center text-sm text-gray-500">
          Try: “Invite everyone who attended last week’s webinar but hasn’t left a review.”
        </p>
      )}
      {messages.map((m) => <MessageBubble key={m.id} message={m} />)}
      {thinking && (
        <div className="flex items-center gap-2 text-sm text-gray-500"><Spinner label="Thinking" /> Thinking…</div>
      )}
      <div ref={endRef} />
    </div>
  )
}

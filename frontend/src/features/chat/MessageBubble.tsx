import { cardRegistry } from './cardRegistry'
import type { UiMessage } from './useChat'

export function MessageBubble({ message }: { message: UiMessage }) {
  const isUser = message.role === 'user'
  const tone = isUser
    ? 'bg-indigo-600 text-white'
    : message.error
      ? 'border border-red-200 bg-red-50 text-red-800'
      : 'border border-gray-200 bg-white text-gray-900'
  return (
    <div className={`flex ${isUser ? 'justify-end' : 'justify-start'}`}>
      <div className={`flex max-w-[85%] flex-col gap-2 ${isUser ? 'items-end' : 'items-start'}`}>
        <div className={`whitespace-pre-wrap rounded-2xl px-4 py-2 text-sm ${tone}`} role={message.error ? 'alert' : undefined}>
          {message.content}
        </div>
        {message.cards.map((card) => {
          const Card = cardRegistry[card.type]
          return Card ? <Card key={`${card.type}-${card.id}`} id={card.id} /> : null
        })}
      </div>
    </div>
  )
}

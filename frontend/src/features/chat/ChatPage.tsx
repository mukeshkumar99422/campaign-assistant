import { Button } from '../../components/ui/Button'
import { Spinner } from '../../components/ui/Spinner'
import { ChatInput } from './ChatInput'
import { MessageList } from './MessageList'
import { useChat } from './useChat'

export function ChatPage() {
  const { messages, sending, restoring, send, newChat } = useChat()
  return (
    <div className="flex h-[calc(100vh-10rem)] min-h-[28rem] flex-col rounded-xl border border-gray-200 bg-gray-50 shadow-sm">
      <div className="flex items-center justify-between border-b border-gray-200 bg-white px-4 py-2 rounded-t-xl">
        <h1 className="text-sm font-semibold">Chat</h1>
        <Button variant="secondary" onClick={newChat} disabled={sending}>New chat</Button>
      </div>
      {restoring ? <div className="flex flex-1 items-center justify-center"><Spinner /></div> : <MessageList messages={messages} thinking={sending} />}
      <div className="bg-white rounded-b-xl"><ChatInput disabled={sending || restoring} onSend={(t) => void send(t)} /></div>
    </div>
  )
}

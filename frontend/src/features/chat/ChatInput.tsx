import { useState } from 'react'
import type { KeyboardEvent } from 'react'
import { Button } from '../../components/ui/Button'
import { Textarea } from '../../components/ui/Textarea'

const MAX = 1000

export function ChatInput({ disabled, onSend }: { disabled: boolean; onSend: (text: string) => void }) {
  const [text, setText] = useState('')

  const submit = () => {
    if (!text.trim() || disabled) return
    onSend(text)
    setText('')
  }
  // Enter sends, Shift+Enter adds a line.
  const onKeyDown = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault()
      submit()
    }
  }

  return (
    <div className="flex items-end gap-2 border-t border-gray-200 p-3">
      <div className="flex-1">
        <Textarea aria-label="Message" rows={2} maxLength={MAX} placeholder="Ask about participants or campaigns…" value={text} onChange={(e) => setText(e.target.value)} onKeyDown={onKeyDown} />
      </div>
      <Button onClick={submit} disabled={disabled || !text.trim()}>Send</Button>
    </div>
  )
}

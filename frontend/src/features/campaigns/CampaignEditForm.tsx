import { useState } from 'react'
import type { FormEvent } from 'react'
import type { CampaignPatch } from '../../api/campaigns'
import type { Campaign } from '../../api/types'
import { Alert } from '../../components/ui/Alert'
import { Button } from '../../components/ui/Button'
import { Input } from '../../components/ui/Input'
import { Textarea } from '../../components/ui/Textarea'

// Same limits as the server.
export const LIMITS = { name: 100, subject: 150, message: 5000 }

function onlyNamePlaceholder(text: string): boolean {
  return [...text.matchAll(/\{\{(.*?)\}\}/g)].every((m) => m[1] === 'name')
}

interface Props {
  campaign: Campaign
  pending: boolean
  onSave: (patch: CampaignPatch) => Promise<boolean>
  onCancel: () => void
}

export function CampaignEditForm({ campaign, pending, onSave, onCancel }: Props) {
  const [name, setName] = useState(campaign.name)
  const [subject, setSubject] = useState(campaign.subject)
  const [message, setMessage] = useState(campaign.message)
  const [error, setError] = useState<string | null>(null)

  const submit = async (e: FormEvent) => {
    e.preventDefault()
    const n = name.trim(), s = subject.replace(/\s+/g, ' ').trim(), m = message.trim()
    if (!n || !s || !m) return setError('Name, subject and message cannot be empty.')
    if (!onlyNamePlaceholder(s) || !onlyNamePlaceholder(m)) return setError('The only placeholder allowed is {{name}}.')
    setError(null)
    const patch: CampaignPatch = {}
    if (n !== campaign.name) patch.name = n
    if (s !== campaign.subject) patch.subject = s
    if (m !== campaign.message) patch.message = m
    if (Object.keys(patch).length === 0) return onCancel()
    if (await onSave(patch)) onCancel()
  }

  return (
    <form onSubmit={submit} className="space-y-3">
      <Input label="Name" value={name} maxLength={LIMITS.name} onChange={(e) => setName(e.target.value)} />
      <Input label="Subject" value={subject} maxLength={LIMITS.subject} onChange={(e) => setSubject(e.target.value)} />
      <Textarea label="Message" rows={6} value={message} maxLength={LIMITS.message} onChange={(e) => setMessage(e.target.value)} />
      <p className="text-xs text-gray-500">Use {'{{name}}'} to insert the recipient’s name.</p>
      {error && <Alert>{error}</Alert>}
      <div className="flex gap-2">
        <Button type="submit" disabled={pending}>{pending ? 'Saving…' : 'Save'}</Button>
        <Button variant="secondary" onClick={onCancel} disabled={pending}>Cancel</Button>
      </div>
    </form>
  )
}

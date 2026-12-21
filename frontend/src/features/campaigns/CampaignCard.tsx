import { useState } from 'react'
import { Alert } from '../../components/ui/Alert'
import { Button } from '../../components/ui/Button'
import { ConfirmDialog } from '../../components/ui/ConfirmDialog'
import { Spinner } from '../../components/ui/Spinner'
import { CampaignEditForm } from './CampaignEditForm'
import { StatusBadge } from './StatusBadge'
import { useCampaign } from './useCampaign'

export function CampaignCard({ id }: { id: number }) {
  const { campaign, loading, pending, error, notice, edit, approve, reject, reload } = useCampaign(id)
  const [editing, setEditing] = useState(false)
  const [confirm, setConfirm] = useState<'approve' | 'reject' | null>(null)

  if (loading) return <div className="rounded-xl border border-gray-200 bg-white p-4"><Spinner label="Loading campaign" /></div>
  if (!campaign) return <Alert>{error ?? 'Campaign not found'}</Alert>

  const can = (a: 'edit' | 'approve' | 'reject') => campaign.allowed_actions.includes(a)
  const extra = campaign.recipient_count - campaign.recipient_preview.length

  const onConfirm = async () => {
    const kind = confirm
    await (kind === 'approve' ? approve() : reject())
    setConfirm(null)
  }

  return (
    <article className="w-full rounded-xl border border-gray-200 bg-white p-4 shadow-sm" aria-label={`Campaign ${campaign.name}`}>
      <div className="flex items-start justify-between gap-3">
        <h3 className="font-semibold">{campaign.name}</h3>
        <StatusBadge status={campaign.status} />
      </div>

      {editing ? (
        <div className="mt-3">
          <CampaignEditForm campaign={campaign} pending={pending} onSave={edit} onCancel={() => setEditing(false)} />
        </div>
      ) : (
        <dl className="mt-3 space-y-2 text-sm">
          <div><dt className="text-xs font-medium text-gray-500">Subject</dt><dd>{campaign.subject}</dd></div>
          <div><dt className="text-xs font-medium text-gray-500">Message</dt><dd className="whitespace-pre-wrap">{campaign.message}</dd></div>
          <div>
            <dt className="text-xs font-medium text-gray-500">Recipients ({campaign.recipient_count})</dt>
            <dd>
              {campaign.recipient_preview.join(', ') || '—'}
              {extra > 0 && <span className="text-gray-500"> and {extra} more</span>}
            </dd>
          </div>
          {campaign.status === 'approved' && (
            <div className="flex items-center gap-3">
              <span>Delivered: <strong>{campaign.delivered_count}</strong> of {campaign.recipient_count}</span>
              <Button variant="secondary" className="px-2 py-1 text-xs" onClick={() => void reload()} disabled={pending}>Refresh</Button>
            </div>
          )}
        </dl>
      )}

      {error && <div className="mt-3"><Alert>{error}</Alert></div>}
      {notice && <div className="mt-3"><Alert tone="info">{notice}</Alert></div>}

      {!editing && campaign.allowed_actions.length > 0 && (
        <div className="mt-4 flex flex-wrap gap-2">
          {can('edit') && <Button variant="secondary" onClick={() => setEditing(true)} disabled={pending}>Edit</Button>}
          {can('approve') && <Button onClick={() => setConfirm('approve')} disabled={pending}>Approve</Button>}
          {can('reject') && <Button variant="danger" onClick={() => setConfirm('reject')} disabled={pending}>Reject</Button>}
        </div>
      )}

      <ConfirmDialog
        open={confirm === 'approve'}
        title="Approve this campaign?"
        confirmLabel="Approve and queue"
        pending={pending}
        onConfirm={() => void onConfirm()}
        onCancel={() => setConfirm(null)}
      >
        Emails will be queued for <strong>{campaign.recipient_count}</strong> recipient{campaign.recipient_count === 1 ? '' : 's'}. This cannot be undone.
      </ConfirmDialog>
      <ConfirmDialog
        open={confirm === 'reject'}
        title="Reject this campaign?"
        confirmLabel="Reject"
        danger
        pending={pending}
        onConfirm={() => void onConfirm()}
        onCancel={() => setConfirm(null)}
      >
        Nothing will be sent. You can still edit or approve a rejected campaign later.
      </ConfirmDialog>
    </article>
  )
}

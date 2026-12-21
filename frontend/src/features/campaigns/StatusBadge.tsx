import type { CampaignStatus } from '../../api/types'

const styles: Record<CampaignStatus, string> = {
  draft: 'bg-amber-100 text-amber-800',
  approved: 'bg-green-100 text-green-800',
  rejected: 'bg-gray-200 text-gray-700',
}

export function StatusBadge({ status }: { status: CampaignStatus }) {
  return <span className={`rounded-full px-2.5 py-0.5 text-xs font-medium capitalize ${styles[status]}`}>{status}</span>
}

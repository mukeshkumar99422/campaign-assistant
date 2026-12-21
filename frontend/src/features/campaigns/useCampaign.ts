import { useCallback, useEffect, useState } from 'react'
import * as api from '../../api/campaigns'
import type { CampaignPatch } from '../../api/campaigns'
import { ApiError } from '../../api/client'
import type { Campaign } from '../../api/types'

const CONFLICT_MESSAGE = 'The campaign changed or was already processed. It has been refreshed.'

/** Data logic for one campaign card. Components stay presentational. */
export function useCampaign(id: number) {
  const [campaign, setCampaign] = useState<Campaign | null>(null)
  const [loading, setLoading] = useState(true)
  const [pending, setPending] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)

  const refresh = useCallback(async () => {
    try {
      setCampaign(await api.getCampaign(id))
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Could not load the campaign')
    }
  }, [id])

  useEffect(() => {
    let cancelled = false
    api
      .getCampaign(id)
      .then((c) => !cancelled && setCampaign(c))
      .catch((e) => !cancelled && setError(e instanceof Error ? e.message : 'Could not load the campaign'))
      .finally(() => !cancelled && setLoading(false))
    return () => {
      cancelled = true
    }
  }, [id])

  /** Runs a write. The card updates in place from the response. 409 shows a message and refetches. */
  const run = useCallback(
    async (action: (c: Campaign) => Promise<Campaign>): Promise<boolean> => {
      if (!campaign) return false
      setPending(true)
      setError(null)
      setNotice(null)
      try {
        const updated = await action(campaign)
        setCampaign(updated)
        return true
      } catch (e) {
        if (e instanceof ApiError && e.status === 409) {
          setError(CONFLICT_MESSAGE)
          await refresh()
        } else {
          setError(e instanceof Error ? e.message : 'Something went wrong')
        }
        return false
      } finally {
        setPending(false)
      }
    },
    [campaign, refresh],
  )

  const edit = (patch: CampaignPatch) => run((c) => api.editCampaign(c.id, patch, c.version))
  const reject = () => run((c) => api.rejectCampaign(c.id, c.version))
  const approve = async () => {
    const ok = await run((c) => api.approveCampaign(c.id, c.version))
    return ok
  }

  useEffect(() => {
    if (campaign?.status === 'approved' && campaign.queued_count !== undefined && campaign.queued_count < campaign.recipient_count) {
      setNotice(`${campaign.queued_count} of ${campaign.recipient_count} emails were queued. The rest will be retried automatically.`)
    }
  }, [campaign])

  const reload = async () => {
    setPending(true)
    setError(null)
    await refresh()
    setPending(false)
  }

  return { campaign, loading, pending, error, notice, edit, approve, reject, reload }
}

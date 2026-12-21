import type { ComponentType } from 'react'
import { CampaignCard } from '../campaigns/CampaignCard'

// A new card type needs one entry here and no change to the message renderer.
export const cardRegistry: Record<string, ComponentType<{ id: number }>> = {
  campaign: CampaignCard,
}

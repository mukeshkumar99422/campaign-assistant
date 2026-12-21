export interface User {
  id: number
  name: string
  login_id: string
  brand_name: string
}

export type CampaignStatus = 'draft' | 'approved' | 'rejected'
export type CampaignAction = 'edit' | 'approve' | 'reject'

export interface Campaign {
  id: number
  name: string
  subject: string
  message: string
  status: CampaignStatus
  version: number
  recipient_count: number
  recipient_preview: string[]
  delivered_count: number
  created_at: string
  approved_at: string | null
  allowed_actions: CampaignAction[]
  queued_count?: number
}

export interface CardRef {
  type: string
  id: number
}

export interface ChatError {
  code: string
  message: string
}

export interface ChatResponse {
  conversation_id: string
  reply: string
  cards: CardRef[]
  error: ChatError | null
}

export interface TranscriptMessage {
  role: 'user' | 'assistant'
  content: string
  cards: CardRef[]
  error: ChatError | null
}

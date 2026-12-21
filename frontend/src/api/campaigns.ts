import { api } from './client'
import type { Campaign } from './types'

export interface CampaignPatch {
  name?: string
  subject?: string
  message?: string
}

export const getCampaign = (id: number) => api<Campaign>(`/campaigns/${id}`)

export const editCampaign = (id: number, patch: CampaignPatch, expectedVersion: number) =>
  api<Campaign>(`/campaigns/${id}`, { method: 'PATCH', body: { ...patch, expected_version: expectedVersion } })

export const approveCampaign = (id: number, expectedVersion: number) =>
  api<Campaign>(`/campaigns/${id}/approve`, { method: 'POST', body: { expected_version: expectedVersion } })

export const rejectCampaign = (id: number, expectedVersion: number) =>
  api<Campaign>(`/campaigns/${id}/reject`, { method: 'POST', body: { expected_version: expectedVersion } })

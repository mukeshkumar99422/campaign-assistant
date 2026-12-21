import { api } from './client'
import type { ChatResponse, TranscriptMessage } from './types'

export const sendMessage = (message: string, conversationId: string | null) =>
  api<ChatResponse>('/chat', { method: 'POST', body: { message, conversation_id: conversationId } })

export const getTranscript = (conversationId: string) =>
  api<{ messages: TranscriptMessage[] }>(`/chat/conversations/${conversationId}/messages`)

import api from "./api"

export interface CpeDiagnostics {
  device_id: string | null
  subscription_id: string | null
  customer_id: string | null
  router_id: string | null
  router_name: string | null
  status: "online" | "offline" | "unavailable" | string
  available: boolean
  online: boolean | null
  connection_type: string | null
  assigned_ip: string | null
  mac_address: string | null
  latency_ms: number | null
  packet_loss_pct: number | null
  uptime: string | null
  uptime_seconds: number | null
  last_seen: string | null
  error: string | null
  checked_at: string
}

export interface CpePingResult {
  success: boolean
  target: string | null
  latency_ms: number | null
  packet_loss_pct: number | null
  packets_sent: number | null
  packets_received: number | null
  error: string | null
  checked_at: string
}

export async function getCpeDiagnostics(deviceId: string) {
  const res = await api.get(`/cpe/${deviceId}/diagnostics`)
  return res.data as CpeDiagnostics
}

export async function pingCpe(deviceId: string) {
  const res = await api.post(`/cpe/${deviceId}/ping`)
  return res.data as CpePingResult
}

export async function getSubscriptionDiagnostics(subscriptionId: string) {
  const res = await api.get(`/subscriptions/${subscriptionId}/diagnostics`)
  return res.data as CpeDiagnostics
}

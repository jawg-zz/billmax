import api from "./api"

export interface HotspotVoucher {
  id: string
  organization_id: string
  code: string
  plan_name: string
  data_limit_mb: number | null
  time_limit_minutes: number | null
  price: number
  status: string
  batch_id: string
  customer_id: string | null
  phone: string | null
  mpesa_transaction_id: string | null
  created_at: string | null
  activated_at: string | null
  expires_at: string | null
  used_at: string | null
}

export interface HotspotVoucherListResponse {
  total: number
  vouchers: HotspotVoucher[]
}

export interface HotspotVoucherBatch {
  batch_id: string
  count: number
  vouchers: HotspotVoucher[]
}

export interface HotspotVoucherStats {
  unused: number
  active: number
  used: number
  expired: number
  revoked: number
  total: number
}

export interface GenerateVoucherInput {
  count: number
  price: number
  plan_name: string
  data_limit_mb?: number | null
  time_limit_minutes?: number | null
  prefix?: string | null
}

export async function generateVouchers(data: GenerateVoucherInput) {
  const res = await api.post("/hotspot/vouchers/generate", data)
  return res.data as HotspotVoucherBatch
}

export async function listVouchers(params?: {
  status?: string
  batch_id?: string
  search?: string
  skip?: number
  limit?: number
}) {
  const res = await api.get("/hotspot/vouchers", { params })
  return res.data as HotspotVoucherListResponse
}

export async function getVoucherStats() {
  const res = await api.get("/hotspot/vouchers/stats")
  return res.data as HotspotVoucherStats
}

export async function revokeVoucher(id: string) {
  const res = await api.post(`/hotspot/vouchers/${id}/revoke`)
  return res.data as HotspotVoucher
}

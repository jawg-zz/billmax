import api from "./api"

export function hotspotRedeemUrl(code: string): string {
  return `${window.location.origin}/hotspot?code=${encodeURIComponent(code)}`
}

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

// ---------------------------------------------------------------------------
// Public buy / redeem flow
// ---------------------------------------------------------------------------

export interface HotspotPlan {
  id: string
  name: string
  description: string | null
  price: number | null
  data_limit_mb: number | null
  time_limit_minutes: number | null
  prefix: string | null
}

export interface HotspotPlansResponse {
  currency: string
  plans: HotspotPlan[]
}

export interface PurchaseHotspotInput {
  phone: string
  organization_id?: string
  plan_id?: string
  plan_name?: string
  price?: number
  data_limit_mb?: number | null
  time_limit_minutes?: number | null
}

export interface HotspotPurchaseResponse {
  success: boolean
  status: string
  checkout_request_id: string | null
  payment_reference: string
  amount: number
  plan_name: string
  message?: string
}

export interface HotspotPurchaseStatusResponse {
  status: string
  code: string | null
  voucher: HotspotVoucher | null
  checkout_request_id?: string | null
  payment_reference?: string | null
  sms_sent?: boolean
  message?: string
}

export interface SendVoucherSmsResponse {
  success?: boolean
  sent?: boolean
  sms_sent?: boolean
  phone?: string
  provider?: string
  message?: string
  detail?: string
}

export interface HotspotConnectInput {
  code: string
  mac?: string
  ip?: string
}

export interface HotspotConnectResponse {
  status: string
  online: boolean
  authorized: boolean
  code: string
  expires_at: string | null
  voucher: HotspotVoucher | null
  message?: string
}

export async function connectHotspotDevice(data: HotspotConnectInput) {
  const res = await api.post("/hotspot/connect", data)
  return res.data as HotspotConnectResponse
}

export async function listHotspotPlans(organizationId?: string) {
  const res = await api.get("/hotspot/plans", {
    params: organizationId ? { organization_id: organizationId } : undefined,
  })
  return res.data as HotspotPlansResponse
}

export async function purchaseHotspot(data: PurchaseHotspotInput) {
  const res = await api.post("/hotspot/purchase", data)
  return res.data as HotspotPurchaseResponse
}

export async function getHotspotPurchaseStatus(checkoutRequestId: string) {
  const res = await api.get(`/hotspot/purchase/${checkoutRequestId}`)
  return res.data as HotspotPurchaseStatusResponse
}

export async function getHotspotVoucherStatus(code: string) {
  const res = await api.get("/hotspot/status", { params: { code } })
  return res.data as HotspotVoucher
}

export async function redeemHotspotVoucher(code: string) {
  const res = await api.post("/hotspot/redeem", { code })
  return res.data as HotspotVoucher
}

export async function sendVoucherSms(id: string, phone?: string) {
  const res = await api.post(`/hotspot/vouchers/${id}/send-sms`, phone ? { phone } : {})
  return res.data as SendVoucherSmsResponse
}

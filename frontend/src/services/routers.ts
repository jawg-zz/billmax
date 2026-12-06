import api from "./api"

export interface Router {
  id: string
  organization_id: string
  name: string
  ip_address: string
  api_port: number
  username: string
  secret: string | null
  type: string
  location: string | null
  is_active: boolean
  use_tls?: boolean
  last_seen_at?: string | null
  last_status?: string | null
  last_error?: string | null
  created_at: string
  updated_at: string
}

export interface RouterCreate {
  name: string
  ip_address: string
  api_port?: number
  username: string
  password?: string
  secret?: string
  type?: string
  location?: string
  is_active?: boolean
  use_tls?: boolean
}

export interface RouterUpdate {
  name?: string
  ip_address?: string
  api_port?: number
  username?: string
  password?: string
  secret?: string
  type?: string
  location?: string
  is_active?: boolean
  use_tls?: boolean
}

export interface RouterProbeServices {
  hotspot?: boolean
  ppp?: boolean
  dhcp?: boolean
  wireless?: boolean
}

export interface RouterProbeDetails {
  host: string
  port: number
  use_tls: boolean
  identity?: string | null
  version?: string | null
  board_name?: string | null
  services?: RouterProbeServices
}

export interface RouterDiagnostic {
  code: string
  hint: string
}

export interface RouterProbeRequest {
  host: string
  port?: number
  username: string
  password: string
  type?: string
  use_tls?: boolean
}

export interface RouterProbeResponse {
  success: boolean
  message: string
  details?: RouterProbeDetails | null
  diagnostics?: RouterDiagnostic | null
}

export interface RouterTestConnectionResponse {
  success: boolean
  message: string
  details: Record<string, unknown> | null
}

export async function listRouters(params?: { skip?: number; limit?: number }) {
  const res = await api.get("/routers", { params })
  return res.data as Router[]
}

export async function getRouter(id: string) {
  const res = await api.get(`/routers/${id}`)
  return res.data as Router
}

export async function createRouter(data: RouterCreate) {
  const res = await api.post("/routers", data)
  return res.data as Router
}

export async function updateRouter(id: string, data: RouterUpdate) {
  const res = await api.put(`/routers/${id}`, data)
  return res.data as Router
}

export async function deleteRouter(id: string) {
  await api.delete(`/routers/${id}`)
}

export async function probeRouter(data: RouterProbeRequest) {
  const res = await api.post("/routers/probe", data)
  return res.data as RouterProbeResponse
}

export async function testRouterConnection(id: string) {
  const res = await api.post(`/routers/${id}/test-connection`)
  return res.data as RouterTestConnectionResponse
}

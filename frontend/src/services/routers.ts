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

export async function testRouterConnection(id: string) {
  const res = await api.post(`/routers/${id}/test-connection`)
  return res.data as RouterTestConnectionResponse
}

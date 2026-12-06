import api from "./api"

export interface IpPool {
  id: string
  organization_id: string
  router_id: string | null
  name: string
  subnet: string
  range_start: string
  range_end: string
  gateway: string | null
  dns_servers: string | null
  is_active: boolean
  created_at: string
  updated_at: string
}

export interface IpPoolCreate {
  name: string
  subnet: string
  range_start: string
  range_end: string
  router_id?: string | null
  gateway?: string
  dns_servers?: string
  is_active?: boolean
}

export interface IpPoolUpdate {
  name?: string
  subnet?: string
  range_start?: string
  range_end?: string
  router_id?: string | null
  gateway?: string
  dns_servers?: string
  is_active?: boolean
}

export interface IpPoolUtilization {
  pool_id: string
  pool_name: string
  subnet: string
  total_ips: number
  allocated_ips: number
  reserved_ips: number
  free_ips: number
  utilization_percentage: number
}

export interface IpAssignment {
  id: string
  organization_id: string
  pool_id: string
  ip_address: string
  mac_address: string | null
  status: string
  customer_id: string | null
  subscription_id: string | null
  cpe_device_id: string | null
  description: string | null
  allocated_at: string
  released_at: string | null
  created_at: string
  updated_at: string
}

export interface IpAllocateRequest {
  ip_address?: string
  customer_id?: string
  subscription_id?: string
  cpe_device_id?: string
  mac_address?: string
  description?: string
  status?: string
}

export async function listIpPools(params?: { skip?: number; limit?: number }) {
  const res = await api.get("/ipam/pools", { params })
  return res.data as IpPool[]
}

export async function getIpPool(id: string) {
  const res = await api.get(`/ipam/pools/${id}`)
  return res.data as IpPool
}

export async function createIpPool(data: IpPoolCreate) {
  const res = await api.post("/ipam/pools", data)
  return res.data as IpPool
}

export async function updateIpPool(id: string, data: IpPoolUpdate) {
  const res = await api.put(`/ipam/pools/${id}`, data)
  return res.data as IpPool
}

export async function deleteIpPool(id: string) {
  await api.delete(`/ipam/pools/${id}`)
}

export async function getPoolUtilization(id: string) {
  const res = await api.get(`/ipam/pools/${id}/utilization`)
  return res.data as IpPoolUtilization
}

export async function listPoolAssignments(
  poolId: string,
  params?: { skip?: number; limit?: number; status?: string },
) {
  const res = await api.get(`/ipam/pools/${poolId}/assignments`, { params })
  return res.data as IpAssignment[]
}

export async function allocateIp(poolId: string, data: IpAllocateRequest) {
  const res = await api.post(`/ipam/pools/${poolId}/allocate`, data)
  return res.data as IpAssignment
}

export async function releaseAssignment(assignmentId: string) {
  const res = await api.post(`/ipam/assignments/${assignmentId}/release`)
  return res.data as IpAssignment
}

export async function listAssignments(params?: {
  skip?: number
  limit?: number
  pool_id?: string
  status?: string
  customer_id?: string
  subscription_id?: string
}) {
  const res = await api.get("/ipam/assignments", { params })
  return res.data as IpAssignment[]
}

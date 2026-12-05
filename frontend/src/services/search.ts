import api from "./api"

export type SearchResultType =
  | "customer"
  | "invoice"
  | "subscription"
  | "cpe_device"
  | "plan"
  | "ticket"

export interface SearchResultItem {
  type: SearchResultType
  id: string
  title: string
  subtitle: string
  path: string
}

export interface SearchResults {
  customers: SearchResultItem[]
  invoices: SearchResultItem[]
  subscriptions: SearchResultItem[]
  cpe_devices: SearchResultItem[]
  plans: SearchResultItem[]
  tickets: SearchResultItem[]
}

export async function globalSearch(q: string, limit = 5): Promise<SearchResults> {
  const res = await api.get("/search", { params: { q, limit } })
  return res.data as SearchResults
}

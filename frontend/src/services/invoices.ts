import api from "./api"

export interface Invoice {
  id: string
  invoice_number: string
  customer_id: string
  subscription_id: string | null
  issue_date: string
  due_date: string
  subtotal: number
  vat_amount: number
  total: number
  balance_due: number
  status: string
  notes: string | null
  created_at: string
  items: InvoiceItem[]
}

export interface InvoiceItem {
  id: string
  description: string
  quantity: number
  unit_price: number
  total: number
  is_taxable: boolean
  tax_rate: number
  tax_amount: number
}

export interface InvoiceItemCreate {
  description: string
  quantity: number
  unit_price: number
  is_taxable?: boolean
}

export interface InvoiceCreate {
  customer_id: string
  subscription_id?: string | null
  issue_date: string
  due_date: string
  items: InvoiceItemCreate[]
  notes?: string | null
}

export async function listInvoices(params?: {
  skip?: number
  limit?: number
  status?: string
  customer_id?: string
}) {
  const res = await api.get("/invoices", { params })
  return res.data as Invoice[]
}

export async function getInvoice(id: string) {
  const res = await api.get(`/invoices/${id}`)
  return res.data as Invoice
}

export async function createInvoice(data: InvoiceCreate) {
  const res = await api.post("/invoices", data)
  return res.data as Invoice
}

export async function sendInvoice(id: string) {
  const res = await api.post(`/invoices/${id}/send`)
  return res.data
}

export async function recordPayment(
  id: string,
  data: { amount: number; payment_method: string; transaction_code?: string }
) {
  const res = await api.post(`/invoices/${id}/payment`, data)
  return res.data
}

export async function downloadPdf(id: string) {
  const res = await api.get(`/invoices/${id}/pdf`, { responseType: "blob" })
  const url = URL.createObjectURL(res.data)
  const a = document.createElement("a")
  a.href = url
  a.download = `invoice-${id.slice(0, 8)}.pdf`
  a.click()
  URL.revokeObjectURL(url)
}

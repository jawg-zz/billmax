import { useState } from "react"
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query"
import {
  generateVouchers,
  listVouchers,
  getVoucherStats,
  revokeVoucher,
  type HotspotVoucher,
  type HotspotVoucherBatch,
} from "@/services/hotspot"
import { PageHeader } from "@/components/shared/PageHeader"
import { PageTransition } from "@/components/shared/PageTransition"
import { DataTable, type Column } from "@/components/shared/DataTable"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Select } from "@/components/ui/select"
import { Badge } from "@/components/ui/badge"
import { FormField } from "@/components/ui/FormField"
import { Card, CardContent } from "@/components/ui/card"
import { EmptyState } from "@/components/ui/EmptyState"
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogTrigger } from "@/components/ui/dialog"
import { useToast } from "@/components/ui/Toaster"
import {
  Plus, Search, Copy, Printer, Ticket, Wifi, CheckCircle2, XCircle, Ban,
} from "lucide-react"

const FILTER_OPTIONS = [
  { value: "", label: "All statuses" },
  { value: "unused", label: "Unused" },
  { value: "active", label: "Active" },
  { value: "used", label: "Used" },
  { value: "expired", label: "Expired" },
  { value: "revoked", label: "Revoked" },
]

const statusVariant = (status: string): "success" | "warning" | "destructive" | "secondary" | "default" => {
  switch (status) {
    case "active":
      return "success"
    case "unused":
      return "secondary"
    case "expired":
      return "warning"
    case "revoked":
      return "destructive"
    default:
      return "default"
  }
}

interface GenerateForm {
  count: number
  price: number
  plan_name: string
  data_limit_mb: string
  time_limit_minutes: string
  prefix: string
}

const emptyForm = (): GenerateForm => ({
  count: 10,
  price: 50,
  plan_name: "Hotspot",
  data_limit_mb: "",
  time_limit_minutes: "",
  prefix: "",
})

const formatDate = (value: string | null) =>
  value ? new Date(value).toLocaleString() : "—"

export function HotspotVouchersPage() {
  const { toast } = useToast()
  const queryClient = useQueryClient()
  const [generateOpen, setGenerateOpen] = useState(false)
  const [form, setForm] = useState<GenerateForm>(emptyForm())
  const [status, setStatus] = useState("")
  const [search, setSearch] = useState("")
  const [lastBatch, setLastBatch] = useState<HotspotVoucherBatch | null>(null)

  const { data: stats } = useQuery({
    queryKey: ["hotspot-voucher-stats"],
    queryFn: getVoucherStats,
  })

  const { data: voucherData, isLoading } = useQuery({
    queryKey: ["hotspot-vouchers", status, search],
    queryFn: () =>
      listVouchers({
        status: status || undefined,
        search: search.trim() || undefined,
        limit: 500,
      }),
  })

  const vouchers = voucherData?.vouchers ?? []

  const invalidate = () => {
    queryClient.invalidateQueries({ queryKey: ["hotspot-vouchers"] })
    queryClient.invalidateQueries({ queryKey: ["hotspot-voucher-stats"] })
  }

  const generateMut = useMutation({
    mutationFn: () =>
      generateVouchers({
        count: form.count,
        price: form.price,
        plan_name: form.plan_name || "Hotspot",
        data_limit_mb: form.data_limit_mb ? Number(form.data_limit_mb) : null,
        time_limit_minutes: form.time_limit_minutes ? Number(form.time_limit_minutes) : null,
        prefix: form.prefix.trim() || null,
      }),
    onSuccess: (batch) => {
      invalidate()
      setGenerateOpen(false)
      setForm(emptyForm())
      setLastBatch(batch)
      toast("success", "Vouchers generated", `${batch.count} codes ready to print or share`)
    },
    onError: (error: unknown) => {
      const detail = (error as { response?: { data?: { detail?: string } } }).response?.data?.detail
      toast("error", "Failed to generate vouchers", detail)
    },
  })

  const revokeMut = useMutation({
    mutationFn: (id: string) => revokeVoucher(id),
    onSuccess: () => {
      invalidate()
      toast("success", "Voucher revoked")
    },
    onError: (error: unknown) => {
      const detail = (error as { response?: { data?: { detail?: string } } }).response?.data?.detail
      toast("error", "Failed to revoke voucher", detail)
    },
  })

  const copyText = async (text: string, label = "Copied to clipboard") => {
    try {
      await navigator.clipboard.writeText(text)
      toast("success", label)
    } catch {
      toast("error", "Could not copy to clipboard")
    }
  }

  const copyAll = () => {
    if (!vouchers.length) return
    void copyText(vouchers.map((v) => v.code).join("\n"), `${vouchers.length} codes copied`)
  }

  const printCodes = () => {
    if (!vouchers.length) return
    const win = window.open("", "_blank")
    if (!win) {
      toast("error", "Allow pop-ups to print voucher codes")
      return
    }
    const rows = vouchers
      .map(
        (v) =>
          `<tr><td>${v.code}</td><td>${v.plan_name}</td><td>KES ${v.price.toLocaleString()}</td><td>${
            v.data_limit_mb ? `${v.data_limit_mb} MB` : "—"
          }</td><td>${v.time_limit_minutes ? `${v.time_limit_minutes} min` : "—"}</td></tr>`,
      )
      .join("")
    win.document.write(
      `<html><head><title>Hotspot Vouchers</title><style>body{font-family:system-ui,sans-serif;padding:24px}table{width:100%;border-collapse:collapse}th,td{border:1px solid #ddd;padding:8px;text-align:left;font-size:13px}th{background:#f3f4f6}h1{font-size:18px}</style></head><body><h1>Hotspot Vouchers</h1><table><thead><tr><th>Code</th><th>Plan</th><th>Price</th><th>Data</th><th>Time</th></tr></thead><tbody>${rows}</tbody></table></body></html>`,
    )
    win.document.close()
    win.focus()
    win.print()
  }

  const columns: Column<HotspotVoucher>[] = [
    {
      key: "code",
      header: "Code",
      sortable: true,
      cell: (v) => (
        <div className="flex items-center gap-2">
          <span className="font-mono font-semibold tracking-wide">{v.code}</span>
          <Button
            variant="ghost"
            size="icon"
            title="Copy code"
            onClick={(e) => {
              e.stopPropagation()
              void copyText(v.code, `Copied ${v.code}`)
            }}
          >
            <Copy className="h-3.5 w-3.5" />
          </Button>
        </div>
      ),
    },
    { key: "plan_name", header: "Plan", sortable: true },
    {
      key: "price",
      header: "Price",
      sortable: true,
      sortValue: (v) => v.price,
      cell: (v) => <span className="tabular-nums">KES {v.price.toLocaleString()}</span>,
    },
    {
      key: "limits",
      header: "Limits",
      hideOnMobile: true,
      cell: (v) => (
        <span className="text-muted-foreground">
          {v.data_limit_mb ? `${v.data_limit_mb} MB` : "No data cap"} ·{" "}
          {v.time_limit_minutes ? `${v.time_limit_minutes} min` : "No time limit"}
        </span>
      ),
    },
    {
      key: "status",
      header: "Status",
      sortable: true,
      cell: (v) => <Badge variant={statusVariant(v.status)}>{v.status}</Badge>,
    },
    {
      key: "created_at",
      header: "Created",
      hideOnMobile: true,
      sortValue: (v) => v.created_at ?? "",
      cell: (v) => <span className="text-muted-foreground">{formatDate(v.created_at)}</span>,
    },
    {
      key: "actions",
      header: "",
      cell: (v) => (
        <div className="flex justify-end">
          {(v.status === "unused" || v.status === "active") && (
            <Button
              variant="ghost"
              size="icon"
              title="Revoke voucher"
              disabled={revokeMut.isPending}
              onClick={() => {
                if (confirm(`Revoke voucher ${v.code}?`)) revokeMut.mutate(v.id)
              }}
            >
              <Ban className="h-4 w-4 text-destructive" />
            </Button>
          )}
        </div>
      ),
    },
  ]

  const statCards = [
    { label: "Unused", value: stats?.unused ?? 0, icon: Ticket, className: "text-blue-600" },
    { label: "Active", value: stats?.active ?? 0, icon: Wifi, className: "text-emerald-600" },
    { label: "Used", value: stats?.used ?? 0, icon: CheckCircle2, className: "text-slate-600" },
    { label: "Expired / Revoked", value: (stats?.expired ?? 0) + (stats?.revoked ?? 0), icon: XCircle, className: "text-orange-600" },
  ]

  return (
    <PageTransition>
      <div className="space-y-6">
        <PageHeader
          title="Hotspot Vouchers"
          description="Generate, track and redeem prepaid Wi-Fi access codes"
          actions={
            <>
              <Button variant="outline" size="sm" onClick={copyAll} disabled={!vouchers.length}>
                <Copy className="h-4 w-4 mr-1" /> Copy all
              </Button>
              <Button variant="outline" size="sm" onClick={printCodes} disabled={!vouchers.length}>
                <Printer className="h-4 w-4 mr-1" /> Print
              </Button>
              <Dialog open={generateOpen} onOpenChange={setGenerateOpen}>
                <DialogTrigger asChild>
                  <Button><Plus className="h-4 w-4 mr-2" />Generate Batch</Button>
                </DialogTrigger>
                <DialogContent className="sm:max-w-lg">
                  <DialogHeader><DialogTitle>Generate Voucher Batch</DialogTitle></DialogHeader>
                  <form
                    onSubmit={(e) => {
                      e.preventDefault()
                      generateMut.mutate()
                    }}
                    className="space-y-4"
                  >
                    <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                      <FormField label="Count" required>
                        <Input
                          type="number"
                          min={1}
                          max={500}
                          value={form.count}
                          onChange={(e) => setForm({ ...form, count: +e.target.value })}
                        />
                      </FormField>
                      <FormField label="Price (KES)" required>
                        <Input
                          type="number"
                          min={0}
                          value={form.price}
                          onChange={(e) => setForm({ ...form, price: +e.target.value })}
                        />
                      </FormField>
                    </div>
                    <FormField label="Plan Name" required>
                      <Input
                        value={form.plan_name}
                        onChange={(e) => setForm({ ...form, plan_name: e.target.value })}
                        placeholder="e.g. Daily 1GB"
                      />
                    </FormField>
                    <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                      <FormField label="Data Limit (MB)">
                        <Input
                          type="number"
                          min={0}
                          value={form.data_limit_mb}
                          onChange={(e) => setForm({ ...form, data_limit_mb: e.target.value })}
                          placeholder="Optional"
                        />
                      </FormField>
                      <FormField label="Time Limit (minutes)">
                        <Input
                          type="number"
                          min={0}
                          value={form.time_limit_minutes}
                          onChange={(e) => setForm({ ...form, time_limit_minutes: e.target.value })}
                          placeholder="Optional"
                        />
                      </FormField>
                    </div>
                    <FormField label="Code Prefix">
                      <Input
                        value={form.prefix}
                        onChange={(e) => setForm({ ...form, prefix: e.target.value })}
                        placeholder="Optional, e.g. WIFI"
                      />
                    </FormField>
                    <div className="flex flex-col sm:flex-row justify-end gap-2 pt-2">
                      <Button type="button" variant="outline" onClick={() => setGenerateOpen(false)}>
                        Cancel
                      </Button>
                      <Button type="submit" disabled={generateMut.isPending}>
                        {generateMut.isPending ? "Generating..." : `Generate ${form.count || 0}`}
                      </Button>
                    </div>
                  </form>
                </DialogContent>
              </Dialog>
            </>
          }
        />

        <div className="grid grid-cols-2 lg:grid-cols-4 gap-3 md:gap-4">
          {statCards.map((card) => (
            <Card key={card.label} className="transition-all hover:shadow-md">
              <CardContent className="flex items-center justify-between p-4">
                <div>
                  <p className="text-xs font-medium text-muted-foreground">{card.label}</p>
                  <p className="text-2xl font-bold mt-1">{card.value}</p>
                </div>
                <card.icon className={`h-5 w-5 ${card.className}`} />
              </CardContent>
            </Card>
          ))}
        </div>

        {lastBatch && (
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 rounded-md border bg-muted/30 px-4 py-3 text-sm">
            <span>
              Generated <span className="font-semibold">{lastBatch.count}</span> vouchers in batch{" "}
              <span className="font-mono text-xs">{lastBatch.batch_id}</span>
            </span>
            <div className="flex gap-2">
              <Button
                variant="outline"
                size="sm"
                onClick={() =>
                  void copyText(lastBatch.vouchers.map((v) => v.code).join("\n"), "Batch codes copied")
                }
              >
                <Copy className="h-4 w-4 mr-1" /> Copy batch
              </Button>
              <Button variant="ghost" size="sm" onClick={() => setLastBatch(null)}>
                Dismiss
              </Button>
            </div>
          </div>
        )}

        <div className="flex flex-col sm:flex-row items-start sm:items-center gap-3">
          <div className="relative w-full sm:flex-1 sm:max-w-sm">
            <Search className="absolute left-2.5 top-2.5 h-4 w-4 text-muted-foreground" />
            <Input
              placeholder="Search code, plan or phone..."
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              className="pl-8 w-full"
            />
          </div>
          <div className="w-full sm:w-48">
            <Select
              options={FILTER_OPTIONS}
              value={status}
              onChange={(e) => setStatus(e.target.value)}
            />
          </div>
          <span className="text-sm text-muted-foreground">{voucherData?.total ?? 0} vouchers</span>
        </div>

        {!isLoading && vouchers.length === 0 ? (
          <EmptyState
            icon={<Wifi className="h-12 w-12" />}
            title="No hotspot vouchers"
            description="Generate a batch of prepaid Wi-Fi codes to get started"
            action={{ label: "Generate Batch", onClick: () => setGenerateOpen(true) }}
          />
        ) : (
          <DataTable
            columns={columns}
            data={vouchers}
            loading={isLoading}
            pageSize={20}
            minWidth="760px"
            emptyMessage="No vouchers match the selected filters"
          />
        )}
      </div>
    </PageTransition>
  )
}

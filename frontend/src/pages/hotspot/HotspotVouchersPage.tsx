import { useState } from "react"
import { renderToStaticMarkup } from "react-dom/server"
import { QRCodeSVG } from "qrcode.react"
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query"
import {
  generateVouchers,
  listVouchers,
  getVoucherStats,
  revokeVoucher,
  sendVoucherSms,
  hotspotRedeemUrl,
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
  Plus, Search, Copy, Printer, Ticket, Wifi, CheckCircle2, XCircle, Ban, MessageSquare, QrCode,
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

const PRESETS = [
  { priceLabel: "KSh 20", validityLabel: "1 hour", price: 20, minutes: 60, planName: "1 Hour" },
  { priceLabel: "KSh 50", validityLabel: "3 hours", price: 50, minutes: 180, planName: "3 Hours" },
  { priceLabel: "KSh 100", validityLabel: "1 day", price: 100, minutes: 1440, planName: "1 Day" },
  { priceLabel: "KSh 300", validityLabel: "7 days", price: 300, minutes: 10080, planName: "7 Days" },
]

const formatDate = (value: string | null) =>
  value ? new Date(value).toLocaleString() : "—"

const escapeHtml = (value: string) =>
  value.replace(/[&<>"']/g, (char) => {
    switch (char) {
      case "&":
        return "&amp;"
      case "<":
        return "&lt;"
      case ">":
        return "&gt;"
      case '"':
        return "&quot;"
      default:
        return "&#39;"
    }
  })

export function HotspotVouchersPage() {
  const { toast } = useToast()
  const queryClient = useQueryClient()
  const [generateOpen, setGenerateOpen] = useState(false)
  const [form, setForm] = useState<GenerateForm>(emptyForm())
  const [status, setStatus] = useState("")
  const [search, setSearch] = useState("")
  const [lastBatch, setLastBatch] = useState<HotspotVoucherBatch | null>(null)
  const [smsTarget, setSmsTarget] = useState<HotspotVoucher | null>(null)
  const [smsPhone, setSmsPhone] = useState("")
  const [qrTarget, setQrTarget] = useState<HotspotVoucher | null>(null)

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

  const smsMut = useMutation({
    mutationFn: ({ id, phone }: { id: string; phone?: string }) => sendVoucherSms(id, phone),
    onSuccess: (result) => {
      const detail = result?.message || (result?.phone ? `Sent to ${result.phone}` : undefined)
      toast("success", "SMS sent", detail || "The voucher code was sent by SMS")
      setSmsTarget(null)
      setSmsPhone("")
    },
    onError: (error: unknown) => {
      const detail = (error as { response?: { data?: { detail?: string } } }).response?.data?.detail
      toast("error", "Failed to send SMS", detail)
    },
  })

  const applyPreset = (preset: (typeof PRESETS)[number]) => {
    setForm((prev) => ({
      ...prev,
      price: preset.price,
      time_limit_minutes: String(preset.minutes),
      plan_name: preset.planName,
      data_limit_mb: "",
    }))
  }

  const isPresetActive = (preset: (typeof PRESETS)[number]) =>
    form.price === preset.price && form.time_limit_minutes === String(preset.minutes)

  const openSmsDialog = (voucher: HotspotVoucher) => {
    setSmsTarget(voucher)
    setSmsPhone(voucher.phone ?? "")
  }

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

  const printVouchers = (list: HotspotVoucher[], title = "Hotspot Vouchers") => {
    if (!list.length) return
    const win = window.open("", "_blank")
    if (!win) {
      toast("error", "Allow pop-ups to print voucher codes")
      return
    }
    const cards = list
      .map((v) => {
        const qr = renderToStaticMarkup(
          <QRCodeSVG
            value={hotspotRedeemUrl(v.code)}
            size={120}
            level="M"
            marginSize={2}
            bgColor="#ffffff"
            fgColor="#000000"
          />,
        )
        const validity = v.time_limit_minutes
          ? `${v.time_limit_minutes} min`
          : "No time limit"
        const data = v.data_limit_mb ? `${v.data_limit_mb} MB` : "No data cap"
        return `<div class="voucher">
          <div class="info">
            <div class="brand">BillMax WiFi</div>
            <div class="code">${escapeHtml(v.code)}</div>
            <div class="meta">${escapeHtml(v.plan_name)} · KSh ${v.price.toLocaleString()}</div>
            <div class="meta">Validity: ${validity} · ${data}</div>
            <div class="steps">Scan the QR code, or connect to BillMax WiFi, open any browser and enter this code.</div>
          </div>
          <div class="qr">${qr}</div>
        </div>`
      })
      .join("")
    win.document.write(
      `<html><head><title>${escapeHtml(title)}</title><style>
        @page{margin:12mm}
        body{font-family:system-ui,-apple-system,sans-serif;padding:16px;color:#000;background:#fff}
        h1{font-size:18px;margin:0 0 4px}
        .sub{font-size:12px;color:#333;margin:0 0 16px}
        .grid{display:grid;grid-template-columns:repeat(2,1fr);gap:10px}
        .voucher{display:flex;align-items:center;justify-content:space-between;gap:10px;border:1px dashed #000;border-radius:10px;padding:12px;break-inside:avoid;background:#fff;color:#000}
        .info{min-width:0;flex:1}
        .brand{font-size:10px;font-weight:700;text-transform:uppercase;letter-spacing:.06em}
        .code{font-family:ui-monospace,SFMono-Regular,monospace;font-size:18px;font-weight:800;letter-spacing:.1em;margin:6px 0}
        .meta{font-size:11px;color:#000;line-height:1.5}
        .steps{font-size:9px;color:#333;margin-top:6px}
        .qr{flex:0 0 auto;background:#fff;padding:4px;border-radius:6px}
        .qr svg{display:block;width:96px;height:96px;shape-rendering:crispEdges}
        @media print{body{padding:0}}
      </style></head><body>
        <h1>${escapeHtml(title)}</h1>
        <p class="sub">${list.length} code${list.length === 1 ? "" : "s"}</p>
        <div class="grid">${cards}</div>
      </body></html>`,
    )
    win.document.close()
    win.focus()
    win.print()
  }

  const printCodes = () => printVouchers(vouchers)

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
        <div className="flex justify-end gap-1">
          <Button
            variant="ghost"
            size="icon"
            title="Show QR"
            onClick={() => setQrTarget(v)}
          >
            <QrCode className="h-4 w-4" />
          </Button>
          {(v.status === "unused" || v.status === "active") && (
            <>
              <Button
                variant="ghost"
                size="icon"
                title="Send SMS"
                onClick={() => openSmsDialog(v)}
              >
                <MessageSquare className="h-4 w-4 text-primary" />
              </Button>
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
            </>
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
                    <div className="space-y-1.5">
                      <p className="text-xs font-medium text-muted-foreground">Quick KES packages</p>
                      <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
                        {PRESETS.map((preset) => (
                          <Button
                            key={preset.price}
                            type="button"
                            size="sm"
                            variant={isPresetActive(preset) ? "default" : "outline"}
                            className="h-auto flex-col items-start gap-0.5 py-2"
                            onClick={() => applyPreset(preset)}
                          >
                            <span className="text-sm font-semibold">{preset.priceLabel}</span>
                            <span className="text-2xs font-normal opacity-80">{preset.validityLabel}</span>
                          </Button>
                        ))}
                      </div>
                    </div>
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
              <Button
                variant="outline"
                size="sm"
                onClick={() => printVouchers(lastBatch.vouchers, "Hotspot Voucher Batch")}
              >
                <Printer className="h-4 w-4 mr-1" /> Print batch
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

        <Dialog
          open={!!smsTarget}
          onOpenChange={(open) => {
            if (!open) {
              setSmsTarget(null)
              setSmsPhone("")
            }
          }}
        >
          <DialogContent className="sm:max-w-md">
            <DialogHeader>
              <DialogTitle>Send voucher by SMS</DialogTitle>
            </DialogHeader>
            <form
              onSubmit={(e) => {
                e.preventDefault()
                if (smsTarget) {
                  smsMut.mutate({ id: smsTarget.id, phone: smsPhone.trim() || undefined })
                }
              }}
              className="space-y-4"
            >
              <div className="rounded-lg bg-muted/50 p-3 text-sm">
                <span className="text-muted-foreground">Code</span>{" "}
                <span className="font-mono font-semibold">{smsTarget?.code ?? "—"}</span>
                {smsTarget?.plan_name && (
                  <span className="text-muted-foreground"> · {smsTarget.plan_name}</span>
                )}
              </div>
              <FormField label="Phone number">
                <Input
                  type="tel"
                  inputMode="tel"
                  value={smsPhone}
                  onChange={(e) => setSmsPhone(e.target.value)}
                  placeholder="e.g. 0712 345 678"
                />
              </FormField>
              <p className="text-xs text-muted-foreground">
                {smsTarget?.phone
                  ? `Leave blank to send to ${smsTarget.phone}.`
                  : "Enter the recipient's phone number."}
              </p>
              <div className="flex flex-col-reverse sm:flex-row sm:justify-end gap-2 pt-2">
                <Button type="button" variant="outline" onClick={() => setSmsTarget(null)}>
                  Cancel
                </Button>
                <Button
                  type="submit"
                  disabled={smsMut.isPending || (!smsPhone.trim() && !smsTarget?.phone)}
                >
                  {smsMut.isPending ? "Sending..." : "Send SMS"}
                </Button>
              </div>
            </form>
          </DialogContent>
        </Dialog>

        <Dialog
          open={!!qrTarget}
          onOpenChange={(open) => {
            if (!open) setQrTarget(null)
          }}
        >
          <DialogContent className="sm:max-w-sm">
            <DialogHeader>
              <DialogTitle>Voucher QR</DialogTitle>
            </DialogHeader>
            {qrTarget && (
              <div className="space-y-4">
                <div className="mx-auto w-fit rounded-xl border bg-white p-4">
                  <QRCodeSVG
                    value={hotspotRedeemUrl(qrTarget.code)}
                    size={220}
                    level="M"
                    marginSize={2}
                    bgColor="#ffffff"
                    fgColor="#000000"
                  />
                </div>
                <div className="text-center">
                  <p className="font-mono text-lg font-bold tracking-wide">{qrTarget.code}</p>
                  <p className="text-sm text-muted-foreground">
                    {qrTarget.plan_name} · KSh {qrTarget.price.toLocaleString()}
                  </p>
                  <p className="mt-1 text-xs text-muted-foreground">
                    Scan with a phone camera to open the redeem page with this code prefilled.
                  </p>
                </div>
                <Button
                  variant="outline"
                  className="w-full"
                  onClick={() =>
                    void copyText(hotspotRedeemUrl(qrTarget.code), "Redeem link copied")
                  }
                >
                  <Copy className="mr-2 h-4 w-4" /> Copy redeem link
                </Button>
              </div>
            )}
          </DialogContent>
        </Dialog>
      </div>
    </PageTransition>
  )
}

import { useState } from "react"
import { useParams, useNavigate } from "react-router-dom"
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query"
import { getSubscription } from "@/services/subscriptions"
import { getCustomer } from "@/services/customers"
import { getPlan } from "@/services/plans"
import { listInvoices, type Invoice } from "@/services/invoices"
import { getSubscriptionUsage } from "@/services/usage"
import { getSubscriptionDiagnostics } from "@/services/diagnostics"
import { provision, suspend, restore } from "@/services/provisioning"
import { StatusBadge } from "@/components/shared/StatusBadge"
import { DataTable, type Column } from "@/components/shared/DataTable"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import { Button } from "@/components/ui/button"
import { Tabs, TabPanel, type TabItem } from "@/components/ui/Tabs"
import { ArrowLeft, Wifi, User, Radio, Receipt, LayoutDashboard, Activity, FileText, Loader2, Play, Pause, RotateCcw } from "lucide-react"
import { PageTransition } from "@/components/shared/PageTransition"
import { CardSkeleton } from "@/components/ui/Skeleton"
import { EmptyState } from "@/components/ui/EmptyState"
import { useToast } from "@/components/ui/Toaster"
import { CpeDiagnosticsPanel } from "@/components/diagnostics/CpeDiagnosticsPanel"
import api from "@/services/api"

const invoiceCols: Column<Invoice>[] = [
  { key: "invoice_number", header: "#" },
  { key: "total", header: "Total", cell: (i) => `KES ${i.total.toLocaleString()}` },
  { key: "balance_due", header: "Balance", cell: (i) => `KES ${i.balance_due.toLocaleString()}` },
  { key: "due_date", header: "Due" },
  { key: "status", header: "Status", cell: (i) => <StatusBadge status={i.status} /> },
]

function UsageStat({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-lg border bg-muted/30 px-3 py-2">
      <p className="text-xs text-muted-foreground">{label}</p>
      <p className="text-sm font-medium truncate">{value}</p>
    </div>
  )
}

export function SubscriptionDetailPage() {
  const { id } = useParams()
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const { toast } = useToast()

  const [tab, setTab] = useState("overview")

  const { data: sub, isLoading } = useQuery({
    queryKey: ["subscription", id],
    queryFn: () => getSubscription(id!),
    enabled: !!id,
  })

  const { data: customer } = useQuery({
    queryKey: ["customer", sub?.customer_id],
    queryFn: () => getCustomer(sub!.customer_id),
    enabled: !!sub?.customer_id,
  })

  const { data: plan } = useQuery({
    queryKey: ["plan", sub?.plan_id],
    queryFn: () => getPlan(sub!.plan_id),
    enabled: !!sub?.plan_id,
  })

  const { data: invoices } = useQuery({
    queryKey: ["invoices", "sub", id],
    queryFn: () => listInvoices({ customer_id: sub!.customer_id }),
    enabled: !!sub?.customer_id,
  })

  const { data: provLogs } = useQuery({
    queryKey: ["provisioning-logs", id],
    queryFn: () => api.get("/provisioning/logs", { params: { subscription_id: id } }).then((r) => r.data),
    enabled: !!id,
  })

  const { data: diagnostics } = useQuery({
    queryKey: ["cpe-diagnostics", id],
    queryFn: () => getSubscriptionDiagnostics(id!),
    enabled: !!id,
  })

  const { data: usage, isLoading: usageLoading } = useQuery({
    queryKey: ["subscription-usage", id],
    queryFn: () => getSubscriptionUsage(id!, 30),
    enabled: !!id,
  })

  const invalidateProvisioning = () => {
    queryClient.invalidateQueries({ queryKey: ["subscription", id] })
    queryClient.invalidateQueries({ queryKey: ["provisioning-logs", id] })
    queryClient.invalidateQueries({ queryKey: ["subscriptions"] })
  }

  const provisionMut = useMutation({
    mutationFn: () => provision(id!),
    onSuccess: () => {
      invalidateProvisioning()
      toast("success", "Subscription provisioned", "The subscription has been provisioned on the network.")
    },
    onError: (err: any) => toast("error", err?.response?.data?.detail || "Failed to provision subscription"),
  })

  const suspendMut = useMutation({
    mutationFn: () => suspend(id!),
    onSuccess: () => {
      invalidateProvisioning()
      toast("success", "Subscription suspended", "The subscription has been suspended.")
    },
    onError: (err: any) => toast("error", err?.response?.data?.detail || "Failed to suspend subscription"),
  })

  const restoreMut = useMutation({
    mutationFn: () => restore(id!),
    onSuccess: () => {
      invalidateProvisioning()
      toast("success", "Subscription restored", "The subscription has been restored.")
    },
    onError: (err: any) => toast("error", err?.response?.data?.detail || "Failed to restore subscription"),
  })

  if (isLoading) return (
    <PageTransition>
      <CardSkeleton count={4} />
    </PageTransition>
  )
  if (!sub) return (
    <PageTransition>
      <EmptyState
        title="Subscription not found"
        description="The subscription you're looking for doesn't exist or has been removed."
      />
    </PageTransition>
  )

  const subInvoices = (invoices ?? []).filter((inv) => inv.subscription_id === id)
  const provisioningPending = provisionMut.isPending || suspendMut.isPending || restoreMut.isPending
  const customerName = customer ? `${customer.first_name} ${customer.last_name}` : "—"
  const provisioningLogs: any[] = Array.isArray(provLogs) ? provLogs : []
  const latestProvisioningLog = provisioningLogs
    .slice()
    .sort((a, b) => new Date(b.created_at).getTime() - new Date(a.created_at).getTime())[0]

  const tabs: TabItem[] = [
    { key: "overview", label: "Overview", icon: <LayoutDashboard className="h-4 w-4" /> },
    { key: "usage", label: "Usage", icon: <Activity className="h-4 w-4" /> },
    {
      key: "invoices",
      label: "Invoices",
      icon: <FileText className="h-4 w-4" />,
      count: subInvoices.length,
    },
    {
      key: "provisioning",
      label: "Provisioning / Diagnostics",
      icon: <Wifi className="h-4 w-4" />,
      count: provLogs?.length ?? 0,
    },
  ]

  return (
    <PageTransition>
      <Card className="mb-4 md:mb-6">
        <CardContent className="p-4 md:p-5">
          <div className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
            <div className="min-w-0 space-y-2">
              <div className="flex flex-wrap items-center gap-2">
                <h1 className="text-xl md:text-2xl font-bold tracking-tight">
                  {plan?.name ?? "Subscription"}
                </h1>
                <StatusBadge status={sub.status} />
              </div>
              <div className="flex flex-wrap gap-x-4 gap-y-1.5 text-sm text-muted-foreground">
                <span className="inline-flex min-w-0 items-center gap-1.5">
                  <User className="h-4 w-4 shrink-0 text-primary" />
                  <span className="truncate">{customerName}</span>
                  {customer?.phone && <span className="truncate">· {customer.phone}</span>}
                </span>
                <span className="inline-flex min-w-0 items-center gap-1.5">
                  <Radio className="h-4 w-4 shrink-0 text-primary" />
                  <span className="truncate">
                    {plan ? `${plan.download_speed_mbps}/${plan.upload_speed_mbps} Mbps` : "—"}
                  </span>
                </span>
                <span className="inline-flex min-w-0 items-center gap-1.5">
                  <Receipt className="h-4 w-4 shrink-0 text-primary" />
                  <span className="truncate">
                    {plan ? `KES ${plan.price.toLocaleString()}` : "—"}
                  </span>
                </span>
                <span className="inline-flex min-w-0 items-center gap-1.5">
                  <Wifi className="h-4 w-4 shrink-0 text-primary" />
                  <span className="truncate">Router {diagnostics?.router_name ?? "—"}</span>
                </span>
                <span className="inline-flex min-w-0 items-center gap-1.5">
                  <Receipt className="h-4 w-4 shrink-0 text-primary" />
                  <span className="truncate">Next billing {sub.next_billing_date}</span>
                </span>
              </div>
            </div>
            <div className="flex flex-wrap gap-2 sm:justify-end">
              <Button variant="outline" onClick={() => navigate("/subscriptions")}>
                <ArrowLeft className="h-4 w-4 mr-2" />Back
              </Button>
            </div>
          </div>
        </CardContent>
      </Card>

      <Tabs tabs={tabs} value={tab} onChange={setTab} label="Subscription detail sections" />

      <TabPanel value="overview" active={tab}>
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          <Card>
            <CardHeader className="pb-3">
              <CardTitle>Details</CardTitle>
            </CardHeader>
            <CardContent className="text-sm divide-y divide-border/60">
              <div className="flex justify-between py-2.5 first:pt-0">
                <span className="text-muted-foreground">Auto Renew</span>
                <span className="font-medium">{sub.auto_renew ? "Yes" : "No"}</span>
              </div>
              <div className="flex justify-between py-2.5">
                <span className="text-muted-foreground">Start Date</span>
                <span className="font-medium">{new Date(sub.created_at).toLocaleDateString()}</span>
              </div>
            </CardContent>
          </Card>
          <Card>
            <CardHeader className="pb-3">
              <CardTitle className="flex items-center gap-2">
                <Wifi className="h-4 w-4 text-primary" />
                Provisioning status
              </CardTitle>
            </CardHeader>
            <CardContent className="space-y-3 text-sm">
              <div className="flex items-center justify-between gap-2">
                <span className="text-muted-foreground">Status</span>
                <StatusBadge status={sub.provisioned ? "active" : "pending"} />
              </div>
              <div className="flex justify-between gap-2">
                <span className="text-muted-foreground">Network username</span>
                <span className="truncate font-mono text-xs">{sub.provisioned_username || "—"}</span>
              </div>
              {latestProvisioningLog ? (
                <div className="space-y-1 rounded-lg border bg-muted/30 px-3 py-2">
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-xs text-muted-foreground">Latest provisioning log</span>
                    <StatusBadge status={String(latestProvisioningLog.status ?? "pending")} />
                  </div>
                  <p className="text-xs font-medium capitalize">
                    {latestProvisioningLog.action ?? "Provision"}
                    {latestProvisioningLog.backend ? ` · ${latestProvisioningLog.backend}` : ""}
                  </p>
                  {latestProvisioningLog.created_at && (
                    <p className="text-[11px] text-muted-foreground">
                      {new Date(latestProvisioningLog.created_at).toLocaleString()}
                    </p>
                  )}
                  {latestProvisioningLog.error && (
                    <p className="text-[11px] text-destructive">{latestProvisioningLog.error}</p>
                  )}
                </div>
              ) : (
                <p className="text-xs text-muted-foreground">No provisioning log yet.</p>
              )}
              <Button
                variant="outline"
                className="w-full"
                onClick={() => provisionMut.mutate()}
                disabled={provisioningPending || sub.provisioned}
              >
                {provisionMut.isPending ? (
                  <><Loader2 className="mr-2 h-4 w-4 animate-spin" /> Provisioning…</>
                ) : (
                  <><Play className="mr-2 h-4 w-4" /> Provision now</>
                )}
              </Button>
            </CardContent>
          </Card>
          {sub.notes && (
            <Card>
              <CardHeader className="pb-3">
                <CardTitle>Notes</CardTitle>
              </CardHeader>
              <CardContent className="text-sm text-muted-foreground">{sub.notes}</CardContent>
            </Card>
          )}
        </div>
      </TabPanel>

      <TabPanel value="usage" active={tab}>
        <Card>
          <CardHeader className="pb-3">
            <CardTitle className="flex items-center gap-2">
              <Activity className="h-4 w-4 text-primary" />
              Usage — last 30 days
            </CardTitle>
          </CardHeader>
          <CardContent>
            {usageLoading ? (
              <p className="text-sm text-muted-foreground">Loading usage…</p>
            ) : !usage ? (
              <EmptyState title="No usage data" description="No usage has been recorded for this subscription." />
            ) : (
              <div className="space-y-3">
                <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
                  <UsageStat label="Download" value={`${usage.download_gb.toFixed(2)} GB`} />
                  <UsageStat label="Upload" value={`${usage.upload_gb.toFixed(2)} GB`} />
                  <UsageStat label="Total" value={`${usage.total_gb.toFixed(2)} GB`} />
                  <UsageStat
                    label="Data Cap"
                    value={usage.data_cap_gb != null ? `${usage.data_cap_gb} GB` : "Unlimited"}
                  />
                </div>
                {usage.data_cap_gb != null && (
                  <div className="space-y-1">
                    <div className="flex items-center justify-between text-xs text-muted-foreground">
                      <span>Cap usage</span>
                      <span>{usage.usage_percent.toFixed(1)}%</span>
                    </div>
                    <div
                      className="h-2 w-full overflow-hidden rounded-full bg-muted"
                      role="progressbar"
                      aria-valuenow={Math.round(usage.usage_percent)}
                      aria-valuemin={0}
                      aria-valuemax={100}
                      aria-label="Data cap usage"
                    >
                      <div
                        className="h-full rounded-full bg-primary"
                        style={{ width: `${Math.min(100, Math.max(0, usage.usage_percent))}%` }}
                      />
                    </div>
                  </div>
                )}
              </div>
            )}
          </CardContent>
        </Card>
      </TabPanel>

      <TabPanel value="invoices" active={tab}>
        <Card>
          <CardHeader className="pb-3">
            <h3 className="text-sm font-semibold text-muted-foreground uppercase tracking-wider flex items-center gap-2">
              <span>Invoices</span>
              <span className="inline-flex items-center rounded-full bg-muted px-2 py-0.5 text-xs font-medium text-muted-foreground normal-case tracking-normal">{subInvoices.length}</span>
            </h3>
          </CardHeader>
          <CardContent>
            {subInvoices.length === 0 ? (
              <EmptyState title="No invoices" description="This subscription has no invoices yet." />
            ) : (
              <DataTable columns={invoiceCols} data={subInvoices} />
            )}
          </CardContent>
        </Card>
      </TabPanel>

      <TabPanel value="provisioning" active={tab}>
        <div className="space-y-6">
          <Card>
            <CardHeader className="pb-3">
              <CardTitle>Provisioning Actions</CardTitle>
            </CardHeader>
            <CardContent>
              <div className="flex flex-wrap gap-2">
                <Button
                  variant="outline"
                  onClick={() => provisionMut.mutate()}
                  disabled={provisioningPending || sub.provisioned}
                >
                  {provisionMut.isPending ? (
                    <Loader2 className="h-4 w-4 mr-2 animate-spin" />
                  ) : (
                    <Play className="h-4 w-4 mr-2" />
                  )}
                  Provision now
                </Button>
                <Button
                  variant="outline"
                  onClick={() => suspendMut.mutate()}
                  disabled={provisioningPending || !sub.provisioned || sub.status === "suspended"}
                >
                  {suspendMut.isPending ? (
                    <Loader2 className="h-4 w-4 mr-2 animate-spin" />
                  ) : (
                    <Pause className="h-4 w-4 mr-2" />
                  )}
                  Suspend
                </Button>
                <Button
                  variant="outline"
                  onClick={() => restoreMut.mutate()}
                  disabled={provisioningPending || !sub.provisioned || sub.status !== "suspended"}
                >
                  {restoreMut.isPending ? (
                    <Loader2 className="h-4 w-4 mr-2 animate-spin" />
                  ) : (
                    <RotateCcw className="h-4 w-4 mr-2" />
                  )}
                  Restore
                </Button>
              </div>
            </CardContent>
          </Card>

          <CpeDiagnosticsPanel subscriptionId={id} />

          <Card>
            <CardHeader className="pb-3">
              <h3 className="text-sm font-semibold text-muted-foreground uppercase tracking-wider flex items-center gap-2">
                <span>Provisioning History</span>
                <span className="inline-flex items-center rounded-full bg-muted px-2 py-0.5 text-xs font-medium text-muted-foreground normal-case tracking-normal">{provLogs?.length ?? 0}</span>
              </h3>
            </CardHeader>
            <CardContent>
              {!provLogs || provLogs.length === 0 ? (
                <EmptyState title="No provisioning history" description="No provisioning logs found for this subscription." />
              ) : (
                <DataTable
                  columns={[
                    { key: "action", header: "Action" },
                    { key: "backend", header: "Backend" },
                    { key: "status", header: "Status", cell: (l: any) => <StatusBadge status={l.status} /> },
                    { key: "error", header: "Error", cell: (l: any) => l.error || "—" },
                    { key: "created_at", header: "Date", cell: (l: any) => new Date(l.created_at).toLocaleString() },
                  ]}
                  data={provLogs}
                />
              )}
            </CardContent>
          </Card>
        </div>
      </TabPanel>
    </PageTransition>
  )
}

import { useEffect, useState } from "react"
import { useNavigate } from "react-router-dom"
import { useQuery } from "@tanstack/react-query"
import { portalMe, portalInvoices, portalSubscription, portalTickets, portalChangePassword, type PortalCustomer } from "@/services/portal"
import { portalUsage, type PortalUsageBucket } from "@/services/usage"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import { StatusBadge } from "@/components/shared/StatusBadge"
import { LogOut, Wifi, Receipt, Ticket, Key, ArrowRight, Activity, ChevronDown, ChevronUp } from "lucide-react"
import { Area, AreaChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts"

function toGb(bytes: number) {
  return Math.round((bytes / 1024 ** 3) * 100) / 100
}

function UsageTooltip({ active, payload, label }: any) {
  if (!active || !payload?.length) return null
  return (
    <div className="rounded-lg border border-border/50 bg-card/95 backdrop-blur-md px-3 py-2 shadow-lg text-sm">
      <p className="text-xs text-muted-foreground mb-1">{label}</p>
      {payload.map((entry: any) => (
        <p key={entry.dataKey} className="tabular-nums" style={{ color: entry.color }}>
          {entry.name}: {Number(entry.value).toFixed(2)} GB
        </p>
      ))}
    </div>
  )
}

export function PortalDashboardPage() {
  const navigate = useNavigate()
  const [customer, setCustomer] = useState<PortalCustomer | null>(null)
  const [pwCurrent, setPwCurrent] = useState("")
  const [pwNew, setPwNew] = useState("")
  const [pwMsg, setPwMsg] = useState("")
  const [pwOpen, setPwOpen] = useState(false)

  useEffect(() => {
    const token = localStorage.getItem("portal_token")
    if (!token) { navigate("/portal/login"); return }
    portalMe().then(setCustomer).catch(() => { localStorage.removeItem("portal_token"); navigate("/portal/login") })
  }, [])

  const { data: invoices } = useQuery({
    queryKey: ["portal-invoices"],
    queryFn: () => portalInvoices(),
    enabled: !!customer,
  })

  const { data: subData } = useQuery({
    queryKey: ["portal-subscription"],
    queryFn: () => portalSubscription(),
    enabled: !!customer,
  })

  const { data: usageData, isLoading: usageLoading } = useQuery({
    queryKey: ["portal-usage"],
    queryFn: () => portalUsage(),
    enabled: !!customer,
  })

  const { data: tickets } = useQuery({
    queryKey: ["portal-tickets"],
    queryFn: () => portalTickets(),
    enabled: !!customer,
  })

  const handleLogout = () => {
    localStorage.removeItem("portal_token")
    navigate("/portal/login")
  }

  const handleChangePassword = async () => {
    setPwMsg("")
    try {
      await portalChangePassword(pwCurrent, pwNew)
      setPwMsg("Password changed successfully")
      setPwCurrent("")
      setPwNew("")
    } catch {
      setPwMsg("Current password is incorrect")
    }
  }

  if (!customer) return <div className="text-center py-12 text-muted-foreground">Loading...</div>

  const subscription = subData?.subscription
  const unpaid = invoices?.filter((i) => i.status !== "paid") ?? []
  const openTickets = tickets?.filter((t) => t.status !== "closed" && t.status !== "resolved") ?? []

  const hasUsage = !!usageData?.usage
  const totals = usageData?.totals
  const cap = usageData?.cap
  const usagePercent = cap?.percent_used ?? usageData?.usage?.usage_percent ?? 0
  const capGb = cap?.data_cap_gb ?? usageData?.usage?.data_cap_gb ?? null
  const usedGb = cap?.used_gb ?? usageData?.usage?.total_gb ?? 0
  const progressColor =
    usagePercent >= 100 ? "from-red-500 to-red-600" :
    usagePercent >= 80 ? "from-amber-500 to-amber-600" :
    "from-emerald-500 to-emerald-600"

  const dailyData = (usageData?.timeseries ?? []).map((bucket: PortalUsageBucket) => ({
    label: (bucket.date ?? "").slice(5),
    download: toGb(bucket.download_bytes),
    upload: toGb(bucket.upload_bytes),
    total: toGb(bucket.total_bytes),
  }))
  const hourlyData = (usageData?.hourly ?? []).map((bucket: PortalUsageBucket) => {
    const hour = bucket.timestamp ? new Date(bucket.timestamp) : null
    return {
      label: hour ? hour.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }) : "",
      download: toGb(bucket.download_bytes),
      upload: toGb(bucket.upload_bytes),
      total: toGb(bucket.total_bytes),
    }
  })
  const hasDailyUsage = dailyData.some((d) => d.total > 0)
  const hasHourlyUsage = hourlyData.some((d) => d.total > 0)

  return (
    <div className="min-h-screen bg-gray-50 dark:bg-gray-950">
      <header className="sticky top-0 z-10 backdrop-blur-md bg-white/80 dark:bg-gray-900/80 border-b">
        <div className="max-w-4xl mx-auto px-4 h-14 flex items-center justify-between">
          <div className="flex items-center gap-2.5">
            <div className="h-8 w-8 rounded-lg bg-emerald-600 flex items-center justify-center">
              <Wifi className="h-4 w-4 text-white" />
            </div>
            <span className="font-semibold text-sm">My ISP Portal</span>
          </div>
          <div className="flex items-center gap-3">
            <span className="text-sm text-muted-foreground">{customer.first_name} {customer.last_name}</span>
            <Button variant="ghost" size="sm" onClick={handleLogout}><LogOut className="h-4 w-4" /></Button>
          </div>
        </div>
      </header>

      <main className="max-w-4xl mx-auto px-4 py-6 space-y-6">
        <div className="grid grid-cols-1 md:grid-cols-4 gap-4">
          <Card
            className="cursor-pointer hover:shadow-lg hover:-translate-y-0.5 transition-all duration-200"
            onClick={() => navigate("/portal/invoices")}
          >
            <CardHeader className="flex flex-row items-center justify-between pb-2">
              <CardTitle className="text-sm font-medium">Invoices</CardTitle>
              <div className="rounded-lg bg-blue-100 dark:bg-blue-900/30 p-1.5">
                <Receipt className="h-4 w-4 text-blue-600 dark:text-blue-400" />
              </div>
            </CardHeader>
            <CardContent>
              <div className="text-2xl font-bold">{invoices?.length ?? 0}</div>
              <p className="text-xs text-muted-foreground">{unpaid.length} unpaid</p>
            </CardContent>
          </Card>

          <Card className="hover:shadow-lg hover:-translate-y-0.5 transition-all duration-200">
            <CardHeader className="flex flex-row items-center justify-between pb-2">
              <CardTitle className="text-sm font-medium">Subscription</CardTitle>
              <div className="rounded-lg bg-emerald-100 dark:bg-emerald-900/30 p-1.5">
                <Wifi className="h-4 w-4 text-emerald-600 dark:text-emerald-400" />
              </div>
            </CardHeader>
            <CardContent>
              {subscription ? (
                <>
                  <div className="text-sm font-medium truncate">{subscription.plan?.name}</div>
                  <div className="mt-1"><StatusBadge status={subscription.status} /></div>
                  <div className="mt-2 text-xs text-muted-foreground">
                    {subscription.plan?.download_speed_mbps}/{subscription.plan?.upload_speed_mbps} Mbps
                  </div>
                </>
              ) : (
                <p className="text-sm text-muted-foreground">No active subscription</p>
              )}
            </CardContent>
          </Card>

          <Card
            className="cursor-pointer hover:shadow-lg hover:-translate-y-0.5 transition-all duration-200"
            onClick={() => navigate("/portal/tickets")}
          >
            <CardHeader className="flex flex-row items-center justify-between pb-2">
              <CardTitle className="text-sm font-medium">Tickets</CardTitle>
              <div className="rounded-lg bg-orange-100 dark:bg-orange-900/30 p-1.5">
                <Ticket className="h-4 w-4 text-orange-600 dark:text-orange-400" />
              </div>
            </CardHeader>
            <CardContent>
              <div className="text-2xl font-bold">{openTickets.length}</div>
              <p className="text-xs text-muted-foreground">open tickets</p>
            </CardContent>
          </Card>

          <Card className="hover:shadow-lg hover:-translate-y-0.5 transition-all duration-200">
            <CardHeader className="flex flex-row items-center justify-between pb-2">
              <CardTitle className="text-sm font-medium">Data Usage</CardTitle>
              <div className="rounded-lg bg-purple-100 dark:bg-purple-900/30 p-1.5">
                <Activity className="h-4 w-4 text-purple-600 dark:text-purple-400" />
              </div>
            </CardHeader>
            <CardContent>
              {usageLoading ? (
                <div className="space-y-2">
                  <div className="h-7 w-20 rounded bg-gray-200 dark:bg-gray-700 animate-pulse" />
                  <div className="h-2 w-full rounded bg-gray-200 dark:bg-gray-700 animate-pulse" />
                </div>
              ) : hasUsage ? (
                <>
                  <div className="text-2xl font-bold">{usedGb.toFixed(1)} GB</div>
                  {capGb ? (
                    <div className="mt-1">
                      <div className="w-full bg-gray-200 dark:bg-gray-700 rounded-full h-2 overflow-hidden">
                        <div
                          className={`h-full rounded-full bg-gradient-to-r ${progressColor}`}
                          style={{ width: `${Math.min(usagePercent, 100)}%` }}
                        />
                      </div>
                      <p className="text-xs text-muted-foreground mt-1">
                        {usagePercent.toFixed(0)}% used · {usedGb.toFixed(2)} / {capGb} GB
                      </p>
                    </div>
                  ) : (
                    <p className="text-xs text-muted-foreground">
                      {usedGb.toFixed(2)} GB · Unlimited plan
                    </p>
                  )}
                </>
              ) : (
                <p className="text-sm text-muted-foreground">No data</p>
              )}
            </CardContent>
          </Card>
        </div>

        <Card>
          <CardHeader className="flex flex-row items-center justify-between">
            <CardTitle className="text-sm font-medium">Daily Usage</CardTitle>
            {totals && (
              <div className="text-xs text-muted-foreground tabular-nums">
                <span className="text-emerald-600 dark:text-emerald-400 font-medium">{totals.download_gb.toFixed(2)} GB down</span>
                {" · "}
                <span className="text-indigo-600 dark:text-indigo-400 font-medium">{totals.upload_gb.toFixed(2)} GB up</span>
              </div>
            )}
          </CardHeader>
          <CardContent>
            {usageLoading ? (
              <div className="h-56 flex items-end gap-1.5">
                {Array.from({ length: 16 }).map((_, i) => (
                  <div
                    key={i}
                    className="flex-1 rounded-t bg-gray-200 dark:bg-gray-700 animate-pulse"
                    style={{ height: `${30 + ((i * 37) % 60)}%` }}
                  />
                ))}
              </div>
            ) : hasDailyUsage ? (
              <div className="h-56">
                <ResponsiveContainer width="100%" height="100%">
                  <AreaChart data={dailyData} margin={{ top: 4, right: 4, left: -12, bottom: 0 }}>
                    <defs>
                      <linearGradient id="portalDownload" x1="0" y1="0" x2="0" y2="1">
                        <stop offset="5%" stopColor="#10b981" stopOpacity={0.5} />
                        <stop offset="95%" stopColor="#10b981" stopOpacity={0.05} />
                      </linearGradient>
                      <linearGradient id="portalUpload" x1="0" y1="0" x2="0" y2="1">
                        <stop offset="5%" stopColor="#6366f1" stopOpacity={0.5} />
                        <stop offset="95%" stopColor="#6366f1" stopOpacity={0.05} />
                      </linearGradient>
                    </defs>
                    <CartesianGrid strokeDasharray="3 3" stroke="hsl(var(--border))" vertical={false} />
                    <XAxis dataKey="label" fontSize={11} tickLine={false} axisLine={false} interval="preserveStartEnd" />
                    <YAxis fontSize={11} tickLine={false} axisLine={false} unit=" GB" width={48} />
                    <Tooltip content={<UsageTooltip />} />
                    <Area type="monotone" dataKey="download" name="Download" stackId="1" stroke="#10b981" fill="url(#portalDownload)" strokeWidth={2} />
                    <Area type="monotone" dataKey="upload" name="Upload" stackId="1" stroke="#6366f1" fill="url(#portalUpload)" strokeWidth={2} />
                  </AreaChart>
                </ResponsiveContainer>
              </div>
            ) : (
              <p className="text-sm text-muted-foreground text-center py-12">
                No usage recorded in the current billing period yet.
              </p>
            )}
          </CardContent>
        </Card>

        {hasHourlyUsage && (
          <Card>
            <CardHeader className="flex flex-row items-center justify-between">
              <CardTitle className="text-sm font-medium">Last 24 Hours</CardTitle>
              <span className="text-xs text-muted-foreground">Hourly usage</span>
            </CardHeader>
            <CardContent>
              <div className="h-48">
                <ResponsiveContainer width="100%" height="100%">
                  <AreaChart data={hourlyData} margin={{ top: 4, right: 4, left: -12, bottom: 0 }}>
                    <defs>
                      <linearGradient id="portalHourly" x1="0" y1="0" x2="0" y2="1">
                        <stop offset="5%" stopColor="#10b981" stopOpacity={0.5} />
                        <stop offset="95%" stopColor="#10b981" stopOpacity={0.05} />
                      </linearGradient>
                    </defs>
                    <CartesianGrid strokeDasharray="3 3" stroke="hsl(var(--border))" vertical={false} />
                    <XAxis dataKey="label" fontSize={11} tickLine={false} axisLine={false} interval="preserveStartEnd" />
                    <YAxis fontSize={11} tickLine={false} axisLine={false} unit=" GB" width={48} />
                    <Tooltip content={<UsageTooltip />} />
                    <Area type="monotone" dataKey="total" name="Total" stroke="#10b981" fill="url(#portalHourly)" strokeWidth={2} />
                  </AreaChart>
                </ResponsiveContainer>
              </div>
            </CardContent>
          </Card>
        )}

        <Card>
          <CardHeader className="flex flex-row items-center justify-between">
            <CardTitle className="text-sm font-medium">Unpaid Invoices</CardTitle>
            <Button variant="link" size="sm" onClick={() => navigate("/portal/invoices")}>View all <ArrowRight className="h-3 w-3 ml-1" /></Button>
          </CardHeader>
          <CardContent>
            {unpaid.length === 0 ? (
              <p className="text-sm text-muted-foreground text-center py-4">All invoices paid ✅</p>
            ) : (
              <div className="space-y-2">
                {unpaid.slice(0, 5).map((inv) => (
                  <div key={inv.id} className="flex items-center justify-between py-2 border-b border-border/50 last:border-0">
                    <div>
                      <span className="text-sm font-medium">{inv.invoice_number}</span>
                      <p className="text-xs text-muted-foreground">Due: {inv.due_date}</p>
                    </div>
                    <div className="text-right">
                      <div className="text-sm font-medium">KES {inv.balance_due.toLocaleString()}</div>
                      <Button size="sm" variant="link" className="h-auto p-0 text-xs" onClick={() => navigate(`/portal/invoices`)}>Pay now</Button>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader
            className="flex flex-row items-center gap-2 cursor-pointer select-none"
            onClick={() => setPwOpen(!pwOpen)}
          >
            <Key className="h-4 w-4 text-muted-foreground" />
            <CardTitle className="text-sm font-medium flex-1">Change Portal PIN</CardTitle>
            {pwOpen ? <ChevronUp className="h-4 w-4 text-muted-foreground" /> : <ChevronDown className="h-4 w-4 text-muted-foreground" />}
          </CardHeader>
          {pwOpen && (
            <CardContent className="space-y-3">
              <Input type="password" value={pwCurrent} onChange={(e) => setPwCurrent(e.target.value)} placeholder="Current PIN" />
              <Input type="password" value={pwNew} onChange={(e) => setPwNew(e.target.value)} placeholder="New PIN" />
              <Button size="sm" onClick={handleChangePassword} disabled={!pwCurrent || !pwNew}>Change PIN</Button>
              {pwMsg && <p className="text-xs text-muted-foreground">{pwMsg}</p>}
            </CardContent>
          )}
        </Card>
      </main>
    </div>
  )
}

import { useQuery, useMutation } from "@tanstack/react-query"
import {
  getCpeDiagnostics,
  getSubscriptionDiagnostics,
  pingCpe,
  type CpeDiagnostics,
} from "@/services/diagnostics"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import { Button } from "@/components/ui/button"
import { Badge } from "@/components/ui/badge"
import { Skeleton } from "@/components/ui/Skeleton"
import { useToast } from "@/components/ui/Toaster"
import { Activity, RefreshCw, Zap, AlertTriangle } from "lucide-react"

interface CpeDiagnosticsPanelProps {
  deviceId?: string
  subscriptionId?: string
}

function statusBadge(status: string) {
  if (status === "online") return <Badge variant="success">Online</Badge>
  if (status === "offline") return <Badge variant="destructive">Offline</Badge>
  return <Badge variant="secondary">Unavailable</Badge>
}

function Stat({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-lg border bg-muted/30 px-3 py-2">
      <p className="text-xs text-muted-foreground">{label}</p>
      <p className="text-sm font-medium truncate">{value}</p>
    </div>
  )
}

function formatDate(value: string | null) {
  if (!value) return "—"
  const parsed = new Date(value)
  return isNaN(parsed.getTime()) ? "—" : parsed.toLocaleString()
}

export function CpeDiagnosticsPanel({
  deviceId,
  subscriptionId,
}: CpeDiagnosticsPanelProps) {
  const { toast } = useToast()
  const enabled = !!(deviceId || subscriptionId)

  const query = useQuery({
    queryKey: ["cpe-diagnostics", deviceId ?? subscriptionId],
    queryFn: () =>
      deviceId
        ? getCpeDiagnostics(deviceId)
        : getSubscriptionDiagnostics(subscriptionId!),
    enabled,
  })

  const pingMut = useMutation({
    mutationFn: () => pingCpe(deviceId!),
    onSuccess: (result) => {
      if (result.success) {
        const loss = result.packet_loss_pct ?? 0
        toast(
          "success",
          result.latency_ms != null
            ? `Ping ${result.latency_ms} ms, ${loss}% loss`
            : `Ping completed, ${loss}% loss`,
        )
      } else {
        toast("error", result.error || "Ping failed")
      }
    },
    onError: () => toast("error", "Ping failed"),
  })

  const data: CpeDiagnostics | undefined = query.data
  const status = data?.status ?? "unavailable"

  return (
    <Card>
      <CardHeader className="pb-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <CardTitle className="flex items-center gap-2">
            <Activity className="h-4 w-4 text-primary" />
            Live Diagnostics
            {data ? statusBadge(status) : null}
          </CardTitle>
          <div className="flex gap-2">
            {deviceId ? (
              <Button
                size="sm"
                variant="outline"
                onClick={() => pingMut.mutate()}
                disabled={pingMut.isPending || !data?.assigned_ip}
              >
                <Zap className="h-3.5 w-3.5 mr-1.5" />
                Ping
              </Button>
            ) : null}
            <Button
              size="sm"
              variant="outline"
              onClick={() => query.refetch()}
              disabled={query.isFetching}
            >
              <RefreshCw
                className={`h-3.5 w-3.5 mr-1.5 ${
                  query.isFetching ? "animate-spin" : ""
                }`}
              />
              Refresh
            </Button>
          </div>
        </div>
      </CardHeader>
      <CardContent>
        {query.isLoading ? (
          <div className="grid grid-cols-2 md:grid-cols-3 gap-3">
            {Array.from({ length: 6 }).map((_, i) => (
              <Skeleton key={i} className="h-14" />
            ))}
          </div>
        ) : query.isError ? (
          <div className="flex items-start gap-2 rounded-lg border border-destructive/30 bg-destructive/5 p-3 text-sm text-destructive">
            <AlertTriangle className="h-4 w-4 mt-0.5 shrink-0" />
            <span>Unable to load diagnostics. Please try again.</span>
          </div>
        ) : !data ? (
          <p className="text-sm text-muted-foreground">
            No diagnostics available for this device.
          </p>
        ) : (
          <div className="space-y-3">
            {!data.available && (
              <div className="flex items-start gap-2 rounded-lg border border-warning/30 bg-warning/5 p-3 text-sm text-warning">
                <AlertTriangle className="h-4 w-4 mt-0.5 shrink-0" />
                <span>
                  {data.error || "Diagnostics are currently unavailable."}
                </span>
              </div>
            )}
            <div className="grid grid-cols-2 md:grid-cols-3 gap-3">
              <Stat
                label="Status"
                value={
                  data.status === "online"
                    ? "Online"
                    : data.status === "offline"
                      ? "Offline"
                      : "Unavailable"
                }
              />
              <Stat
                label="Latency"
                value={
                  data.latency_ms != null ? `${data.latency_ms} ms` : "—"
                }
              />
              <Stat
                label="Packet Loss"
                value={
                  data.packet_loss_pct != null
                    ? `${data.packet_loss_pct}%`
                    : "—"
                }
              />
              <Stat label="Uptime" value={data.uptime ?? "—"} />
              <Stat label="Last Seen" value={formatDate(data.last_seen)} />
              <Stat
                label="Connection"
                value={data.connection_type?.toUpperCase() ?? "—"}
              />
              <Stat label="Assigned IP" value={data.assigned_ip ?? "—"} />
              <Stat label="MAC Address" value={data.mac_address ?? "—"} />
              <Stat label="Router" value={data.router_name ?? "—"} />
            </div>
            {data.error && data.available && (
              <p className="text-xs text-muted-foreground">
                Ping note: {data.error}
              </p>
            )}
          </div>
        )}
      </CardContent>
    </Card>
  )
}

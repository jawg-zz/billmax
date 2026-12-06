import { useState } from "react"
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query"
import {
  listRouters, createRouter, updateRouter, deleteRouter, testRouterConnection, probeRouter,
  previewRouterBootstrap, applyRouterBootstrap, rollbackRouterBootstrap,
  type Router, type RouterCreate, type RouterProbeDetails, type RouterProbeResponse,
  type RouterBootstrapPreview, type RouterBootstrapApplyResult, type BootstrapRisk,
} from "@/services/routers"
import { PageHeader } from "@/components/shared/PageHeader"
import { PageTransition } from "@/components/shared/PageTransition"
import { DataTable, type Column } from "@/components/shared/DataTable"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Select } from "@/components/ui/select"
import { FormField } from "@/components/ui/FormField"
import { Dialog, DialogContent, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { StatusBadge } from "@/components/shared/StatusBadge"
import { useToast } from "@/components/ui/Toaster"
import { cn } from "@/lib/utils"
import {
  Plus, Pencil, Trash2, Router as RouterIcon, PlugZap, Loader2, Copy, CheckCircle2,
  AlertTriangle, ChevronDown, ChevronRight, ShieldCheck, Wand2, Undo2, XCircle,
} from "lucide-react"

const GENERIC_TYPE = "generic"

const ROUTER_TYPES = [
  { value: "mikrotik_routeros", label: "MikroTik RouterOS" },
  { value: "freeradius", label: "FreeRADIUS" },
  { value: GENERIC_TYPE, label: "Generic device (HTTP/TCP, monitor only)" },
]

const ROUTER_TYPE_LABELS: Record<string, string> = {
  mikrotik_routeros: "MikroTik RouterOS",
  freeradius: "FreeRADIUS",
  [GENERIC_TYPE]: "Generic device",
  other: "Other",
}

const routerTypeLabel = (type: string) => ROUTER_TYPE_LABELS[type] ?? type

const MONITOR_ONLY_NOTE =
  "This device is monitored only. Provisioning needs RADIUS or a supported driver."

const PROVISIONING_CAPABILITIES = ["provision", "bootstrap"]

const CAPABILITY_LABELS: Record<string, string> = {
  health: "Health",
  provision: "Provisioning",
  bootstrap: "Bootstrap",
  radius: "RADIUS",
  monitoring: "Monitoring",
  identity: "Identity",
  services: "Services",
}

function routerCapabilities(router: Router): string[] {
  if (Array.isArray(router.capabilities)) return router.capabilities
  return router.type === GENERIC_TYPE
    ? ["health"]
    : ["health", "provision", "bootstrap"]
}

function isMonitorOnly(router: Router): boolean {
  return !routerCapabilities(router).some(
    (cap) => PROVISIONING_CAPABILITIES.includes(cap) || cap.startsWith("provision"),
  )
}

function capabilityLabels(router: Router): string[] {
  if (isMonitorOnly(router)) return ["Monitor only"]
  const labels = routerCapabilities(router).map(
    (cap) => CAPABILITY_LABELS[cap] ?? cap.charAt(0).toUpperCase() + cap.slice(1),
  )
  return Array.from(new Set(labels))
}

function CapabilityBadges({ router, showNote = false }: { router: Router; showNote?: boolean }) {
  const monitorOnly = isMonitorOnly(router)
  return (
    <div className="flex flex-wrap items-center gap-1.5">
      {capabilityLabels(router).map((label) => (
        <span
          key={label}
          className={cn(
            "inline-flex items-center rounded-full px-2 py-0.5 text-[11px] font-medium",
            monitorOnly
              ? "bg-muted text-muted-foreground"
              : "bg-primary/10 text-primary",
          )}
        >
          {label}
        </span>
      ))}
      {showNote && monitorOnly && (
        <p className="w-full text-[11px] leading-snug text-muted-foreground">{MONITOR_ONLY_NOTE}</p>
      )}
    </div>
  )
}

const defaultPortFor = (type: string, useTls: boolean): string => {
  if (type === GENERIC_TYPE) return useTls ? "443" : "80"
  return useTls ? "8729" : "8728"
}

const SERVICE_CHIPS: { key: keyof NonNullable<RouterProbeDetails["services"]>; label: string }[] = [
  { key: "hotspot", label: "Hotspot" },
  { key: "ppp", label: "PPPoE" },
  { key: "dhcp", label: "DHCP" },
  { key: "wireless", label: "Wireless" },
]

const SETUP_STEPS = [
  {
    title: "1. Create a limited API user",
    body: "Give BillMax its own account instead of using admin. Read/write is needed for provisioning and health checks.",
    code: "/user group add name=billmax policy=api,read,write,test\n/user add name=billmax group=billmax password=CHANGE_ME",
  },
  {
    title: "2. Enable the API (and API-SSL for TLS)",
    body: "Turn on the services and keep the ports that you enter in the wizard.",
    code: "/ip service enable api\n/ip service enable api-ssl\n/ip service set api port=8728\n/ip service set api-ssl port=8729",
  },
  {
    title: "3. Allow the BillMax server through the firewall",
    body: "Restrict the API ports to the BillMax server IP so they are never exposed publicly.",
    code: "/ip firewall filter add chain=input protocol=tcp dst-port=8728,8729 src-address=YOUR_BILLMAX_SERVER_IP action=accept place-before=0 comment=\"BillMax API\"",
  },
  {
    title: "4. Hotspot walled-garden & redirect",
    body: "Let the portal load before login and pass the device placeholders through to BillMax.",
    code: "/ip hotspot walled-garden add dst-host=YOUR_BILLMAX_HOST comment=\"BillMax portal\"\n# Redirect URL with MikroTik placeholders:\n# http://YOUR_BILLMAX_HOST/hotspot/login?mac=$(mac)&ip=$(ip)&redirect=$(link-orig)",
  },
]

function relativeTime(value?: string | null): string | null {
  if (!value) return null
  const then = new Date(value).getTime()
  if (Number.isNaN(then)) return null
  const diffMs = Date.now() - then
  const minutes = Math.floor(diffMs / 60000)
  if (minutes < 1) return "just now"
  if (minutes < 60) return `${minutes}m ago`
  const hours = Math.floor(minutes / 60)
  if (hours < 24) return `${hours}h ago`
  const days = Math.floor(hours / 24)
  if (days < 30) return `${days}d ago`
  return new Date(value).toLocaleDateString()
}

type RouterHealth = "online" | "offline" | "never"

function getRouterHealth(router: Router): RouterHealth {
  const status = (router.last_status ?? "").toLowerCase()
  if (["online", "success", "ok", "connected", "up"].includes(status)) return "online"
  if (["offline", "failed", "error", "unreachable", "down"].includes(status) || router.last_error) {
    return "offline"
  }
  if (router.last_seen_at) return "online"
  return "never"
}

function HealthBadge({ router }: { router: Router }) {
  const health = getRouterHealth(router)
  const when = relativeTime(router.last_seen_at)
  const config = {
    online: { label: "Online", dot: "bg-emerald-500", cls: "bg-emerald-500/10 text-emerald-600" },
    offline: { label: "Offline", dot: "bg-red-500", cls: "bg-red-500/10 text-red-600" },
    never: { label: "Never tested", dot: "bg-muted-foreground/40", cls: "bg-muted text-muted-foreground" },
  }[health]
  const title =
    health === "offline" && router.last_error
      ? router.last_error
      : when
        ? `Last checked ${when}`
        : undefined

  return (
    <span
      title={title}
      className={cn(
        "inline-flex max-w-full items-center gap-1.5 rounded-full px-2.5 py-0.5 text-xs font-medium",
        config.cls,
      )}
    >
      <span className={cn("h-1.5 w-1.5 shrink-0 rounded-full", config.dot)} />
      <span className="truncate">
        {config.label}
        {when && health !== "never" ? ` · ${when}` : ""}
      </span>
    </span>
  )
}

const RISK_STYLES: Record<BootstrapRisk, string> = {
  low: "bg-success/10 text-success",
  medium: "bg-warning/10 text-warning",
  high: "bg-destructive/10 text-destructive",
}

function RiskBadge({ risk }: { risk: BootstrapRisk }) {
  return (
    <span
      className={cn(
        "inline-flex items-center rounded-full px-2 py-0.5 text-[11px] font-medium capitalize",
        RISK_STYLES[risk] ?? RISK_STYLES.low,
      )}
    >
      {risk} risk
    </span>
  )
}

interface RouterFormState {
  name: string
  ip_address: string
  api_port: number
  username: string
  password: string
  secret: string
  type: string
  location: string
  is_active: boolean
  use_tls: boolean
}

const emptyForm = (): RouterFormState => ({
  name: "",
  ip_address: "",
  api_port: 8728,
  username: "admin",
  password: "",
  secret: "",
  type: "mikrotik_routeros",
  location: "",
  is_active: true,
  use_tls: false,
})

interface WizardFormState {
  host: string
  port: string
  use_tls: boolean
  username: string
  password: string
  name: string
  type: string
  location: string
  is_active: boolean
}

const emptyWizardForm = (): WizardFormState => ({
  host: "",
  port: "8728",
  use_tls: false,
  username: "admin",
  password: "",
  name: "",
  type: "mikrotik_routeros",
  location: "",
  is_active: true,
})

type WizardStep = 1 | 2 | 3

interface WizardErrors {
  host?: string
  port?: string
  username?: string
  password?: string
  name?: string
}

interface ProbeState {
  status: "idle" | "testing" | "success" | "error"
  result?: RouterProbeResponse
  message?: string
}

interface FormErrors {
  name?: string
  ip_address?: string
  api_port?: string
  username?: string
}

const isValidPort = (value: string): boolean => {
  if (!value.trim()) return true
  if (!/^\d+$/.test(value.trim())) return false
  const port = Number(value)
  return port >= 1 && port <= 65535
}

export function RoutersPage() {
  const queryClient = useQueryClient()
  const { toast } = useToast()
  const [editTarget, setEditTarget] = useState<Router | null>(null)
  const [deleteTarget, setDeleteTarget] = useState<Router | null>(null)
  const [form, setForm] = useState<RouterFormState>(emptyForm())
  const [errors, setErrors] = useState<FormErrors>({})
  const [showGuide, setShowGuide] = useState(false)

  const [wizardOpen, setWizardOpen] = useState(false)
  const [wizardStep, setWizardStep] = useState<WizardStep>(1)
  const [wizardForm, setWizardForm] = useState<WizardFormState>(emptyWizardForm())
  const [wizardErrors, setWizardErrors] = useState<WizardErrors>({})
  const [probe, setProbe] = useState<ProbeState>({ status: "idle" })
  const [cloneSource, setCloneSource] = useState<string | null>(null)

  const [prepareRouter, setPrepareRouter] = useState<Router | null>(null)
  const [prepPortalHost, setPrepPortalHost] = useState("")
  const [prepServerIp, setPrepServerIp] = useState("")
  const [prepRadiusSecret, setPrepRadiusSecret] = useState("")
  const [bootstrapPreview, setBootstrapPreview] = useState<RouterBootstrapPreview | null>(null)
  const [selectedActions, setSelectedActions] = useState<Set<string>>(new Set())
  const [applyResult, setApplyResult] = useState<RouterBootstrapApplyResult | null>(null)
  const [confirmRollback, setConfirmRollback] = useState(false)

  const { data, isLoading } = useQuery({
    queryKey: ["routers"],
    queryFn: () => listRouters(),
  })

  const invalidate = () => queryClient.invalidateQueries({ queryKey: ["routers"] })

  const validate = (): boolean => {
    const e: FormErrors = {}
    if (!form.name.trim()) e.name = "Router name is required"
    if (!form.ip_address.trim()) e.ip_address = "IP address or hostname is required"
    if (form.type !== GENERIC_TYPE && !form.username.trim()) e.username = "Username is required"
    if (!Number.isInteger(form.api_port) || form.api_port < 1 || form.api_port > 65535) {
      e.api_port = "Port must be between 1 and 65535"
    }
    setErrors(e)
    return Object.keys(e).length === 0
  }

  const buildCreatePayload = (): RouterCreate => ({
    name: form.name.trim(),
    ip_address: form.ip_address.trim(),
    api_port: form.api_port,
    username: form.username.trim(),
    type: form.type,
    location: form.location.trim() || undefined,
    secret: form.type === GENERIC_TYPE ? undefined : form.secret.trim() || undefined,
    is_active: form.is_active,
    use_tls: form.use_tls,
    ...(form.password ? { password: form.password } : {}),
  })

  const updateMut = useMutation({
    mutationFn: () => {
      const payload = buildCreatePayload()
      return updateRouter(editTarget!.id, {
        ...payload,
        ...(form.password ? {} : { password: undefined }),
      })
    },
    onSuccess: () => {
      invalidate()
      setEditTarget(null)
      setForm(emptyForm())
      setErrors({})
      toast("success", "Router updated")
    },
    onError: (err: any) => toast("error", err?.response?.data?.detail || "Failed to update router"),
  })

  const deleteMut = useMutation({
    mutationFn: (id: string) => deleteRouter(id),
    onSuccess: () => {
      invalidate()
      setDeleteTarget(null)
      toast("success", "Router deleted")
    },
    onError: (err: any) => toast("error", err?.response?.data?.detail || "Failed to delete router"),
  })

  const testMut = useMutation({
    mutationFn: async (router: Router) => {
      const started = performance.now()
      const result = await testRouterConnection(router.id)
      return { result, latency: Math.round(performance.now() - started) }
    },
    onSuccess: ({ result, latency }, router) => {
      invalidate()
      const summary = `${result.message} (${latency} ms)`
      if (result.success) {
        toast("success", `Connection OK — ${router.name}`, summary)
      } else {
        toast("error", `Connection failed — ${router.name}`, summary)
      }
    },
    onError: (err: any) => {
      toast("error", "Connection test failed", err?.response?.data?.detail || "Could not reach the router")
    },
  })

  const openPrepare = (router: Router) => {
    setPrepareRouter(router)
    setPrepPortalHost(window.location.origin)
    setPrepServerIp("")
    setPrepRadiusSecret("")
    setBootstrapPreview(null)
    setSelectedActions(new Set())
    setApplyResult(null)
    setConfirmRollback(false)
    previewMut.reset()
  }

  const closePrepare = () => {
    setPrepareRouter(null)
    setBootstrapPreview(null)
    setSelectedActions(new Set())
    setApplyResult(null)
    setConfirmRollback(false)
  }

  const previewMut = useMutation({
    mutationFn: (routerId: string) =>
      previewRouterBootstrap(routerId, {
        portal_host: prepPortalHost.trim() || undefined,
        server_ip: prepServerIp.trim() || undefined,
        radius_secret: prepRadiusSecret.trim() || undefined,
      }),
    onSuccess: (result) => {
      setBootstrapPreview(result)
      setApplyResult(null)
      setConfirmRollback(false)
      const next = new Set<string>()
      ;(result.actions ?? []).forEach((action) => {
        if (!action.blocked) next.add(action.id)
      })
      setSelectedActions(next)
    },
    onError: (err: any) =>
      toast("error", "Could not preview changes", err?.response?.data?.detail || "Preview failed"),
  })

  const applyBootstrapMut = useMutation({
    mutationFn: () =>
      applyRouterBootstrap(prepareRouter!.id, {
        portal_host: prepPortalHost.trim() || undefined,
        server_ip: prepServerIp.trim() || undefined,
        radius_secret: prepRadiusSecret.trim() || undefined,
        actions: Array.from(selectedActions),
      }),
    onSuccess: (result) => {
      setApplyResult(result)
      invalidate()
      const applied = result.applied?.length ?? 0
      const errors = result.errors?.length ?? 0
      if (result.success && errors === 0) {
        toast("success", "Router prepared", `${applied} change${applied === 1 ? "" : "s"} applied`)
      } else {
        toast(
          "warning",
          "Preparation finished with issues",
          `${applied} applied, ${errors} error${errors === 1 ? "" : "s"}`,
        )
      }
    },
    onError: (err: any) =>
      toast("error", "Could not apply changes", err?.response?.data?.detail || "Apply failed"),
  })

  const rollbackBootstrapMut = useMutation({
    mutationFn: () => rollbackRouterBootstrap(prepareRouter!.id),
    onSuccess: (result) => {
      setConfirmRollback(false)
      setBootstrapPreview(null)
      setApplyResult(null)
      setSelectedActions(new Set())
      invalidate()
      const errors = result.errors?.length ?? 0
      if (result.success === false || errors > 0) {
        toast("warning", "Rollback finished with issues", `${errors} error${errors === 1 ? "" : "s"}`)
      } else {
        toast("success", "Changes reverted", "The changes BillMax made have been removed.")
      }
    },
    onError: (err: any) =>
      toast("error", "Could not roll back changes", err?.response?.data?.detail || "Rollback failed"),
  })

  const toggleAction = (id: string) => {
    setSelectedActions((current) => {
      const next = new Set(current)
      if (next.has(id)) next.delete(id)
      else next.add(id)
      return next
    })
  }

  const probeMut = useMutation({
    mutationFn: () => {
      const parsedPort = wizardForm.port.trim() ? Number(wizardForm.port) : undefined
      return probeRouter({
        host: wizardForm.host.trim(),
        port: parsedPort,
        username: wizardForm.username.trim(),
        password: wizardForm.password,
        type: wizardForm.type,
        use_tls: wizardForm.use_tls,
      })
    },
    onSuccess: (result) => {
      setProbe({
        status: result.success ? "success" : "error",
        result,
        message: result.message,
      })
      if (result.success && result.details) {
        const details = result.details
        setWizardForm((prev) => {
          const next = { ...prev }
          if (!prev.name.trim()) {
            if (prev.type === GENERIC_TYPE) {
              if (details.title) next.name = details.title
            } else if (details.identity) {
              next.name = details.identity
            }
          }
          if (!prev.port.trim() && details.port) next.port = String(details.port)
          if (typeof details.use_tls === "boolean") next.use_tls = details.use_tls
          else if (typeof details.tls === "boolean") next.use_tls = details.tls
          return next
        })
      }
    },
    onError: (err: any) => {
      setProbe({
        status: "error",
        message: err?.response?.data?.detail || err?.message || "Could not reach the router",
      })
    },
  })

  const saveMut = useMutation({
    mutationFn: async () => {
      const details = probe.result?.details
      const parsedPort = wizardForm.port.trim() ? Number(wizardForm.port) : undefined
      const payload: RouterCreate = {
        name: wizardForm.name.trim(),
        ip_address: (details?.host ?? wizardForm.host).trim(),
        api_port:
          details?.port ??
          parsedPort ??
          (wizardForm.type === GENERIC_TYPE
            ? wizardForm.use_tls
              ? 443
              : 80
            : wizardForm.use_tls
              ? 8729
              : 8728),
        username: wizardForm.username.trim(),
        password: wizardForm.password,
        type: wizardForm.type,
        location: wizardForm.location.trim() || undefined,
        is_active: wizardForm.is_active,
        use_tls: details?.use_tls ?? details?.tls ?? wizardForm.use_tls,
      }
      const created = await createRouter(payload)
      let testResult = null
      let testError: string | null = null
      try {
        testResult = await testRouterConnection(created.id)
      } catch (err: any) {
        testError = err?.response?.data?.detail || "Could not test the new router"
      }
      return { created, testResult, testError }
    },
    onSuccess: ({ created, testResult, testError }) => {
      invalidate()
      setWizardOpen(false)
      resetWizard()
      if (testResult?.success) {
        toast("success", "Router saved & online", `${created.name} responded to the connection test`)
      } else if (testResult) {
        toast("warning", "Router saved", testResult.message || "Saved, but the connection test failed")
      } else {
        toast("warning", "Router saved", testError ?? "Saved, but the connection could not be verified")
      }
      if (isMonitorOnly(created)) {
        toast("info", "Monitor only", MONITOR_ONLY_NOTE)
      } else {
        openPrepare(created)
      }
    },
    onError: (err: any) =>
      toast("error", err?.response?.data?.detail || "Failed to create router"),
  })

  const resetWizard = () => {
    setWizardForm(emptyWizardForm())
    setWizardErrors({})
    setProbe({ status: "idle" })
    setWizardStep(1)
    setCloneSource(null)
  }

  const openCreateWizard = () => {
    resetWizard()
    setWizardOpen(true)
  }

  const openCloneWizard = (router: Router) => {
    setWizardForm({
      host: router.ip_address,
      port: String(
        router.api_port ??
          (router.type === GENERIC_TYPE
            ? router.use_tls
              ? 443
              : 80
            : router.use_tls
              ? 8729
              : 8728),
      ),
      use_tls: router.use_tls ?? router.api_port === 8729,
      username: router.username,
      password: "",
      name: router.name,
      type: router.type,
      location: router.location ?? "",
      is_active: router.is_active,
    })
    setWizardErrors({})
    setProbe({ status: "idle" })
    setWizardStep(1)
    setCloneSource(router.name)
    setWizardOpen(true)
  }

  const handleWizardOpenChange = (open: boolean) => {
    setWizardOpen(open)
    if (!open) resetWizard()
  }

  const updateConnect = (patch: Partial<WizardFormState>) => {
    setWizardForm((prev) => ({ ...prev, ...patch }))
    setWizardErrors({})
    if (probe.status !== "idle") setProbe({ status: "idle" })
  }

  const changeWizardType = (type: string) => {
    setWizardForm((prev) => {
      const wasDefault =
        !prev.port.trim() || prev.port.trim() === defaultPortFor(prev.type, prev.use_tls)
      return {
        ...prev,
        type,
        port: wasDefault ? defaultPortFor(type, prev.use_tls) : prev.port,
      }
    })
    setWizardErrors({})
    if (probe.status !== "idle") setProbe({ status: "idle" })
  }

  const toggleWizardTls = (checked: boolean) => {
    setWizardForm((prev) => {
      const wasDefault =
        !prev.port.trim() || prev.port.trim() === defaultPortFor(prev.type, prev.use_tls)
      return {
        ...prev,
        use_tls: checked,
        port: wasDefault ? defaultPortFor(prev.type, checked) : prev.port,
      }
    })
    setWizardErrors({})
    if (probe.status !== "idle") setProbe({ status: "idle" })
  }

  const validateConnectStep = (): boolean => {
    const e: WizardErrors = {}
    if (!wizardForm.host.trim()) e.host = "Host or IP address is required"
    if (wizardForm.type !== GENERIC_TYPE) {
      if (!wizardForm.username.trim()) e.username = "Username is required"
      if (!wizardForm.password) e.password = "Password is required to test the connection"
    }
    if (!isValidPort(wizardForm.port)) e.port = "Port must be between 1 and 65535"
    setWizardErrors(e)
    return Object.keys(e).length === 0
  }

  const goToDetails = () => {
    if (probe.status !== "success") return
    if (!validateConnectStep()) return
    setWizardStep(2)
  }

  const goToReview = () => {
    const e: WizardErrors = {}
    if (!wizardForm.name.trim()) e.name = "Router name is required"
    if (!isValidPort(wizardForm.port)) e.port = "Port must be between 1 and 65535"
    setWizardErrors(e)
    if (Object.keys(e).length > 0) return
    if (probe.status !== "success") return
    setWizardStep(3)
  }

  const openEdit = (router: Router) => {
    setEditTarget(router)
    setForm({
      name: router.name,
      ip_address: router.ip_address,
      api_port: router.api_port,
      username: router.username,
      password: "",
      secret: router.secret ?? "",
      type: router.type,
      location: router.location ?? "",
      is_active: router.is_active,
      use_tls: router.use_tls ?? (router.api_port === 8729 || router.api_port === 443),
    })
    setErrors({})
  }

  const changeFormType = (type: string) => {
    setForm((prev) => {
      const wasDefault =
        prev.api_port === 8728 ||
        prev.api_port === 8729 ||
        prev.api_port === 80 ||
        prev.api_port === 443
      return {
        ...prev,
        type,
        api_port: wasDefault ? (type === GENERIC_TYPE ? 80 : 8728) : prev.api_port,
        use_tls: wasDefault ? false : prev.use_tls,
      }
    })
    setErrors({})
  }

  const copyText = async (text: string, label: string) => {
    try {
      await navigator.clipboard.writeText(text)
      toast("success", label)
    } catch {
      toast("error", "Could not copy to clipboard")
    }
  }

  const duplicateIp = (data ?? []).some(
    (router) => router.ip_address.trim().toLowerCase() === wizardForm.host.trim().toLowerCase(),
  )

  const prepareMonitorOnly = prepareRouter ? isMonitorOnly(prepareRouter) : false

  const probeDetails = probe.result?.details
  const probeServices = probeDetails?.services
  const wizardIsGeneric = wizardForm.type === GENERIC_TYPE

  const columns: Column<Router>[] = [
    {
      key: "name",
      header: "Name",
      sortable: true,
      cell: (r) => (
        <div className="flex flex-wrap items-center gap-1.5">
          <span className="font-medium">{r.name}</span>
          {isMonitorOnly(r) && (
            <span className="inline-flex items-center rounded-full bg-muted px-2 py-0.5 text-[11px] font-medium text-muted-foreground">
              Monitor only
            </span>
          )}
        </div>
      ),
    },
    {
      key: "ip_address",
      header: "IP Address",
      sortable: true,
      cell: (r) => <span className="font-mono text-xs">{r.ip_address}:{r.api_port}</span>,
    },
    {
      key: "health",
      header: "Health",
      sortable: true,
      sortValue: (r) => getRouterHealth(r),
      cell: (r) => <HealthBadge router={r} />,
    },
    {
      key: "type",
      header: "Type",
      sortable: true,
      hideOnMobile: true,
      cell: (r) => <span className="text-sm">{routerTypeLabel(r.type)}</span>,
    },
    {
      key: "capabilities",
      header: "Capabilities",
      hideOnMobile: true,
      cell: (r) => <CapabilityBadges router={r} />,
    },
    {
      key: "location",
      header: "Location",
      sortable: true,
      hideOnMobile: true,
      cell: (r) => r.location || <span className="text-muted-foreground">—</span>,
    },
    {
      key: "is_active",
      header: "Enabled",
      sortable: true,
      sortValue: (r) => (r.is_active ? 1 : 0),
      cell: (r) => <StatusBadge status={r.is_active ? "active" : "inactive"} />,
    },
    {
      key: "actions",
      header: "",
      cell: (r) => (
        <div className="flex gap-1">
          <span title={isMonitorOnly(r) ? MONITOR_ONLY_NOTE : "Prepare for BillMax"} className="inline-flex">
            <Button
              variant="ghost"
              size="icon"
              title={isMonitorOnly(r) ? "Monitor only" : "Prepare for BillMax"}
              aria-label={
                isMonitorOnly(r)
                  ? `${r.name} is monitored only`
                  : `Prepare ${r.name} for BillMax`
              }
              disabled={isMonitorOnly(r)}
              onClick={() => openPrepare(r)}
            >
              <Wand2 className={cn("h-4 w-4", isMonitorOnly(r) && "opacity-40")} />
            </Button>
          </span>
          <Button
            variant="ghost"
            size="icon"
            title="Test connection"
            aria-label={`Test connection to ${r.name}`}
            disabled={testMut.isPending && testMut.variables?.id === r.id}
            onClick={() => testMut.mutate(r)}
          >
            {testMut.isPending && testMut.variables?.id === r.id ? (
              <Loader2 className="h-4 w-4 animate-spin text-primary" />
            ) : (
              <PlugZap className="h-4 w-4" />
            )}
          </Button>
          <Button
            variant="ghost"
            size="icon"
            title="Clone router"
            aria-label={`Clone ${r.name}`}
            onClick={() => openCloneWizard(r)}
          >
            <Copy className="h-4 w-4" />
          </Button>
          <Button variant="ghost" size="icon" title="Edit" aria-label={`Edit ${r.name}`} onClick={() => openEdit(r)}>
            <Pencil className="h-4 w-4" />
          </Button>
          <Button
            variant="ghost"
            size="icon"
            title="Delete"
            aria-label={`Delete ${r.name}`}
            onClick={() => setDeleteTarget(r)}
          >
            <Trash2 className="h-4 w-4 text-destructive" />
          </Button>
        </div>
      ),
    },
  ]

  const formIsGeneric = form.type === GENERIC_TYPE

  const formContent = (
    <>
      <FormField label="Name" error={errors.name} required>
        <Input
          value={form.name}
          onChange={(e) => { setForm({ ...form, name: e.target.value }); setErrors({ ...errors, name: undefined }) }}
          placeholder="e.g. Core Router — Nairobi"
        />
      </FormField>
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
        <div className="sm:col-span-2">
          <FormField label="IP Address / Host" error={errors.ip_address} required>
            <Input
              value={form.ip_address}
              onChange={(e) => { setForm({ ...form, ip_address: e.target.value }); setErrors({ ...errors, ip_address: undefined }) }}
              placeholder="192.168.88.1"
            />
          </FormField>
        </div>
        <FormField label={formIsGeneric ? "Port" : "API Port"} error={errors.api_port} required>
          <Input
            type="number"
            value={form.api_port}
            onChange={(e) => { setForm({ ...form, api_port: +e.target.value }); setErrors({ ...errors, api_port: undefined }) }}
            min={1}
            max={65535}
          />
        </FormField>
      </div>
      <label className="flex cursor-pointer items-center gap-2 rounded-lg border border-input p-2.5 text-sm">
        <input
          type="checkbox"
          className="h-4 w-4 accent-primary"
          checked={form.use_tls}
          onChange={(e) => {
            const checked = e.target.checked
            setForm((prev) => {
              const wasDefault =
                prev.api_port === 80 ||
                prev.api_port === 443 ||
                prev.api_port === 8728 ||
                prev.api_port === 8729
              const defaultPort = prev.type === GENERIC_TYPE
                ? checked ? 443 : 80
                : checked ? 8729 : 8728
              return { ...prev, use_tls: checked, api_port: wasDefault ? defaultPort : prev.api_port }
            })
          }}
        />
        <span className="flex-1">{formIsGeneric ? "Use HTTPS/TLS" : "Use API-SSL (TLS)"}</span>
        <span className="text-xs text-muted-foreground">{formIsGeneric ? "port 443" : "port 8729"}</span>
      </label>
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
        <FormField label={formIsGeneric ? "Username (optional)" : "Username"} error={errors.username} required={!formIsGeneric}>
          <Input
            value={form.username}
            onChange={(e) => { setForm({ ...form, username: e.target.value }); setErrors({ ...errors, username: undefined }) }}
            autoComplete="off"
          />
        </FormField>
        <FormField label={formIsGeneric ? "Password (optional)" : "Password"}>
          <Input
            type="password"
            value={form.password}
            onChange={(e) => setForm({ ...form, password: e.target.value })}
            placeholder={editTarget ? "Leave blank to keep current" : "Optional"}
            autoComplete="new-password"
          />
        </FormField>
      </div>
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
        <FormField label="Type" required>
          <Select
            options={ROUTER_TYPES}
            value={form.type}
            onChange={(e) => changeFormType(e.target.value)}
          />
        </FormField>
        <FormField label="Status" required>
          <Select
            options={[{ value: "true", label: "Active" }, { value: "false", label: "Inactive" }]}
            value={form.is_active ? "true" : "false"}
            onChange={(e) => setForm({ ...form, is_active: e.target.value === "true" })}
          />
        </FormField>
      </div>
      <div className={cn("grid grid-cols-1 gap-4", formIsGeneric ? "" : "sm:grid-cols-2")}>
        <FormField label="Location">
          <Input
            value={form.location}
            onChange={(e) => setForm({ ...form, location: e.target.value })}
            placeholder="e.g. Westlands POP"
          />
        </FormField>
        {!formIsGeneric && (
          <FormField label="API Secret">
            <Input
              value={form.secret}
              onChange={(e) => setForm({ ...form, secret: e.target.value })}
              placeholder="Optional"
            />
          </FormField>
        )}
      </div>
      {formIsGeneric && (
        <p className="text-xs text-muted-foreground">{MONITOR_ONLY_NOTE}</p>
      )}
    </>
  )

  const wizardSteps: { n: WizardStep; label: string }[] = [
    { n: 1, label: "Connect" },
    { n: 2, label: "Details" },
    { n: 3, label: "Review" },
  ]

  const wizardFooter = (
    <div className="flex flex-col-reverse gap-2 pt-2 sm:flex-row sm:items-center sm:justify-between">
      <div>
        {wizardStep > 1 && (
          <Button
            type="button"
            variant="outline"
            onClick={() => setWizardStep((step) => (step - 1) as WizardStep)}
          >
            Back
          </Button>
        )}
      </div>
      <div className="flex flex-col-reverse gap-2 sm:flex-row">
        <Button type="button" variant="ghost" onClick={() => setWizardOpen(false)}>
          Cancel
        </Button>
        {wizardStep === 1 && (
          <Button type="button" onClick={goToDetails} disabled={probe.status !== "success"}>
            Next
          </Button>
        )}
        {wizardStep === 2 && (
          <Button type="button" onClick={goToReview}>
            Review
          </Button>
        )}
        {wizardStep === 3 && (
          <Button
            type="button"
            onClick={() => saveMut.mutate()}
            disabled={saveMut.isPending || probe.status !== "success"}
          >
            {saveMut.isPending ? (
              <><Loader2 className="mr-2 h-4 w-4 animate-spin" /> Saving…</>
            ) : (
              "Save router"
            )}
          </Button>
        )}
      </div>
    </div>
  )

  return (
    <PageTransition>
      <PageHeader
        title="Routers"
        description={`${data?.length ?? 0} network routers`}
        actions={
          <Button onClick={openCreateWizard}><Plus className="h-4 w-4 mr-2" />New Router</Button>
        }
      />

      <div className="mb-4 rounded-xl border border-border bg-card">
        <button
          type="button"
          onClick={() => setShowGuide((open) => !open)}
          className="flex w-full items-center justify-between gap-2 p-3 text-left sm:p-4"
          aria-expanded={showGuide}
        >
          <span className="flex min-w-0 items-center gap-2">
            <ShieldCheck className="h-4 w-4 shrink-0 text-primary" />
            <span className="text-sm font-medium">MikroTik setup guide</span>
            <span className="hidden truncate text-xs text-muted-foreground sm:inline">
              API user, services & firewall
            </span>
          </span>
          {showGuide ? <ChevronDown className="h-4 w-4 shrink-0" /> : <ChevronRight className="h-4 w-4 shrink-0" />}
        </button>
        {showGuide && (
          <div className="space-y-4 border-t border-border p-3 sm:p-4">
            {SETUP_STEPS.map((step) => (
              <div key={step.title} className="space-y-1.5">
                <div className="flex items-start justify-between gap-2">
                  <div className="min-w-0">
                    <p className="text-sm font-medium">{step.title}</p>
                    <p className="text-xs text-muted-foreground">{step.body}</p>
                  </div>
                  <Button
                    type="button"
                    variant="ghost"
                    size="icon-sm"
                    title="Copy commands"
                    aria-label={`Copy ${step.title}`}
                    onClick={() => copyText(step.code, "Setup commands copied")}
                  >
                    <Copy className="h-3.5 w-3.5" />
                  </Button>
                </div>
                <pre className="overflow-x-auto rounded-lg bg-muted/60 p-2.5 font-mono text-[11px] leading-relaxed text-foreground">
                  {step.code}
                </pre>
              </div>
            ))}
          </div>
        )}
      </div>

      {!isLoading && (data ?? []).length === 0 ? (
        <div className="flex flex-col items-center justify-center gap-4 rounded-xl border border-dashed border-border bg-muted/30 px-4 py-12 text-center">
          <div className="text-muted-foreground/70">
            <RouterIcon className="h-12 w-12" />
          </div>
          <div className="space-y-1">
            <h3 className="text-base font-semibold text-foreground">No routers yet</h3>
            <p className="mx-auto max-w-sm text-sm text-muted-foreground">
              Add your first router so BillMax can provision subscribers and track its health. Generic devices
              such as a GPON/EPON ONT web UI can be added as monitor-only.
            </p>
          </div>
          <ul className="mx-auto max-w-md space-y-1.5 text-left text-sm text-muted-foreground">
            <li className="flex gap-2"><CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-success" /> The router&apos;s host or IP address</li>
            <li className="flex gap-2"><CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-success" /> Credentials (MikroTik API user, or optional for generic devices)</li>
            <li className="flex gap-2"><CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-success" /> A reachable API or web port (8728/8729 for MikroTik, 80/443 for generic)</li>
          </ul>
          <div className="flex flex-col gap-2 sm:flex-row">
            <Button onClick={openCreateWizard}><Plus className="mr-2 h-4 w-4" /> Add router</Button>
            <Button variant="outline" onClick={() => setShowGuide(true)}>
              <ShieldCheck className="mr-2 h-4 w-4" /> Setup guide
            </Button>
          </div>
        </div>
      ) : (
        <DataTable columns={columns} data={data ?? []} loading={isLoading} pageSize={15} minWidth="840px" />
      )}

      <Dialog open={wizardOpen} onOpenChange={handleWizardOpenChange}>
        <DialogContent className="sm:max-w-xl max-h-[92vh] overflow-y-auto">
          <DialogHeader>
            <DialogTitle>{cloneSource ? `Clone router — ${cloneSource}` : "Add router"}</DialogTitle>
          </DialogHeader>

          <div className="flex items-center justify-between gap-1">
            {wizardSteps.map((step, index) => (
              <div key={step.n} className="flex min-w-0 flex-1 items-center gap-1.5">
                <div
                  className={cn(
                    "flex h-7 w-7 shrink-0 items-center justify-center rounded-full border text-xs font-semibold",
                    wizardStep === step.n && "border-primary bg-primary text-primary-foreground",
                    wizardStep > step.n && "border-success/30 bg-success/10 text-success",
                    wizardStep < step.n && "border-border bg-muted text-muted-foreground",
                  )}
                >
                  {wizardStep > step.n ? <CheckCircle2 className="h-4 w-4" /> : step.n}
                </div>
                <span
                  className={cn(
                    "truncate text-[11px] font-medium sm:text-sm",
                    wizardStep === step.n ? "text-foreground" : "text-muted-foreground",
                  )}
                >
                  {step.label}
                </span>
                {index < wizardSteps.length - 1 && <div className="mx-1 h-px flex-1 bg-border" />}
              </div>
            ))}
          </div>

          {wizardStep === 1 && (
            <div className="space-y-4">
              <FormField label="Device type" required>
                <Select
                  options={ROUTER_TYPES}
                  value={wizardForm.type}
                  onChange={(e) => changeWizardType(e.target.value)}
                />
              </FormField>

              <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
                <div className="sm:col-span-2">
                  <FormField label="Host / IP address" error={wizardErrors.host} required>
                    <Input
                      value={wizardForm.host}
                      onChange={(e) => updateConnect({ host: e.target.value })}
                      placeholder="192.168.88.1"
                      autoComplete="off"
                    />
                  </FormField>
                </div>
                <FormField label={wizardIsGeneric ? "Port" : "API port"} error={wizardErrors.port}>
                  <Input
                    type="number"
                    min={1}
                    max={65535}
                    value={wizardForm.port}
                    onChange={(e) => updateConnect({ port: e.target.value })}
                  />
                  <p className="text-[11px] text-muted-foreground">
                    {wizardIsGeneric
                      ? "80 for HTTP, 443 for HTTPS."
                      : "Leave blank to auto-try 8728 / 8729."}
                  </p>
                </FormField>
              </div>

              <label className="flex cursor-pointer items-center gap-2 rounded-lg border border-input p-2.5 text-sm">
                <input
                  type="checkbox"
                  className="h-4 w-4 accent-primary"
                  checked={wizardForm.use_tls}
                  onChange={(e) => toggleWizardTls(e.target.checked)}
                />
                <span className="flex-1">
                  {wizardIsGeneric ? "Use HTTPS/TLS" : "Use API-SSL (TLS)"}
                </span>
                <span className="text-xs text-muted-foreground">
                  {wizardIsGeneric ? "port 443" : "port 8729"}
                </span>
              </label>

              <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                <FormField
                  label={wizardIsGeneric ? "Username (optional)" : "Username"}
                  error={wizardErrors.username}
                  required={!wizardIsGeneric}
                >
                  <Input
                    value={wizardForm.username}
                    onChange={(e) => updateConnect({ username: e.target.value })}
                    autoComplete="off"
                  />
                </FormField>
                <FormField
                  label={wizardIsGeneric ? "Password (optional)" : "Password"}
                  error={wizardErrors.password}
                  required={!wizardIsGeneric}
                >
                  <Input
                    type="password"
                    value={wizardForm.password}
                    onChange={(e) => updateConnect({ password: e.target.value })}
                    placeholder={
                      wizardIsGeneric
                        ? "Optional credentials"
                        : cloneSource
                          ? "Required to test the clone"
                          : "API user password"
                    }
                    autoComplete="new-password"
                  />
                </FormField>
              </div>

              <Button
                type="button"
                className="w-full sm:w-auto"
                onClick={() => { if (validateConnectStep()) probeMut.mutate() }}
                disabled={probeMut.isPending}
              >
                {probeMut.isPending ? (
                  <><Loader2 className="mr-2 h-4 w-4 animate-spin" /> Testing…</>
                ) : (
                  <><PlugZap className="mr-2 h-4 w-4" /> Test connection</>
                )}
              </Button>

              {probe.status === "success" && probe.result?.success && (
                wizardIsGeneric ? (
                  <div className="space-y-2 rounded-lg border border-success/30 bg-success/5 p-3">
                    <div className="flex items-center gap-2 text-sm font-medium text-success">
                      <CheckCircle2 className="h-4 w-4" />
                      {probeDetails?.reachable === false ? "Not reachable" : "Device reachable"}
                    </div>
                    <div className="grid grid-cols-2 gap-2 text-xs sm:grid-cols-3">
                      <div>
                        <p className="text-muted-foreground">HTTP status</p>
                        <p className="truncate font-medium">{probeDetails?.http_status ?? "—"}</p>
                      </div>
                      <div>
                        <p className="text-muted-foreground">Page title</p>
                        <p className="truncate font-medium">{probeDetails?.title || "—"}</p>
                      </div>
                      <div>
                        <p className="text-muted-foreground">Server</p>
                        <p className="truncate font-medium">{probeDetails?.server || "—"}</p>
                      </div>
                      <div>
                        <p className="text-muted-foreground">Latency</p>
                        <p className="truncate font-medium">
                          {typeof probeDetails?.latency_ms === "number" ? `${probeDetails.latency_ms} ms` : "—"}
                        </p>
                      </div>
                      <div>
                        <p className="text-muted-foreground">Security</p>
                        <p className="truncate font-medium">
                          {(probeDetails?.tls ?? wizardForm.use_tls) ? "HTTPS (TLS)" : "HTTP"}
                        </p>
                      </div>
                    </div>
                    <p className="text-xs text-muted-foreground">{probe.result.message}</p>
                  </div>
                ) : (
                  <div className="space-y-2 rounded-lg border border-success/30 bg-success/5 p-3">
                    <div className="flex items-center gap-2 text-sm font-medium text-success">
                      <CheckCircle2 className="h-4 w-4" /> Connection successful
                    </div>
                    <div className="grid grid-cols-2 gap-2 text-xs sm:grid-cols-3">
                      <div>
                        <p className="text-muted-foreground">Identity</p>
                        <p className="truncate font-medium">{probeDetails?.identity || "—"}</p>
                      </div>
                      <div>
                        <p className="text-muted-foreground">Version</p>
                        <p className="truncate font-medium">{probeDetails?.version || "—"}</p>
                      </div>
                      <div>
                        <p className="text-muted-foreground">Board</p>
                        <p className="truncate font-medium">{probeDetails?.board_name || "—"}</p>
                      </div>
                    </div>
                    <div className="flex flex-wrap gap-1.5">
                      {SERVICE_CHIPS.map((service) => {
                        const enabled = Boolean(probeServices?.[service.key])
                        return (
                          <span
                            key={service.key}
                            className={cn(
                              "inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[11px] font-medium",
                              enabled
                                ? "bg-success/10 text-success"
                                : "bg-muted text-muted-foreground",
                            )}
                          >
                            <span className={cn("h-1.5 w-1.5 rounded-full", enabled ? "bg-success" : "bg-muted-foreground/40")} />
                            {service.label}
                          </span>
                        )
                      })}
                    </div>
                    <p className="text-xs text-muted-foreground">{probe.result.message}</p>
                  </div>
                )
              )}

              {probe.status === "error" && (
                <div className="space-y-2 rounded-lg border border-destructive/30 bg-destructive/5 p-3">
                  <div className="flex items-start gap-2">
                    <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-destructive" />
                    <div className="min-w-0">
                      <p className="text-sm font-medium text-destructive">Could not connect</p>
                      <p className="mt-0.5 text-xs text-muted-foreground">
                        {probe.result?.diagnostics?.hint
                          || probe.message
                          || probe.result?.message
                          || "Check the host, credentials and firewall access."}
                      </p>
                      {probe.result?.diagnostics?.code && (
                        <p className="mt-1 font-mono text-[11px] text-muted-foreground">
                          Code: {probe.result.diagnostics.code}
                        </p>
                      )}
                    </div>
                  </div>
                  <Button type="button" variant="outline" size="sm" onClick={() => probeMut.mutate()}>
                    Try again
                  </Button>
                </div>
              )}

              {probe.status !== "success" && (
                <p className="text-xs text-muted-foreground">
                  {wizardIsGeneric
                    ? "Run a successful test to continue. The test checks the web endpoint and reports the HTTP status, title, server and latency."
                    : "Run a successful test to continue. The test checks the API port, credentials and detected services."}
                </p>
              )}
            </div>
          )}

          {wizardStep === 2 && (
            <div className="space-y-4">
              <FormField label="Router name" error={wizardErrors.name} required>
                <Input
                  value={wizardForm.name}
                  onChange={(e) => { setWizardForm({ ...wizardForm, name: e.target.value }); setWizardErrors({ ...wizardErrors, name: undefined }) }}
                  placeholder="e.g. Core Router — Nairobi"
                />
              </FormField>

              <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                <FormField label="Type" required>
                  <Select
                    options={ROUTER_TYPES}
                    value={wizardForm.type}
                    onChange={(e) => changeWizardType(e.target.value)}
                  />
                </FormField>
                <FormField label="Location / area">
                  <Input
                    value={wizardForm.location}
                    onChange={(e) => setWizardForm({ ...wizardForm, location: e.target.value })}
                    placeholder="e.g. Westlands POP"
                  />
                </FormField>
              </div>

              <label className="flex cursor-pointer items-center gap-2 rounded-lg border border-input p-2.5 text-sm">
                <input
                  type="checkbox"
                  className="h-4 w-4 accent-primary"
                  checked={wizardForm.is_active}
                  onChange={(e) => setWizardForm({ ...wizardForm, is_active: e.target.checked })}
                />
                <span className="flex-1">
                  Active
                  <span className="ml-1 text-xs text-muted-foreground">
                    {wizardIsGeneric ? "monitored for health" : "available for provisioning"}
                  </span>
                </span>
              </label>

              {wizardIsGeneric && (
                <p className="text-xs text-muted-foreground">{MONITOR_ONLY_NOTE}</p>
              )}

              {duplicateIp && (
                <div className="flex items-start gap-2 rounded-lg border border-warning/30 bg-warning/10 p-3 text-xs text-warning">
                  <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
                  <span>
                    A router with host <span className="font-mono">{wizardForm.host}</span> already exists.
                    You can still save it, but double-check this is not a duplicate.
                  </span>
                </div>
              )}
            </div>
          )}

          {wizardStep === 3 && (
            <div className="space-y-3">
              <div className="rounded-lg border border-border bg-muted/30 p-3">
                <dl className="grid grid-cols-1 gap-2 text-sm sm:grid-cols-2">
                  <div>
                    <dt className="text-xs text-muted-foreground">Name</dt>
                    <dd className="font-medium">{wizardForm.name || "—"}</dd>
                  </div>
                  <div>
                    <dt className="text-xs text-muted-foreground">Host</dt>
                    <dd className="font-mono text-sm">{wizardForm.host}:{probeDetails?.port ?? (wizardForm.port || "—")}</dd>
                  </div>
                  <div>
                    <dt className="text-xs text-muted-foreground">Security</dt>
                    <dd>
                      {wizardIsGeneric
                        ? ((probeDetails?.tls ?? wizardForm.use_tls) ? "HTTPS (TLS)" : "HTTP")
                        : ((probeDetails?.use_tls ?? wizardForm.use_tls) ? "API-SSL (TLS)" : "Plain API")}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-xs text-muted-foreground">Username</dt>
                    <dd className="font-mono text-sm">{wizardForm.username}</dd>
                  </div>
                  <div>
                    <dt className="text-xs text-muted-foreground">Type</dt>
                    <dd>{routerTypeLabel(wizardForm.type)}</dd>
                  </div>
                  <div>
                    <dt className="text-xs text-muted-foreground">Location</dt>
                    <dd>{wizardForm.location || "—"}</dd>
                  </div>
                  <div>
                    <dt className="text-xs text-muted-foreground">Status</dt>
                    <dd>{wizardForm.is_active ? "Active" : "Inactive"}</dd>
                  </div>
                  <div>
                    <dt className="text-xs text-muted-foreground">Detected</dt>
                    <dd className="truncate">
                      {wizardIsGeneric ? (
                        probeDetails?.title || probeDetails?.server || "HTTP device"
                      ) : (
                        <>
                          {probeDetails?.identity || "RouterOS"}
                          {probeDetails?.version ? ` · ${probeDetails.version}` : ""}
                        </>
                      )}
                    </dd>
                  </div>
                </dl>
                {!wizardIsGeneric && (
                  <div className="mt-3 flex flex-wrap gap-1.5">
                    {SERVICE_CHIPS.filter((service) => Boolean(probeServices?.[service.key])).map((service) => (
                      <span key={service.key} className="inline-flex items-center gap-1 rounded-full bg-success/10 px-2 py-0.5 text-[11px] font-medium text-success">
                        <CheckCircle2 className="h-3 w-3" /> {service.label}
                      </span>
                    ))}
                  </div>
                )}
              </div>
              {wizardIsGeneric && (
                <div className="flex flex-wrap items-center gap-1.5 rounded-lg border border-border bg-muted/30 p-3 text-xs text-muted-foreground">
                  <span className="inline-flex items-center rounded-full bg-muted px-2 py-0.5 text-[11px] font-medium">
                    Monitor only
                  </span>
                  <span>{MONITOR_ONLY_NOTE}</span>
                </div>
              )}
              <p className="text-xs text-muted-foreground">
                Saving creates the router with the tested values, then immediately runs a connection test.
              </p>
            </div>
          )}

          {wizardFooter}
        </DialogContent>
      </Dialog>

      <Dialog
        open={!!editTarget}
        onOpenChange={(o) => { if (!o) { setEditTarget(null); setForm(emptyForm()); setErrors({}) } }}
      >
        <DialogContent className="sm:max-w-lg max-h-[90vh] overflow-y-auto">
          <DialogHeader><DialogTitle>Edit Router — {editTarget?.name}</DialogTitle></DialogHeader>
          {editTarget && (
            <div className="rounded-lg border border-border bg-muted/30 p-2.5">
              <CapabilityBadges router={editTarget} showNote />
            </div>
          )}
          <form onSubmit={(e) => { e.preventDefault(); if (validate()) updateMut.mutate() }} className="space-y-4">
            {formContent}
            <div className="flex flex-col-reverse sm:flex-row justify-end gap-2 pt-2">
              <Button type="button" variant="outline" onClick={() => { setEditTarget(null); setForm(emptyForm()); setErrors({}) }}>Cancel</Button>
              <Button type="submit" disabled={updateMut.isPending}>Save Changes</Button>
            </div>
          </form>
        </DialogContent>
      </Dialog>

      <Dialog open={!!deleteTarget} onOpenChange={(o) => { if (!o) setDeleteTarget(null) }}>
        <DialogContent className="sm:max-w-md">
          <DialogHeader><DialogTitle>Delete Router</DialogTitle></DialogHeader>
          <p className="text-sm text-muted-foreground">
            Are you sure you want to delete <span className="font-medium text-foreground">{deleteTarget?.name}</span>?
            This action cannot be undone.
          </p>
          <div className="flex flex-col-reverse sm:flex-row justify-end gap-2 pt-2">
            <Button type="button" variant="outline" onClick={() => setDeleteTarget(null)}>Cancel</Button>
            <Button
              type="button"
              variant="destructive"
              disabled={deleteMut.isPending}
              onClick={() => deleteTarget && deleteMut.mutate(deleteTarget.id)}
            >
              Delete
            </Button>
          </div>
        </DialogContent>
      </Dialog>

      <Dialog open={!!prepareRouter} onOpenChange={(o) => { if (!o) closePrepare() }}>
        <DialogContent className="sm:max-w-2xl max-h-[92vh] overflow-y-auto">
          <DialogHeader>
            <DialogTitle>Prepare for BillMax — {prepareRouter?.name}</DialogTitle>
          </DialogHeader>

          <div className="space-y-4">
            {prepareRouter && <CapabilityBadges router={prepareRouter} showNote />}

            {prepareMonitorOnly ? (
              <div className="space-y-2 rounded-lg border border-border bg-muted/30 p-3 text-sm text-muted-foreground">
                <p className="font-medium text-foreground">Provisioning unavailable</p>
                <p className="text-xs">{MONITOR_ONLY_NOTE}</p>
              </div>
            ) : (
              <p className="text-xs text-muted-foreground">
                Preview the router changes BillMax needs for the portal, RADIUS and provisioning, then apply only the
                actions you select.
              </p>
            )}

            {!prepareMonitorOnly && (
              <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                <FormField label="Portal host">
                  <Input
                    value={prepPortalHost}
                    onChange={(e) => setPrepPortalHost(e.target.value)}
                    placeholder="https://portal.example.com"
                  />
                </FormField>
                <FormField label="BillMax server public IP">
                  <Input
                    value={prepServerIp}
                    onChange={(e) => setPrepServerIp(e.target.value)}
                    placeholder="203.0.113.10"
                  />
                </FormField>
                <FormField label="RADIUS secret (optional)" className="sm:col-span-2">
                  <Input
                    type="password"
                    autoComplete="new-password"
                    value={prepRadiusSecret}
                    onChange={(e) => setPrepRadiusSecret(e.target.value)}
                    placeholder="Shared secret"
                  />
                </FormField>
              </div>
            )}

            <div className="flex flex-wrap gap-2">
              <Button
                type="button"
                onClick={() => prepareRouter && previewMut.mutate(prepareRouter.id)}
                disabled={previewMut.isPending || prepareMonitorOnly}
              >
                {previewMut.isPending ? (
                  <><Loader2 className="mr-2 h-4 w-4 animate-spin" /> Previewing…</>
                ) : (
                  <><Wand2 className="mr-2 h-4 w-4" /> Preview changes</>
                )}
              </Button>
              {prepareRouter && (
                <Button
                  type="button"
                  variant="outline"
                  disabled={testMut.isPending && testMut.variables?.id === prepareRouter.id}
                  onClick={() => testMut.mutate(prepareRouter)}
                >
                  <PlugZap className="mr-2 h-4 w-4" /> Test connection
                </Button>
              )}
            </div>

            {bootstrapPreview && (bootstrapPreview.warnings?.length ?? 0) > 0 && (
              <div className="space-y-1 rounded-lg border border-warning/30 bg-warning/10 p-3">
                {(bootstrapPreview.warnings ?? []).map((warning, index) => (
                  <p key={index} className="flex items-start gap-2 text-xs text-warning">
                    <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
                    <span>{warning}</span>
                  </p>
                ))}
              </div>
            )}

            {bootstrapPreview && (
              <div className="space-y-2">
                <div className="flex items-center justify-between gap-2">
                  <h4 className="text-sm font-semibold">Planned changes</h4>
                  <span className="text-xs text-muted-foreground">
                    {selectedActions.size} of {bootstrapPreview.actions?.length ?? 0} selected
                  </span>
                </div>
                {(bootstrapPreview.actions ?? []).length === 0 ? (
                  <p className="rounded-lg border border-dashed p-3 text-sm text-muted-foreground">
                    No changes are needed for this router.
                  </p>
                ) : (
                  <div className="space-y-2">
                    {(bootstrapPreview.actions ?? []).map((action) => {
                      const selected = selectedActions.has(action.id)
                      return (
                        <label
                          key={action.id}
                          className={cn(
                            "flex cursor-pointer items-start gap-3 rounded-lg border p-3 transition-colors",
                            action.blocked
                              ? "cursor-not-allowed border-border bg-muted/30 opacity-70"
                              : "border-input hover:border-muted-foreground/30",
                            selected && !action.blocked && "border-primary/40 bg-primary/5",
                          )}
                        >
                          <input
                            type="checkbox"
                            className="mt-0.5 h-4 w-4 accent-primary"
                            checked={selected && !action.blocked}
                            disabled={action.blocked || applyBootstrapMut.isPending}
                            onChange={() => toggleAction(action.id)}
                          />
                          <span className="min-w-0 flex-1 space-y-1">
                            <span className="flex flex-wrap items-center gap-1.5">
                              <span className="text-sm font-medium">{action.title}</span>
                              <RiskBadge risk={action.risk} />
                              {action.exists && (
                                <span className="inline-flex items-center rounded-full bg-muted px-2 py-0.5 text-[11px] font-medium text-muted-foreground">
                                  Already exists
                                </span>
                              )}
                            </span>
                            <span className="block text-xs text-muted-foreground">{action.description}</span>
                            {action.path && (
                              <span className="block truncate font-mono text-[11px] text-muted-foreground/80">
                                {action.path}
                              </span>
                            )}
                            {action.blocked && (
                              <span className="flex items-start gap-1.5 text-xs text-warning">
                                <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
                                <span>{action.hint || "This action cannot be applied automatically."}</span>
                              </span>
                            )}
                          </span>
                        </label>
                      )
                    })}
                  </div>
                )}

                <div className="flex flex-wrap items-center gap-2 pt-1">
                  <Button
                    type="button"
                    onClick={() => applyBootstrapMut.mutate()}
                    disabled={
                      applyBootstrapMut.isPending || selectedActions.size === 0 || !!applyResult
                    }
                  >
                    {applyBootstrapMut.isPending ? (
                      <><Loader2 className="mr-2 h-4 w-4 animate-spin" /> Applying…</>
                    ) : (
                      "Apply selected"
                    )}
                  </Button>
                  <Button type="button" variant="ghost" onClick={closePrepare}>
                    Close
                  </Button>
                </div>
              </div>
            )}

            {applyResult && (
              <div className="space-y-3 rounded-lg border border-border bg-muted/20 p-3">
                <div className="flex items-center gap-2 text-sm font-medium">
                  {applyResult.success && (applyResult.errors?.length ?? 0) === 0 ? (
                    <CheckCircle2 className="h-4 w-4 text-success" />
                  ) : (
                    <AlertTriangle className="h-4 w-4 text-warning" />
                  )}
                  {applyResult.success && (applyResult.errors?.length ?? 0) === 0
                    ? "Changes applied"
                    : "Apply finished with issues"}
                </div>

                {(applyResult.applied?.length ?? 0) > 0 && (
                  <div className="space-y-1">
                    <p className="text-xs font-medium text-success">Applied</p>
                    <ul className="space-y-0.5">
                      {(applyResult.applied ?? []).map((item) => (
                        <li key={item} className="flex items-start gap-1.5 text-xs text-muted-foreground">
                          <CheckCircle2 className="mt-0.5 h-3.5 w-3.5 shrink-0 text-success" />
                          <span className="break-words">{item}</span>
                        </li>
                      ))}
                    </ul>
                  </div>
                )}

                {(applyResult.skipped?.length ?? 0) > 0 && (
                  <div className="space-y-1">
                    <p className="text-xs font-medium text-muted-foreground">Skipped</p>
                    <ul className="space-y-0.5">
                      {(applyResult.skipped ?? []).map((item) => (
                        <li key={item} className="text-xs text-muted-foreground">• {item}</li>
                      ))}
                    </ul>
                  </div>
                )}

                {(applyResult.errors?.length ?? 0) > 0 && (
                  <div className="space-y-1">
                    <p className="text-xs font-medium text-destructive">Errors</p>
                    <ul className="space-y-0.5">
                      {(applyResult.errors ?? []).map((item) => (
                        <li key={item} className="flex items-start gap-1.5 text-xs text-destructive">
                          <XCircle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
                          <span className="break-words">{item}</span>
                        </li>
                      ))}
                    </ul>
                  </div>
                )}

                {confirmRollback ? (
                  <div className="space-y-2 rounded-lg border border-destructive/30 bg-destructive/5 p-2.5">
                    <p className="text-xs text-foreground">
                      Undo every change BillMax applied to this router? This removes the entries created by the
                      preparation.
                    </p>
                    <div className="flex flex-wrap gap-2">
                      <Button
                        type="button"
                        variant="destructive"
                        size="sm"
                        disabled={rollbackBootstrapMut.isPending}
                        onClick={() => rollbackBootstrapMut.mutate()}
                      >
                        {rollbackBootstrapMut.isPending ? (
                          <><Loader2 className="mr-2 h-4 w-4 animate-spin" /> Undoing…</>
                        ) : (
                          "Yes, undo"
                        )}
                      </Button>
                      <Button
                        type="button"
                        variant="outline"
                        size="sm"
                        disabled={rollbackBootstrapMut.isPending}
                        onClick={() => setConfirmRollback(false)}
                      >
                        Cancel
                      </Button>
                    </div>
                  </div>
                ) : (
                  <Button
                    type="button"
                    variant="outline"
                    onClick={() => setConfirmRollback(true)}
                  >
                    <Undo2 className="mr-2 h-4 w-4" /> Undo
                  </Button>
                )}
              </div>
            )}
          </div>
        </DialogContent>
      </Dialog>
    </PageTransition>
  )
}

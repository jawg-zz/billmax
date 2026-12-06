import { useEffect, useState, type KeyboardEvent } from "react"
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import {
  getSettings,
  saveSettings,
  saveOrganization,
  sendTestSms,
  type SmsTestResult,
} from "@/services/settings"
import { listRouters } from "@/services/routers"
import { PageTransition } from "@/components/shared/PageTransition"
import { PageHeader } from "@/components/shared/PageHeader"
import { CardSkeleton } from "@/components/ui/Skeleton"
import { useToast } from "@/components/ui/Toaster"
import { cn } from "@/lib/utils"
import { Bell, Building2, MessageSquare, Network, ReceiptText, Smartphone, Wifi } from "lucide-react"
import type { LucideIcon } from "lucide-react"
import { GeneralSettingsTab } from "./GeneralSettingsTab"
import { BillingSettingsTab } from "./BillingSettingsTab"
import { MpesaSettingsTab } from "./MpesaSettingsTab"
import { SmsSettingsTab } from "./SmsSettingsTab"
import { ProvisioningSettingsTab } from "./ProvisioningSettingsTab"
import { HotspotSettingsTab } from "./HotspotSettingsTab"
import { NotificationsSettingsTab } from "./NotificationsSettingsTab"
import {
  buildHotspotPlans,
  defaultBilling,
  defaultEmail,
  defaultMpesa,
  defaultOrg,
  defaultProvisioning,
  defaultSms,
  defaultWhatsapp,
  type BillingForm,
  type EmailForm,
  type HotspotPlanForm,
  type MpesaForm,
  parseHotspotPlans,
  type OrgForm,
  type ProvisioningForm,
  type SaveStatus,
  type SmsForm,
  type TabKey,
  type WhatsappForm,
} from "./types"

const tabs: { key: TabKey; label: string; icon: LucideIcon }[] = [
  { key: "general", label: "General", icon: Building2 },
  { key: "billing", label: "Billing & Tax", icon: ReceiptText },
  { key: "mpesa", label: "M-Pesa", icon: Smartphone },
  { key: "sms", label: "SMS", icon: MessageSquare },
  { key: "provisioning", label: "Provisioning", icon: Network },
  { key: "hotspot", label: "Hotspot", icon: Wifi },
  { key: "notifications", label: "Notifications", icon: Bell },
]

export function SettingsPage() {
  const [activeTab, setActiveTab] = useState<TabKey>("general")
  const { toast } = useToast()
  const queryClient = useQueryClient()

  const [orgForm, setOrgForm] = useState<OrgForm>(defaultOrg)
  const [mpesaForm, setMpesaForm] = useState<MpesaForm>(defaultMpesa)
  const [emailForm, setEmailForm] = useState<EmailForm>(defaultEmail)
  const [whatsappForm, setWhatsappForm] = useState<WhatsappForm>(defaultWhatsapp)
  const [provisioningForm, setProvisioningForm] =
    useState<ProvisioningForm>(defaultProvisioning)
  const [billingForm, setBillingForm] = useState<BillingForm>(defaultBilling)
  const [smsForm, setSmsForm] = useState<SmsForm>(defaultSms)
  const [hotspotPlans, setHotspotPlans] = useState<HotspotPlanForm[]>([])
  const [hotspotRouterId, setHotspotRouterId] = useState("")
  const [smsTestForm, setSmsTestForm] = useState({
    to: "",
    message: "This is a test SMS from BillMax.",
  })
  const [smsTestResult, setSmsTestResult] = useState<SmsTestResult | null>(null)
  const [savingTab, setSavingTab] = useState<TabKey | null>(null)
  const [saveStatuses, setSaveStatuses] = useState<Partial<Record<TabKey, SaveStatus>>>({})

  const { data, isLoading } = useQuery({
    queryKey: ["settings"],
    queryFn: getSettings,
  })

  const {
    data: routers,
    isLoading: routersLoading,
    isError: routersError,
    refetch: refetchRouters,
  } = useQuery({
    queryKey: ["routers"],
    queryFn: () => listRouters(),
    enabled: activeTab === "hotspot",
    staleTime: 60_000,
  })

  useEffect(() => {
    if (!data) return
    setOrgForm({
      name: data.organization?.name ?? "",
      address: data.organization?.address ?? "",
      phone: data.organization?.phone ?? "",
      email: data.organization?.email ?? "",
      kra_pin: data.organization?.kra_pin ?? "",
    })
    const c = data.config ?? {}
    setMpesaForm({
      environment: c.mpesa?.environment ?? "sandbox",
      consumer_key: c.mpesa?.consumer_key ?? "",
      consumer_secret: c.mpesa?.consumer_secret ?? "",
      passkey: c.mpesa?.passkey ?? "",
      shortcode: c.mpesa?.shortcode ?? "",
      initiator_name: c.mpesa?.initiator_name ?? "",
      security_credential: c.mpesa?.security_credential ?? "",
      callback_url: c.mpesa?.callback_url ?? "",
    })
    setEmailForm({
      smtp_host: c.email?.smtp_host ?? "",
      smtp_port: c.email?.smtp_port ?? "587",
      smtp_user: c.email?.smtp_user ?? "",
      smtp_password: c.email?.smtp_password ?? "",
      from_address: c.email?.from_address ?? "",
    })
    setWhatsappForm({
      enabled: c.whatsapp?.enabled ?? false,
      api_url: c.whatsapp?.api_url ?? "",
      api_key: c.whatsapp?.api_key ?? "",
    })
    setProvisioningForm({
      backend: c.provisioning?.backend ?? "mock",
      routeros_host: c.provisioning?.routeros_host ?? "",
      routeros_port: c.provisioning?.routeros_port ?? "8728",
      routeros_username: c.provisioning?.routeros_username ?? "",
      routeros_password: c.provisioning?.routeros_password ?? "",
      radius_db_url: c.provisioning?.radius_db_url ?? "",
      auto_provision: c.provisioning?.auto_provision ?? false,
      auto_sync_status: c.provisioning?.auto_sync_status ?? false,
    })
    setBillingForm({
      vat_rate: c.billing?.vat_rate ?? "16",
      invoice_due_days: c.billing?.invoice_due_days ?? "30",
      suspension_overdue_days: c.billing?.suspension_overdue_days ?? "60",
      auto_send_invoice: c.billing?.auto_send_invoice ?? "No",
      currency: c.billing?.currency ?? "KES",
      timezone: c.billing?.timezone ?? "Africa/Nairobi",
    })
    const smsHeaders = c.sms?.generic_http?.headers
    const smsHeadersText =
      typeof smsHeaders === "string"
        ? smsHeaders
        : smsHeaders && Object.keys(smsHeaders).length
          ? JSON.stringify(smsHeaders, null, 2)
          : ""
    setSmsForm({
      enabled: c.sms?.enabled ?? false,
      provider: c.sms?.provider ?? "generic_http",
      sender_id: c.sms?.sender_id ?? "",
      generic_http: {
        url: c.sms?.generic_http?.url ?? "",
        method: c.sms?.generic_http?.method ?? "POST",
        headers: smsHeadersText,
        body_template:
          c.sms?.generic_http?.body_template ?? defaultSms.generic_http.body_template,
        success_status_codes: c.sms?.generic_http?.success_status_codes ?? "",
        success_contains: c.sms?.generic_http?.success_contains ?? "",
      },
      africastalking: {
        username: c.sms?.africastalking?.username ?? "",
        api_key: c.sms?.africastalking?.api_key ?? "",
      },
      twilio: {
        account_sid: c.sms?.twilio?.account_sid ?? "",
        auth_token: c.sms?.twilio?.auth_token ?? "",
        from_number: c.sms?.twilio?.from_number ?? "",
      },
    })
    const hotspotConfig = c.hotspot
    const hotspotSource =
      hotspotConfig?.plans ??
      (hotspotConfig && typeof hotspotConfig === "object" && hotspotConfig.name
        ? [hotspotConfig]
        : [])
    setHotspotPlans(parseHotspotPlans(hotspotSource))
    setHotspotRouterId(
      hotspotConfig?.router_id == null ? "" : String(hotspotConfig.router_id),
    )
  }, [data])

  const setStatus = (tab: TabKey, status?: SaveStatus) => {
    setSaveStatuses((current) => ({ ...current, [tab]: status }))
  }

  const orgMutation = useMutation({
    mutationFn: () =>
      saveOrganization({
        name: orgForm.name,
        address: orgForm.address,
        phone: orgForm.phone,
        email: orgForm.email,
        kra_pin: orgForm.kra_pin,
      }),
    onMutate: () => {
      setSavingTab("general")
      setStatus("general")
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["settings"] })
      toast("success", "Organization settings saved")
      setStatus("general", { type: "success", message: "Organization settings saved" })
    },
    onError: () => {
      toast("error", "Failed to save organization settings")
      setStatus("general", {
        type: "error",
        message: "Failed to save organization settings",
      })
    },
    onSettled: () => setSavingTab(null),
  })

  const configMutation = useMutation({
    mutationFn: (vars: { tab: TabKey; config: Record<string, any> }) =>
      saveSettings(vars.config),
    onMutate: (vars) => {
      setSavingTab(vars.tab)
      setStatus(vars.tab)
    },
    onSuccess: (_result, vars) => {
      queryClient.invalidateQueries({ queryKey: ["settings"] })
      toast("success", "Settings saved")
      setStatus(vars.tab, { type: "success", message: "Settings saved" })
    },
    onError: (_error, vars) => {
      toast("error", "Failed to save settings")
      setStatus(vars.tab, { type: "error", message: "Failed to save settings" })
    },
    onSettled: () => setSavingTab(null),
  })

  const buildSmsConfig = (): Record<string, any> | null => {
    let headers: Record<string, unknown> = {}
    const rawHeaders = smsForm.generic_http.headers.trim()
    if (rawHeaders) {
      try {
        const parsed = JSON.parse(rawHeaders)
        if (parsed && typeof parsed === "object" && !Array.isArray(parsed)) {
          headers = parsed
        } else {
          toast("error", "SMS headers must be a JSON object")
          return null
        }
      } catch {
        toast("error", "SMS headers must be valid JSON")
        return null
      }
    }
    return {
      ...(data?.config?.sms ?? {}),
      enabled: smsForm.enabled,
      provider: smsForm.provider,
      sender_id: smsForm.sender_id,
      generic_http: {
        ...(data?.config?.sms?.generic_http ?? {}),
        url: smsForm.generic_http.url,
        method: smsForm.generic_http.method,
        headers,
        body_template: smsForm.generic_http.body_template,
        success_status_codes: smsForm.generic_http.success_status_codes,
        success_contains: smsForm.generic_http.success_contains,
      },
      africastalking: {
        ...(data?.config?.sms?.africastalking ?? {}),
        username: smsForm.africastalking.username,
        api_key: smsForm.africastalking.api_key,
      },
      twilio: {
        ...(data?.config?.sms?.twilio ?? {}),
        account_sid: smsForm.twilio.account_sid,
        auth_token: smsForm.twilio.auth_token,
        from_number: smsForm.twilio.from_number,
      },
    }
  }

  const smsTestMutation = useMutation({
    mutationFn: (vars: { to: string; message: string; smsConfig: Record<string, any> }) =>
      sendTestSms({
        to: vars.to,
        message: vars.message,
        config: { sms: vars.smsConfig },
      }),
    onMutate: () => setSmsTestResult(null),
    onSuccess: (result) => {
      setSmsTestResult(result)
      toast(result.success ? "success" : "error", result.message, result.error ?? undefined)
    },
    onError: (err: any) => {
      const detail = err?.response?.data?.detail || "Failed to send test SMS"
      setSmsTestResult({ success: false, message: "Test SMS failed", error: detail })
      toast("error", "Test SMS failed", detail)
    },
  })

  const saveConfig = (tab: TabKey, config: Record<string, any>) =>
    configMutation.mutate({ tab, config })

  const handleSaveOrg = () => orgMutation.mutate()

  const handleSaveMpesa = () =>
    saveConfig("mpesa", {
      ...data?.config,
      mpesa: {
        ...(data?.config?.mpesa ?? {}),
        environment: mpesaForm.environment,
        consumer_key: mpesaForm.consumer_key,
        consumer_secret: mpesaForm.consumer_secret,
        passkey: mpesaForm.passkey,
        shortcode: mpesaForm.shortcode,
        initiator_name: mpesaForm.initiator_name,
        security_credential: mpesaForm.security_credential,
        callback_url: mpesaForm.callback_url,
      },
    })

  const handleSaveProvisioning = () =>
    saveConfig("provisioning", {
      ...data?.config,
      provisioning: {
        ...(data?.config?.provisioning ?? {}),
        backend: provisioningForm.backend,
        routeros_host: provisioningForm.routeros_host,
        routeros_port: provisioningForm.routeros_port,
        routeros_username: provisioningForm.routeros_username,
        routeros_password: provisioningForm.routeros_password,
        radius_db_url: provisioningForm.radius_db_url,
        auto_provision: provisioningForm.auto_provision,
        auto_sync_status: provisioningForm.auto_sync_status,
      },
    })

  const handleSaveBilling = () =>
    saveConfig("billing", {
      ...data?.config,
      billing: {
        ...(data?.config?.billing ?? {}),
        vat_rate: billingForm.vat_rate,
        invoice_due_days: billingForm.invoice_due_days,
        suspension_overdue_days: billingForm.suspension_overdue_days,
        auto_send_invoice: billingForm.auto_send_invoice,
        currency: billingForm.currency,
        timezone: billingForm.timezone,
      },
    })

  const handleSaveNotifications = () =>
    saveConfig("notifications", {
      ...data?.config,
      email: {
        ...(data?.config?.email ?? {}),
        smtp_host: emailForm.smtp_host,
        smtp_port: emailForm.smtp_port,
        smtp_user: emailForm.smtp_user,
        smtp_password: emailForm.smtp_password,
        from_address: emailForm.from_address,
      },
      whatsapp: {
        ...(data?.config?.whatsapp ?? {}),
        enabled: whatsappForm.enabled,
        api_url: whatsappForm.api_url,
        api_key: whatsappForm.api_key,
      },
    })

  const handleSaveSms = () => {
    const smsConfig = buildSmsConfig()
    if (!smsConfig) return
    saveConfig("sms", { ...data?.config, sms: smsConfig })
  }

  const handleSaveHotspot = () =>
    saveConfig("hotspot", {
      hotspot: {
        ...(data?.config?.hotspot ?? {}),
        router_id: hotspotRouterId.trim() || null,
        plans: buildHotspotPlans(hotspotPlans),
      },
    })

  const handleTestSms = () => {
    const smsConfig = buildSmsConfig()
    if (!smsConfig) return
    if (!smsTestForm.to.trim()) {
      toast("error", "Enter a phone number to test")
      return
    }
    smsTestMutation.mutate({
      to: smsTestForm.to.trim(),
      message: smsTestForm.message,
      smsConfig,
    })
  }

  const handleTestEmail = () => {
    toast("info", "Email test not yet implemented")
  }

  const handleTabKeyDown = (event: KeyboardEvent<HTMLButtonElement>, index: number) => {
    let nextIndex: number | null = null
    if (event.key === "ArrowRight") nextIndex = (index + 1) % tabs.length
    else if (event.key === "ArrowLeft") nextIndex = (index - 1 + tabs.length) % tabs.length
    else if (event.key === "Home") nextIndex = 0
    else if (event.key === "End") nextIndex = tabs.length - 1
    if (nextIndex === null) return

    event.preventDefault()
    const nextKey = tabs[nextIndex].key
    setActiveTab(nextKey)
    window.requestAnimationFrame(() => {
      document.getElementById(`settings-tab-${nextKey}`)?.focus()
    })
  }

  if (isLoading) {
    return (
      <PageTransition>
        <PageHeader title="Settings" description="Configure your ISP billing system" />
        <CardSkeleton count={3} />
      </PageTransition>
    )
  }

  return (
    <PageTransition>
      <PageHeader
        title="Settings"
        description="Configure organization details, payments, messaging, and provisioning."
      />

      <div
        role="tablist"
        aria-label="Settings sections"
        className="mb-6 flex gap-1 overflow-x-auto border-b scrollbar-thin"
      >
        {tabs.map((tab, index) => {
          const Icon = tab.icon
          const selected = activeTab === tab.key
          return (
            <button
              key={tab.key}
              id={`settings-tab-${tab.key}`}
              role="tab"
              type="button"
              aria-selected={selected}
              aria-controls={`settings-panel-${tab.key}`}
              tabIndex={selected ? 0 : -1}
              onClick={() => setActiveTab(tab.key)}
              onKeyDown={(event) => handleTabKeyDown(event, index)}
              className={cn(
                "inline-flex items-center gap-2 whitespace-nowrap border-b-2 px-3 py-2.5 text-sm font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
                selected
                  ? "border-primary text-primary"
                  : "border-transparent text-muted-foreground hover:border-muted-foreground/30 hover:text-foreground",
              )}
            >
              <Icon className="h-4 w-4" aria-hidden="true" />
              {tab.label}
            </button>
          )
        })}
      </div>

      <div
        role="tabpanel"
        id={`settings-panel-${activeTab}`}
        aria-labelledby={`settings-tab-${activeTab}`}
        tabIndex={0}
        className="focus-visible:outline-none"
      >
        {activeTab === "general" && (
          <GeneralSettingsTab
            form={orgForm}
            setForm={setOrgForm}
            onSave={handleSaveOrg}
            isSaving={savingTab === "general"}
            status={saveStatuses.general ?? null}
          />
        )}
        {activeTab === "billing" && (
          <BillingSettingsTab
            form={billingForm}
            setForm={setBillingForm}
            onSave={handleSaveBilling}
            isSaving={savingTab === "billing"}
            status={saveStatuses.billing ?? null}
          />
        )}
        {activeTab === "mpesa" && (
          <MpesaSettingsTab
            form={mpesaForm}
            setForm={setMpesaForm}
            onSave={handleSaveMpesa}
            isSaving={savingTab === "mpesa"}
            status={saveStatuses.mpesa ?? null}
          />
        )}
        {activeTab === "sms" && (
          <SmsSettingsTab
            form={smsForm}
            setForm={setSmsForm}
            testForm={smsTestForm}
            setTestForm={setSmsTestForm}
            testResult={smsTestResult}
            onSave={handleSaveSms}
            onTest={handleTestSms}
            isSaving={savingTab === "sms"}
            isTesting={smsTestMutation.isPending}
            status={saveStatuses.sms ?? null}
          />
        )}
        {activeTab === "provisioning" && (
          <ProvisioningSettingsTab
            form={provisioningForm}
            setForm={setProvisioningForm}
            onSave={handleSaveProvisioning}
            isSaving={savingTab === "provisioning"}
            status={saveStatuses.provisioning ?? null}
          />
        )}
        {activeTab === "hotspot" && (
          <HotspotSettingsTab
            plans={hotspotPlans}
            setPlans={setHotspotPlans}
            routerId={hotspotRouterId}
            setRouterId={setHotspotRouterId}
            routers={routers ?? []}
            routersLoading={routersLoading}
            routersError={routersError}
            onRetryRouters={() => void refetchRouters()}
            onSave={handleSaveHotspot}
            isSaving={savingTab === "hotspot"}
            status={saveStatuses.hotspot ?? null}
          />
        )}
        {activeTab === "notifications" && (
          <NotificationsSettingsTab
            emailForm={emailForm}
            setEmailForm={setEmailForm}
            whatsappForm={whatsappForm}
            setWhatsappForm={setWhatsappForm}
            onSave={handleSaveNotifications}
            onTestEmail={handleTestEmail}
            isSaving={savingTab === "notifications"}
            status={saveStatuses.notifications ?? null}
          />
        )}
      </div>
    </PageTransition>
  )
}

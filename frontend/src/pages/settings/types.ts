export type TabKey =
  | "general"
  | "billing"
  | "mpesa"
  | "sms"
  | "provisioning"
  | "hotspot"
  | "notifications"

export interface SaveStatus {
  type: "success" | "error"
  message: string
}

export interface OrgForm {
  name: string
  address: string
  phone: string
  email: string
  kra_pin: string
}

export interface MpesaForm {
  environment: string
  consumer_key: string
  consumer_secret: string
  passkey: string
  shortcode: string
  initiator_name: string
  security_credential: string
  callback_url: string
}

export interface EmailForm {
  smtp_host: string
  smtp_port: string
  smtp_user: string
  smtp_password: string
  from_address: string
}

export interface WhatsappForm {
  enabled: boolean
  api_url: string
  api_key: string
}

export interface ProvisioningForm {
  backend: string
  routeros_host: string
  routeros_port: string
  routeros_username: string
  routeros_password: string
  radius_db_url: string
  auto_provision: boolean
  auto_sync_status: boolean
}

export interface HotspotPlanForm {
  id: string
  name: string
  description: string
  price: string
  validity: string
  customMinutes: string
  dataLimitMb: string
  prefix: string
}

export interface HotspotPlanConfig {
  id: string
  name: string
  description: string | null
  price: number
  data_limit_mb: number | null
  time_limit_minutes: number
  prefix: string | null
}

export interface BillingForm {
  vat_rate: string
  invoice_due_days: string
  suspension_overdue_days: string
  auto_send_invoice: string
  currency: string
  timezone: string
}

export interface SmsForm {
  enabled: boolean
  provider: string
  sender_id: string
  generic_http: {
    url: string
    method: string
    headers: string
    body_template: string
    success_status_codes: string
    success_contains: string
  }
  africastalking: {
    username: string
    api_key: string
  }
  twilio: {
    account_sid: string
    auth_token: string
    from_number: string
  }
}

export const defaultOrg: OrgForm = {
  name: "",
  address: "",
  phone: "",
  email: "",
  kra_pin: "",
}

export const defaultMpesa: MpesaForm = {
  environment: "sandbox",
  consumer_key: "",
  consumer_secret: "",
  passkey: "",
  shortcode: "",
  initiator_name: "",
  security_credential: "",
  callback_url: "",
}

export const defaultEmail: EmailForm = {
  smtp_host: "",
  smtp_port: "587",
  smtp_user: "",
  smtp_password: "",
  from_address: "",
}

export const defaultWhatsapp: WhatsappForm = {
  enabled: false,
  api_url: "",
  api_key: "",
}

export const defaultProvisioning: ProvisioningForm = {
  backend: "mock",
  routeros_host: "",
  routeros_port: "8728",
  routeros_username: "",
  routeros_password: "",
  radius_db_url: "",
  auto_provision: false,
  auto_sync_status: false,
}

export const defaultBilling: BillingForm = {
  vat_rate: "16",
  invoice_due_days: "30",
  suspension_overdue_days: "60",
  auto_send_invoice: "No",
  currency: "KES",
  timezone: "Africa/Nairobi",
}

export const defaultSms: SmsForm = {
  enabled: false,
  provider: "generic_http",
  sender_id: "",
  generic_http: {
    url: "",
    method: "POST",
    headers: "",
    body_template: '{"to": "{phone}", "message": "{message}", "sender": "{sender_id}"}',
    success_status_codes: "",
    success_contains: "",
  },
  africastalking: { username: "", api_key: "" },
  twilio: { account_sid: "", auth_token: "", from_number: "" },
}

export const hotspotValidityOptions = [
  { value: "60", label: "1 hour" },
  { value: "180", label: "3 hours" },
  { value: "1440", label: "1 day" },
  { value: "10080", label: "1 week" },
  { value: "custom", label: "Custom minutes" },
]

const hotspotValidityPresets = ["60", "180", "1440", "10080"]

export function makeHotspotPlan(): HotspotPlanForm {
  return {
    id: "",
    name: "",
    description: "",
    price: "",
    validity: "60",
    customMinutes: "",
    dataLimitMb: "",
    prefix: "",
  }
}

export function getKenyanHotspotPlans(): HotspotPlanForm[] {
  return [
    {
      id: "1h",
      name: "1 Hour",
      description: "1 hour of internet access",
      price: "20",
      validity: "60",
      customMinutes: "",
      dataLimitMb: "",
      prefix: "",
    },
    {
      id: "3h",
      name: "3 Hours",
      description: "3 hours of internet access",
      price: "50",
      validity: "180",
      customMinutes: "",
      dataLimitMb: "",
      prefix: "",
    },
    {
      id: "1d",
      name: "1 Day",
      description: "1 day of internet access",
      price: "100",
      validity: "1440",
      customMinutes: "",
      dataLimitMb: "",
      prefix: "",
    },
    {
      id: "7d",
      name: "1 Week",
      description: "1 week of internet access",
      price: "300",
      validity: "10080",
      customMinutes: "",
      dataLimitMb: "",
      prefix: "",
    },
  ]
}

function validityFromMinutes(minutes: unknown): Pick<HotspotPlanForm, "validity" | "customMinutes"> {
  if (minutes === null || minutes === undefined || minutes === "") {
    return { validity: "custom", customMinutes: "" }
  }
  const value = String(Number(minutes))
  if (hotspotValidityPresets.includes(value)) {
    return { validity: value, customMinutes: "" }
  }
  return { validity: "custom", customMinutes: value }
}

export function parseHotspotPlans(plans: unknown): HotspotPlanForm[] {
  if (!Array.isArray(plans)) return []
  return plans
    .filter((plan): plan is Record<string, any> => Boolean(plan) && typeof plan === "object")
    .map((plan) => ({
      id: plan.id == null ? "" : String(plan.id),
      name: String(plan.name ?? plan.plan_name ?? ""),
      description: String(plan.description ?? ""),
      price: plan.price == null ? "" : String(plan.price),
      ...validityFromMinutes(plan.time_limit_minutes),
      dataLimitMb: plan.data_limit_mb == null ? "" : String(plan.data_limit_mb),
      prefix: plan.prefix == null ? "" : String(plan.prefix),
    }))
}

function slugifyName(name: string): string {
  const slug = name
    .toLowerCase()
    .trim()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-+|-+$/g, "")
  return slug || "plan"
}

export function buildHotspotPlans(forms: HotspotPlanForm[]): HotspotPlanConfig[] {
  const usedIds = new Set<string>()
  return forms.map((form) => {
    const baseId = form.id.trim() || slugifyName(form.name)
    let id = baseId
    let suffix = 2
    while (usedIds.has(id)) {
      id = `${baseId}-${suffix}`
      suffix += 1
    }
    usedIds.add(id)

    const minutes =
      form.validity === "custom" ? Number(form.customMinutes) : Number(form.validity)
    const dataRaw = form.dataLimitMb.trim()
    const dataCap = dataRaw === "" ? null : Math.round(Number(dataRaw))
    const prefix = form.prefix.trim()

    return {
      id,
      name: form.name.trim(),
      description: form.description.trim() || null,
      price: Number(form.price),
      data_limit_mb: dataCap === null || !Number.isFinite(dataCap) ? null : dataCap,
      time_limit_minutes: Math.round(minutes),
      prefix: prefix || null,
    }
  })
}

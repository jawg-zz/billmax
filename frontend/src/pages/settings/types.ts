export type TabKey =
  | "general"
  | "billing"
  | "mpesa"
  | "sms"
  | "provisioning"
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

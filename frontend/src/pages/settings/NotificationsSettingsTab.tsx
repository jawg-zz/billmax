import type { Dispatch, SetStateAction } from "react"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { FormField } from "@/components/ui/FormField"
import { FormGrid, SaveBar, SettingsGroup, SettingsSection } from "./SettingsSection"
import type { EmailForm, SaveStatus, WhatsappForm } from "./types"

interface NotificationsSettingsTabProps {
  emailForm: EmailForm
  setEmailForm: Dispatch<SetStateAction<EmailForm>>
  whatsappForm: WhatsappForm
  setWhatsappForm: Dispatch<SetStateAction<WhatsappForm>>
  onSave: () => void
  onTestEmail: () => void
  isSaving: boolean
  status: SaveStatus | null
}

export function NotificationsSettingsTab({
  emailForm,
  setEmailForm,
  whatsappForm,
  setWhatsappForm,
  onSave,
  onTestEmail,
  isSaving,
  status,
}: NotificationsSettingsTabProps) {
  return (
    <SettingsSection
      title="Notifications"
      description="Delivery channels used for invoices, reminders, and customer messages."
    >
      <SettingsGroup
        title="Email (SMTP)"
        description="Outgoing mail server used to send invoices and receipts."
      >
        <FormGrid>
          <FormField label="SMTP host">
            <Input
              value={emailForm.smtp_host}
              onChange={(e) => setEmailForm((f) => ({ ...f, smtp_host: e.target.value }))}
              placeholder="smtp.gmail.com"
            />
          </FormField>
          <FormField label="SMTP port">
            <Input
              type="number"
              value={emailForm.smtp_port}
              onChange={(e) => setEmailForm((f) => ({ ...f, smtp_port: e.target.value }))}
              placeholder="587"
            />
          </FormField>
          <FormField label="SMTP user">
            <Input
              value={emailForm.smtp_user}
              onChange={(e) => setEmailForm((f) => ({ ...f, smtp_user: e.target.value }))}
              placeholder="user@example.com"
            />
          </FormField>
          <FormField label="SMTP password">
            <Input
              type="password"
              autoComplete="off"
              value={emailForm.smtp_password}
              onChange={(e) =>
                setEmailForm((f) => ({ ...f, smtp_password: e.target.value }))
              }
            />
          </FormField>
          <FormField label="From address" className="sm:col-span-2">
            <Input
              type="email"
              value={emailForm.from_address}
              onChange={(e) =>
                setEmailForm((f) => ({ ...f, from_address: e.target.value }))
              }
              placeholder="billing@myisp.co.ke"
            />
          </FormField>
        </FormGrid>
        <Button variant="outline" onClick={onTestEmail}>
          Test email
        </Button>
      </SettingsGroup>

      <SettingsGroup
        title="WhatsApp"
        description="Optional WhatsApp gateway for customer notifications."
      >
        <FormGrid>
          <FormField label="Enable WhatsApp" className="sm:col-span-2">
            <label className="flex items-center gap-2 text-sm">
              <input
                type="checkbox"
                checked={whatsappForm.enabled}
                onChange={(e) =>
                  setWhatsappForm((f) => ({ ...f, enabled: e.target.checked }))
                }
                className="h-4 w-4 rounded border-input"
              />
              <span>{whatsappForm.enabled ? "Enabled" : "Disabled"}</span>
            </label>
          </FormField>
          <FormField label="API URL" className="sm:col-span-2">
            <Input
              type="url"
              value={whatsappForm.api_url}
              onChange={(e) =>
                setWhatsappForm((f) => ({ ...f, api_url: e.target.value }))
              }
              placeholder="https://graph.facebook.com/v19.0/..."
            />
          </FormField>
          <FormField label="API key" className="sm:col-span-2">
            <Input
              type="password"
              autoComplete="off"
              value={whatsappForm.api_key}
              onChange={(e) =>
                setWhatsappForm((f) => ({ ...f, api_key: e.target.value }))
              }
            />
          </FormField>
        </FormGrid>
      </SettingsGroup>

      <SaveBar onSave={onSave} isSaving={isSaving} status={status} label="Save notifications" />
    </SettingsSection>
  )
}

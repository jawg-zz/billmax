import type { Dispatch, SetStateAction } from "react"
import { Input } from "@/components/ui/input"
import { FormField } from "@/components/ui/FormField"
import { Select } from "@/components/ui/select"
import { FormGrid, SaveBar, SettingsGroup, SettingsSection } from "./SettingsSection"
import type { BillingForm, SaveStatus } from "./types"

interface BillingSettingsTabProps {
  form: BillingForm
  setForm: Dispatch<SetStateAction<BillingForm>>
  onSave: () => void
  isSaving: boolean
  status: SaveStatus | null
}

export function BillingSettingsTab({
  form,
  setForm,
  onSave,
  isSaving,
  status,
}: BillingSettingsTabProps) {
  return (
    <SettingsSection
      title="Billing & tax"
      description="Set VAT, currency, and the invoice and suspension rules used across billing."
    >
      <SettingsGroup
        title="Tax & currency"
        description="Applied to new invoices and money values throughout the system."
      >
        <FormGrid>
          <FormField label="VAT rate (%)">
            <Input
              type="number"
              value={form.vat_rate}
              onChange={(e) => setForm((f) => ({ ...f, vat_rate: e.target.value }))}
              placeholder="16"
            />
          </FormField>
          <FormField label="Currency">
            <Input
              value={form.currency}
              onChange={(e) => setForm((f) => ({ ...f, currency: e.target.value }))}
              placeholder="KES"
            />
          </FormField>
          <FormField label="Timezone" className="sm:col-span-2">
            <Input
              value={form.timezone}
              onChange={(e) => setForm((f) => ({ ...f, timezone: e.target.value }))}
              placeholder="Africa/Nairobi"
            />
          </FormField>
        </FormGrid>
      </SettingsGroup>

      <SettingsGroup
        title="Invoicing"
        description="Control payment terms and what happens when an invoice stays unpaid."
      >
        <FormGrid>
          <FormField label="Invoice due days">
            <Input
              type="number"
              value={form.invoice_due_days}
              onChange={(e) => setForm((f) => ({ ...f, invoice_due_days: e.target.value }))}
              placeholder="30"
            />
          </FormField>
          <FormField label="Suspension overdue days">
            <Input
              type="number"
              value={form.suspension_overdue_days}
              onChange={(e) =>
                setForm((f) => ({ ...f, suspension_overdue_days: e.target.value }))
              }
              placeholder="60"
            />
          </FormField>
          <FormField label="Auto-send invoice email" className="sm:col-span-2">
            <Select
              value={form.auto_send_invoice}
              onChange={(e) => setForm((f) => ({ ...f, auto_send_invoice: e.target.value }))}
              options={[
                { value: "Yes", label: "Yes" },
                { value: "No", label: "No" },
              ]}
            />
          </FormField>
        </FormGrid>
      </SettingsGroup>

      <SaveBar onSave={onSave} isSaving={isSaving} status={status} />
    </SettingsSection>
  )
}

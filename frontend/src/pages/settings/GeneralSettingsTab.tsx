import type { Dispatch, SetStateAction } from "react"
import { Input } from "@/components/ui/input"
import { FormField } from "@/components/ui/FormField"
import { FormGrid, SaveBar, SettingsSection } from "./SettingsSection"
import type { OrgForm, SaveStatus } from "./types"

interface GeneralSettingsTabProps {
  form: OrgForm
  setForm: Dispatch<SetStateAction<OrgForm>>
  onSave: () => void
  isSaving: boolean
  status: SaveStatus | null
}

export function GeneralSettingsTab({
  form,
  setForm,
  onSave,
  isSaving,
  status,
}: GeneralSettingsTabProps) {
  return (
    <SettingsSection
      title="Organization"
      description="Business details shown on invoices, receipts, and customer messages."
    >
      <FormGrid>
        <FormField label="Organization name" className="sm:col-span-2">
          <Input
            value={form.name}
            onChange={(e) => setForm((f) => ({ ...f, name: e.target.value }))}
            placeholder="My ISP Ltd"
          />
        </FormField>
        <FormField label="Address" className="sm:col-span-2">
          <Input
            value={form.address}
            onChange={(e) => setForm((f) => ({ ...f, address: e.target.value }))}
            placeholder="123 Kenyatta Ave, Nairobi"
          />
        </FormField>
        <FormField label="Phone">
          <Input
            type="tel"
            value={form.phone}
            onChange={(e) => setForm((f) => ({ ...f, phone: e.target.value }))}
            placeholder="+254 700 000 000"
          />
        </FormField>
        <FormField label="Email">
          <Input
            type="email"
            value={form.email}
            onChange={(e) => setForm((f) => ({ ...f, email: e.target.value }))}
            placeholder="info@myisp.co.ke"
          />
        </FormField>
        <FormField
          label="KRA PIN"
          className="sm:col-span-2"
        >
          <Input
            value={form.kra_pin}
            onChange={(e) => setForm((f) => ({ ...f, kra_pin: e.target.value }))}
            placeholder="P051234567Z"
          />
        </FormField>
      </FormGrid>
      <SaveBar onSave={onSave} isSaving={isSaving} status={status} label="Save organization" />
    </SettingsSection>
  )
}

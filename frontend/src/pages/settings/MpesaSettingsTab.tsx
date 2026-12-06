import type { Dispatch, SetStateAction } from "react"
import { Input } from "@/components/ui/input"
import { FormField } from "@/components/ui/FormField"
import { Select } from "@/components/ui/select"
import { FormGrid, SaveBar, SettingsGroup, SettingsSection } from "./SettingsSection"
import type { MpesaForm, SaveStatus } from "./types"

interface MpesaSettingsTabProps {
  form: MpesaForm
  setForm: Dispatch<SetStateAction<MpesaForm>>
  onSave: () => void
  isSaving: boolean
  status: SaveStatus | null
}

export function MpesaSettingsTab({
  form,
  setForm,
  onSave,
  isSaving,
  status,
}: MpesaSettingsTabProps) {
  return (
    <SettingsSection
      title="M-Pesa (Daraja)"
      description="Safaricom Daraja credentials used for STK push and payment callbacks."
    >
      <SettingsGroup
        title="Environment"
        description="Use sandbox for testing and production for live payments."
      >
        <FormGrid>
          <FormField label="Environment">
            <Select
              value={form.environment}
              onChange={(e) => setForm((f) => ({ ...f, environment: e.target.value }))}
              options={[
                { value: "sandbox", label: "Sandbox" },
                { value: "production", label: "Production" },
              ]}
            />
          </FormField>
          <FormField label="Shortcode">
            <Input
              value={form.shortcode}
              onChange={(e) => setForm((f) => ({ ...f, shortcode: e.target.value }))}
              placeholder="174379"
            />
          </FormField>
        </FormGrid>
      </SettingsGroup>

      <SettingsGroup
        title="API credentials"
        description="Keys and passkey from the Daraja developer portal."
      >
        <FormGrid>
          <FormField label="Consumer key">
            <Input
              type="password"
              autoComplete="off"
              value={form.consumer_key}
              onChange={(e) => setForm((f) => ({ ...f, consumer_key: e.target.value }))}
            />
          </FormField>
          <FormField label="Consumer secret">
            <Input
              type="password"
              autoComplete="off"
              value={form.consumer_secret}
              onChange={(e) => setForm((f) => ({ ...f, consumer_secret: e.target.value }))}
            />
          </FormField>
          <FormField label="Passkey">
            <Input
              type="password"
              autoComplete="off"
              value={form.passkey}
              onChange={(e) => setForm((f) => ({ ...f, passkey: e.target.value }))}
            />
          </FormField>
        </FormGrid>
      </SettingsGroup>

      <SettingsGroup
        title="Callback & initiator"
        description="Where Daraja sends payment results and the initiator used for reversals."
      >
        <FormGrid>
          <FormField label="Initiator name">
            <Input
              value={form.initiator_name}
              onChange={(e) => setForm((f) => ({ ...f, initiator_name: e.target.value }))}
            />
          </FormField>
          <FormField label="Security credential">
            <Input
              type="password"
              autoComplete="off"
              value={form.security_credential}
              onChange={(e) =>
                setForm((f) => ({ ...f, security_credential: e.target.value }))
              }
            />
          </FormField>
          <FormField label="Callback URL" className="sm:col-span-2">
            <Input
              type="url"
              value={form.callback_url}
              onChange={(e) => setForm((f) => ({ ...f, callback_url: e.target.value }))}
              placeholder="https://yourdomain.com/api/v1/mpesa/callback"
            />
          </FormField>
        </FormGrid>
      </SettingsGroup>

      <SaveBar onSave={onSave} isSaving={isSaving} status={status} />
    </SettingsSection>
  )
}

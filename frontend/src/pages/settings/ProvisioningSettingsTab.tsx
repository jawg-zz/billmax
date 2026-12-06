import type { Dispatch, SetStateAction } from "react"
import { Input } from "@/components/ui/input"
import { FormField } from "@/components/ui/FormField"
import { Select } from "@/components/ui/select"
import { FormGrid, SaveBar, SettingsGroup, SettingsSection } from "./SettingsSection"
import type { ProvisioningForm, SaveStatus } from "./types"

interface ToggleRowProps {
  label: string
  description: string
  checked: boolean
  onChange: (checked: boolean) => void
}

function ToggleRow({ label, description, checked, onChange }: ToggleRowProps) {
  return (
    <label className="flex cursor-pointer items-start gap-3 rounded-lg border border-input p-3">
      <input
        type="checkbox"
        className="mt-0.5 h-4 w-4 accent-primary"
        checked={checked}
        onChange={(e) => onChange(e.target.checked)}
      />
      <span className="min-w-0 flex-1">
        <span className="block text-sm font-medium">{label}</span>
        <span className="block text-xs text-muted-foreground">{description}</span>
      </span>
    </label>
  )
}

interface ProvisioningSettingsTabProps {
  form: ProvisioningForm
  setForm: Dispatch<SetStateAction<ProvisioningForm>>
  onSave: () => void
  isSaving: boolean
  status: SaveStatus | null
}

export function ProvisioningSettingsTab({
  form,
  setForm,
  onSave,
  isSaving,
  status,
}: ProvisioningSettingsTabProps) {
  return (
    <SettingsSection
      title="Provisioning"
      description="Defaults used when creating and updating network access for subscriptions."
    >
      <SettingsGroup
        title="Backend"
        description="Choose whether to provision through RouterOS, RADIUS, both, or mock mode."
      >
        <FormGrid>
          <FormField label="Backend" className="sm:col-span-2">
            <Select
              value={form.backend}
              onChange={(e) => setForm((f) => ({ ...f, backend: e.target.value }))}
              options={[
                { value: "mock", label: "Mock" },
                { value: "routeros", label: "RouterOS" },
                { value: "freeradius", label: "FreeRADIUS" },
                { value: "both", label: "Both" },
              ]}
            />
          </FormField>
        </FormGrid>
      </SettingsGroup>

      <SettingsGroup
        title="RouterOS defaults"
        description="Connection details for MikroTik routers managed by BillMax."
      >
        <FormGrid>
          <FormField label="RouterOS host">
            <Input
              value={form.routeros_host}
              onChange={(e) => setForm((f) => ({ ...f, routeros_host: e.target.value }))}
              placeholder="192.168.88.1"
            />
          </FormField>
          <FormField label="RouterOS port">
            <Input
              type="number"
              value={form.routeros_port}
              onChange={(e) => setForm((f) => ({ ...f, routeros_port: e.target.value }))}
              placeholder="8728"
            />
          </FormField>
          <FormField label="RouterOS username">
            <Input
              value={form.routeros_username}
              onChange={(e) =>
                setForm((f) => ({ ...f, routeros_username: e.target.value }))
              }
              placeholder="admin"
            />
          </FormField>
          <FormField label="RouterOS password">
            <Input
              type="password"
              autoComplete="off"
              value={form.routeros_password}
              onChange={(e) =>
                setForm((f) => ({ ...f, routeros_password: e.target.value }))
              }
            />
          </FormField>
        </FormGrid>
      </SettingsGroup>

      <SettingsGroup
        title="RADIUS"
        description="Database connection used by FreeRADIUS provisioning."
      >
        <FormGrid>
          <FormField label="RADIUS database URL" className="sm:col-span-2">
            <Input
              value={form.radius_db_url}
              onChange={(e) => setForm((f) => ({ ...f, radius_db_url: e.target.value }))}
              placeholder="mysql://user:pass@localhost:3306/radius"
            />
          </FormField>
        </FormGrid>
      </SettingsGroup>

      <SettingsGroup
        title="Automation"
        description="Control what BillMax does automatically when subscriptions change."
      >
        <div className="grid gap-3">
          <ToggleRow
            label="Auto-provision new subscriptions"
            description="Create the network access entry on the router when a subscription is created."
            checked={form.auto_provision}
            onChange={(checked) => setForm((f) => ({ ...f, auto_provision: checked }))}
          />
          <ToggleRow
            label="Auto-sync suspend/restore"
            description="Suspend or restore network access automatically when a subscription is suspended or restored."
            checked={form.auto_sync_status}
            onChange={(checked) => setForm((f) => ({ ...f, auto_sync_status: checked }))}
          />
        </div>
      </SettingsGroup>

      <SaveBar onSave={onSave} isSaving={isSaving} status={status} />
    </SettingsSection>
  )
}

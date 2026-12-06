import type { Dispatch, SetStateAction } from "react"
import { AlertCircle, Plus, RefreshCw, RotateCcw, Trash2, Wifi } from "lucide-react"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { FormField } from "@/components/ui/FormField"
import { Select } from "@/components/ui/select"
import type { Router } from "@/services/routers"
import { SaveBar, SettingsSection } from "./SettingsSection"
import {
  getKenyanHotspotPlans,
  hotspotValidityOptions,
  makeHotspotPlan,
  type HotspotPlanForm,
  type SaveStatus,
} from "./types"

interface HotspotSettingsTabProps {
  plans: HotspotPlanForm[]
  setPlans: Dispatch<SetStateAction<HotspotPlanForm[]>>
  routerId: string
  setRouterId: (value: string) => void
  routers: Router[]
  routersLoading: boolean
  routersError: boolean
  onRetryRouters: () => void
  onSave: () => void
  isSaving: boolean
  status: SaveStatus | null
}

interface PlanErrors {
  name?: string
  price?: string
  validity?: string
}

function planErrors(plan: HotspotPlanForm): PlanErrors {
  const errors: PlanErrors = {}

  if (!plan.name.trim()) {
    errors.name = "Name is required"
  }

  const price = Number(plan.price)
  if (!plan.price.trim() || !Number.isFinite(price) || price <= 0) {
    errors.price = "Enter a price greater than 0"
  }

  const minutes =
    plan.validity === "custom" ? Number(plan.customMinutes) : Number(plan.validity)
  if (
    (plan.validity === "custom" && !plan.customMinutes.trim()) ||
    !Number.isFinite(minutes) ||
    minutes <= 0
  ) {
    errors.validity = "Choose a valid duration"
  }

  return errors
}

export function HotspotSettingsTab({
  plans,
  setPlans,
  routerId,
  setRouterId,
  routers,
  routersLoading,
  routersError,
  onRetryRouters,
  onSave,
  isSaving,
  status,
}: HotspotSettingsTabProps) {
  const errors = plans.map(planErrors)
  const hasErrors = errors.some((planError) => Object.keys(planError).length > 0)

  const activeRouters = routers.filter((router) => router.is_active)
  const routerOptions = activeRouters.map((router) => ({
    value: router.id,
    label: router.location ? `${router.name} · ${router.location}` : router.name,
  }))
  if (routerId && !routerOptions.some((option) => option.value === routerId)) {
    routerOptions.push({ value: routerId, label: "Selected router (inactive)" })
  }

  const updatePlan = (index: number, patch: Partial<HotspotPlanForm>) =>
    setPlans((current) =>
      current.map((plan, planIndex) =>
        planIndex === index ? { ...plan, ...patch } : plan,
      ),
    )

  const removePlan = (index: number) =>
    setPlans((current) => current.filter((_, planIndex) => planIndex !== index))

  const addPlan = () => setPlans((current) => [...current, makeHotspotPlan()])
  const loadDefaults = () => setPlans(getKenyanHotspotPlans())

  return (
    <SettingsSection
      title="Hotspot settings"
      description="Connect the public hotspot portal to your MikroTik router and manage the voucher packages it offers."
    >
      <div className="space-y-4 rounded-lg border p-4">
        <div className="space-y-1">
          <h4 className="text-sm font-semibold text-foreground">Hotspot router</h4>
          <p className="text-sm text-muted-foreground">
            Customers are authorized automatically on this router after payment or code
            redemption.
          </p>
        </div>

        <FormField label="Router">
          <Select
            value={routerId}
            onChange={(event) => setRouterId(event.target.value)}
            options={routerOptions}
            placeholder={
              routersLoading
                ? "Loading routers…"
                : activeRouters.length === 0
                  ? "No active routers"
                  : "No router (manual code entry)"
            }
            disabled={routersLoading}
          />
        </FormField>

        {routersError && (
          <div className="flex items-center justify-between gap-3 rounded-lg border border-destructive/30 bg-destructive/5 p-3 text-sm">
            <span className="flex items-center gap-2 text-destructive">
              <AlertCircle className="h-4 w-4" aria-hidden="true" />
              Could not load routers.
            </span>
            <Button type="button" variant="outline" size="sm" onClick={onRetryRouters}>
              <RefreshCw className="mr-1.5 h-3.5 w-3.5" aria-hidden="true" />
              Retry
            </Button>
          </div>
        )}

        <div className="space-y-2 rounded-lg bg-muted/60 px-3 py-2 text-xs text-muted-foreground">
          <p>
            Autoconnect needs a MikroTik hotspot router. Point the hotspot portal URL at this
            router and include the device placeholders:
          </p>
          <code className="block break-all rounded bg-background/70 px-2 py-1 font-mono text-2xs">
            /hotspot?mac=$(mac)&amp;ip=$(ip)&amp;link-orig=$(link-orig)
          </code>
        </div>
      </div>

      {plans.length === 0 ? (
        <div className="space-y-4 rounded-lg border border-dashed p-6 text-center">
          <Wifi className="mx-auto h-8 w-8 text-muted-foreground" aria-hidden="true" />
          <div className="space-y-1">
            <p className="text-sm font-medium">No hotspot packages configured</p>
            <p className="text-sm text-muted-foreground">
              The public portal will keep using the built-in Kenyan defaults until you
              save your own packages.
            </p>
          </div>
          <div className="flex flex-wrap justify-center gap-2">
            <Button type="button" variant="outline" onClick={loadDefaults}>
              <RotateCcw className="mr-1.5 h-4 w-4" aria-hidden="true" />
              Load Kenyan defaults
            </Button>
            <Button type="button" onClick={addPlan}>
              <Plus className="mr-1.5 h-4 w-4" aria-hidden="true" />
              Add package
            </Button>
          </div>
        </div>
      ) : (
        <div className="space-y-4">
          {plans.map((plan, index) => {
            const planError = errors[index]
            return (
              <div key={index} className="space-y-4 rounded-lg border p-4">
                <div className="flex items-center justify-between gap-2">
                  <h4 className="text-sm font-semibold text-foreground">
                    Package {index + 1}
                  </h4>
                  <Button
                    type="button"
                    variant="ghost"
                    size="sm"
                    onClick={() => removePlan(index)}
                    aria-label={`Remove package ${index + 1}`}
                  >
                    <Trash2 className="mr-1.5 h-4 w-4" aria-hidden="true" />
                    Remove
                  </Button>
                </div>

                <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
                  <FormField
                    label="Name"
                    required
                    error={planError.name}
                    className="sm:col-span-2"
                  >
                    <Input
                      value={plan.name}
                      onChange={(event) => updatePlan(index, { name: event.target.value })}
                      placeholder="1 Hour"
                    />
                  </FormField>

                  <FormField label="Price (KSh)" required error={planError.price}>
                    <Input
                      type="number"
                      min="0"
                      step="0.01"
                      value={plan.price}
                      onChange={(event) => updatePlan(index, { price: event.target.value })}
                      placeholder="20"
                    />
                  </FormField>

                  <FormField
                    label="Validity"
                    required
                    error={plan.validity === "custom" ? undefined : planError.validity}
                  >
                    <Select
                      value={plan.validity}
                      onChange={(event) =>
                        updatePlan(index, { validity: event.target.value })
                      }
                      options={hotspotValidityOptions}
                    />
                  </FormField>

                  {plan.validity === "custom" && (
                    <FormField label="Custom minutes" required error={planError.validity}>
                      <Input
                        type="number"
                        min="1"
                        value={plan.customMinutes}
                        onChange={(event) =>
                          updatePlan(index, { customMinutes: event.target.value })
                        }
                        placeholder="90"
                      />
                    </FormField>
                  )}

                  <FormField label="Data cap (MB)">
                    <Input
                      type="number"
                      min="1"
                      value={plan.dataLimitMb}
                      onChange={(event) =>
                        updatePlan(index, { dataLimitMb: event.target.value })
                      }
                      placeholder="Unlimited"
                    />
                  </FormField>

                  <FormField label="Code prefix">
                    <Input
                      value={plan.prefix}
                      onChange={(event) => updatePlan(index, { prefix: event.target.value })}
                      placeholder="Optional"
                    />
                  </FormField>
                </div>
              </div>
            )
          })}

          <div className="flex flex-wrap gap-2">
            <Button type="button" variant="outline" onClick={addPlan}>
              <Plus className="mr-1.5 h-4 w-4" aria-hidden="true" />
              Add package
            </Button>
            <Button type="button" variant="outline" onClick={loadDefaults}>
              <RotateCcw className="mr-1.5 h-4 w-4" aria-hidden="true" />
              Load Kenyan defaults
            </Button>
          </div>
        </div>
      )}

      <SaveBar
        onSave={onSave}
        isSaving={isSaving}
        status={status}
        label="Save hotspot settings"
        disabled={hasErrors}
      />
    </SettingsSection>
  )
}

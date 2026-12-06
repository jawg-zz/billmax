import type { Dispatch, SetStateAction } from "react"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { FormField } from "@/components/ui/FormField"
import { Select } from "@/components/ui/select"
import { cn } from "@/lib/utils"
import type { SmsTestResult } from "@/services/settings"
import { FormGrid, SaveBar, SettingsGroup, SettingsSection } from "./SettingsSection"
import type { SaveStatus, SmsForm } from "./types"

interface SmsTestForm {
  to: string
  message: string
}

interface SmsSettingsTabProps {
  form: SmsForm
  setForm: Dispatch<SetStateAction<SmsForm>>
  testForm: SmsTestForm
  setTestForm: Dispatch<SetStateAction<SmsTestForm>>
  testResult: SmsTestResult | null
  onSave: () => void
  onTest: () => void
  isSaving: boolean
  isTesting: boolean
  status: SaveStatus | null
}

const textareaClassName =
  "flex min-h-[80px] w-full rounded-lg border border-input bg-background px-3 py-2 text-sm shadow-sm transition-all duration-150 placeholder:text-muted-foreground/60 hover:border-muted-foreground/30 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-1 focus-visible:border-ring"

export function SmsSettingsTab({
  form,
  setForm,
  testForm,
  setTestForm,
  testResult,
  onSave,
  onTest,
  isSaving,
  isTesting,
  status,
}: SmsSettingsTabProps) {
  return (
    <SettingsSection
      title="SMS gateway"
      description="Configure the provider used for customer notifications and test it before saving live traffic."
    >
      <SettingsGroup>
        <FormGrid>
          <FormField label="Enable SMS" className="sm:col-span-2">
            <label className="flex items-center gap-2 text-sm">
              <input
                type="checkbox"
                checked={form.enabled}
                onChange={(e) => setForm((f) => ({ ...f, enabled: e.target.checked }))}
                className="h-4 w-4 rounded border-input"
              />
              <span>{form.enabled ? "Enabled" : "Disabled"}</span>
            </label>
          </FormField>
          <FormField label="Provider">
            <Select
              value={form.provider}
              onChange={(e) => setForm((f) => ({ ...f, provider: e.target.value }))}
              options={[
                { value: "generic_http", label: "Generic HTTP" },
                { value: "africastalking", label: "Africa's Talking" },
                { value: "twilio", label: "Twilio" },
              ]}
            />
          </FormField>
          <FormField label="Sender ID">
            <Input
              value={form.sender_id}
              onChange={(e) => setForm((f) => ({ ...f, sender_id: e.target.value }))}
              placeholder="BILLMAX"
            />
          </FormField>
        </FormGrid>
      </SettingsGroup>

      {form.provider === "generic_http" && (
        <SettingsGroup
          title="Generic HTTP"
          description="BillMax sends a templated HTTP request; use {phone}, {message}, and {sender_id} placeholders."
        >
          <FormGrid>
            <FormField label="Gateway URL" className="sm:col-span-2">
              <Input
                type="url"
                value={form.generic_http.url}
                onChange={(e) =>
                  setForm((f) => ({
                    ...f,
                    generic_http: { ...f.generic_http, url: e.target.value },
                  }))
                }
                placeholder="https://gateway.example.com/send"
              />
            </FormField>
            <FormField label="HTTP method">
              <Select
                value={form.generic_http.method}
                onChange={(e) =>
                  setForm((f) => ({
                    ...f,
                    generic_http: { ...f.generic_http, method: e.target.value },
                  }))
                }
                options={[
                  { value: "POST", label: "POST" },
                  { value: "GET", label: "GET" },
                  { value: "PUT", label: "PUT" },
                ]}
              />
            </FormField>
            <FormField label="Headers (JSON object)">
              <textarea
                value={form.generic_http.headers}
                onChange={(e) =>
                  setForm((f) => ({
                    ...f,
                    generic_http: { ...f.generic_http, headers: e.target.value },
                  }))
                }
                placeholder={'{"Authorization": "Bearer token"}'}
                className={textareaClassName}
              />
            </FormField>
            <FormField label="Body template" className="sm:col-span-2">
              <textarea
                value={form.generic_http.body_template}
                onChange={(e) =>
                  setForm((f) => ({
                    ...f,
                    generic_http: { ...f.generic_http, body_template: e.target.value },
                  }))
                }
                placeholder={'{"to": "{phone}", "message": "{message}"}'}
                className={textareaClassName}
              />
            </FormField>
            <FormField label="Success status codes">
              <Input
                value={form.generic_http.success_status_codes}
                onChange={(e) =>
                  setForm((f) => ({
                    ...f,
                    generic_http: {
                      ...f.generic_http,
                      success_status_codes: e.target.value,
                    },
                  }))
                }
                placeholder="200, 201"
              />
            </FormField>
            <FormField label="Success contains">
              <Input
                value={form.generic_http.success_contains}
                onChange={(e) =>
                  setForm((f) => ({
                    ...f,
                    generic_http: { ...f.generic_http, success_contains: e.target.value },
                  }))
                }
                placeholder="success"
              />
            </FormField>
          </FormGrid>
        </SettingsGroup>
      )}

      {form.provider === "africastalking" && (
        <SettingsGroup
          title="Africa's Talking"
          description="Credentials from your Africa's Talking dashboard."
        >
          <FormGrid>
            <FormField label="Username">
              <Input
                value={form.africastalking.username}
                onChange={(e) =>
                  setForm((f) => ({
                    ...f,
                    africastalking: { ...f.africastalking, username: e.target.value },
                  }))
                }
              />
            </FormField>
            <FormField label="API key">
              <Input
                type="password"
                autoComplete="off"
                value={form.africastalking.api_key}
                onChange={(e) =>
                  setForm((f) => ({
                    ...f,
                    africastalking: { ...f.africastalking, api_key: e.target.value },
                  }))
                }
              />
            </FormField>
          </FormGrid>
        </SettingsGroup>
      )}

      {form.provider === "twilio" && (
        <SettingsGroup
          title="Twilio"
          description="Credentials from your Twilio console."
        >
          <FormGrid>
            <FormField label="Account SID">
              <Input
                value={form.twilio.account_sid}
                onChange={(e) =>
                  setForm((f) => ({
                    ...f,
                    twilio: { ...f.twilio, account_sid: e.target.value },
                  }))
                }
              />
            </FormField>
            <FormField label="Auth token">
              <Input
                type="password"
                autoComplete="off"
                value={form.twilio.auth_token}
                onChange={(e) =>
                  setForm((f) => ({
                    ...f,
                    twilio: { ...f.twilio, auth_token: e.target.value },
                  }))
                }
              />
            </FormField>
            <FormField label="From number" className="sm:col-span-2">
              <Input
                type="tel"
                value={form.twilio.from_number}
                onChange={(e) =>
                  setForm((f) => ({
                    ...f,
                    twilio: { ...f.twilio, from_number: e.target.value },
                  }))
                }
                placeholder="+15551234567"
              />
            </FormField>
          </FormGrid>
        </SettingsGroup>
      )}

      <SaveBar onSave={onSave} isSaving={isSaving} status={status} label="Save SMS settings" />

      <SettingsGroup
        title="Send test SMS"
        description="Uses the current form values, so you can verify the gateway before saving."
      >
        <FormGrid>
          <FormField label="Phone number">
            <Input
              type="tel"
              value={testForm.to}
              onChange={(e) => setTestForm((f) => ({ ...f, to: e.target.value }))}
              placeholder="+254 700 000 000"
            />
          </FormField>
          <FormField label="Message" className="sm:col-span-2">
            <textarea
              value={testForm.message}
              onChange={(e) => setTestForm((f) => ({ ...f, message: e.target.value }))}
              className={textareaClassName}
            />
          </FormField>
        </FormGrid>
        <div className="flex flex-col gap-3">
          <Button variant="outline" onClick={onTest} disabled={isTesting}>
            {isTesting ? "Sending..." : "Send test SMS"}
          </Button>
          {testResult && (
            <div
              className={cn(
                "rounded-lg border px-3 py-2 text-sm",
                testResult.success
                  ? "border-green-500/40 bg-green-500/10 text-green-700 dark:text-green-400"
                  : "border-destructive/40 bg-destructive/10 text-destructive",
              )}
            >
              <p className="font-medium">{testResult.message}</p>
              {testResult.error && (
                <p className="mt-1 text-xs break-words">{testResult.error}</p>
              )}
            </div>
          )}
        </div>
      </SettingsGroup>
    </SettingsSection>
  )
}

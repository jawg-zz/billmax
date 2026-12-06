import { useEffect, useRef, useState } from "react"
import { useSearchParams } from "react-router-dom"
import { useQuery } from "@tanstack/react-query"
import {
  listHotspotPlans,
  purchaseHotspot,
  getHotspotPurchaseStatus,
  getHotspotVoucherStatus,
  redeemHotspotVoucher,
  connectHotspotDevice,
  type HotspotConnectResponse,
  type HotspotPlan,
  type HotspotVoucher,
} from "@/services/hotspot"
import { Card, CardContent } from "@/components/ui/card"
import { Button } from "@/components/ui/button"
import { cn } from "@/lib/utils"
import {
  Wifi,
  Smartphone,
  Loader2,
  Copy,
  Check,
  CheckCircle2,
  Clock,
  ShieldCheck,
  AlertCircle,
  RefreshCw,
  Ban,
  ArrowRight,
} from "lucide-react"

type Lang = "en" | "sw"

interface PortalCopy {
  tagline: string
  buyTab: string
  redeemTab: string
  choosePackage: string
  enterPhone: string
  payStep: string
  phoneLabel: string
  phonePlaceholder: string
  phoneHint: string
  phoneInvalid: string
  choosePackageFirst: string
  payWithMpesa: string
  paying: string
  waitingPayment: string
  doNotClose: string
  stopWaiting: string
  retry: string
  checkAgain: string
  startOver: string
  success: string
  yourCode: string
  copyCode: string
  copied: string
  planLabel: string
  validityLabel: string
  smsSent: string
  howToConnect: string
  connectSteps: string[]
  enterCodeOnLogin: string
  connectingTitle: string
  connectingBody: string
  onlineTitle: string
  onlineBody: string
  expiresLabel: string
  continueToInternet: string
  codeFallback: string
  buyAnother: string
  redeemTitle: string
  redeemHint: string
  redeemPlaceholder: string
  checkCode: string
  checking: string
  codeRequired: string
  codeNotFound: string
  somethingWrong: string
  connectNow: string
  connecting: string
  connected: string
  statusActive: string
  statusUnused: string
  statusExpired: string
  statusRevoked: string
  statusUsed: string
  timeLeft: string
  noTimeLimit: string
  unlimitedData: string
  stkCancelled: string
  paymentFailed: string
  insufficient: string
  timeoutError: string
  timeoutTitle: string
  timeoutBody: string
  noPlans: string
  plansError: string
  selected: string
  footerNote: string
  day: string
  days: string
  hour: string
  hours: string
  minutes: string
  left: string
}

const COPY: Record<Lang, PortalCopy> = {
  en: {
    tagline: "Fast prepaid WiFi · Pay with M-Pesa",
    buyTab: "Buy WiFi",
    redeemTab: "I have a code",
    choosePackage: "1. Choose a package",
    enterPhone: "2. Enter your phone number",
    payStep: "3. Pay with M-Pesa",
    phoneLabel: "Phone number",
    phonePlaceholder: "+254 7XX XXX XXX",
    phoneHint: "We will send an M-Pesa request to this number.",
    phoneInvalid: "Enter a valid M-Pesa number, e.g. 0712 345 678.",
    choosePackageFirst: "Choose a package first.",
    payWithMpesa: "Pay with M-Pesa",
    paying: "Check your phone and enter your M-Pesa PIN to approve the payment.",
    waitingPayment: "Waiting for M-Pesa confirmation…",
    doNotClose: "Please keep this page open while we confirm your payment.",
    stopWaiting: "Stop waiting",
    retry: "Try again",
    checkAgain: "Check again",
    startOver: "Start over",
    success: "Payment received!",
    yourCode: "Your WiFi code",
    copyCode: "Copy code",
    copied: "Code copied",
    planLabel: "Package",
    validityLabel: "Validity",
    smsSent: "We also sent this code to {phone} by SMS.",
    howToConnect: "How to connect",
    connectSteps: [
      "Connect to the \"BillMax WiFi\" network.",
      "Open any browser — the WiFi page will appear.",
      "Enter your code above and tap Connect.",
    ],
    enterCodeOnLogin: "Enter this code on the WiFi login page.",
    connectingTitle: "Connecting you…",
    connectingBody: "Hang on while we activate your device on the WiFi.",
    onlineTitle: "You're online!",
    onlineBody: "Your device is now connected to the WiFi.",
    expiresLabel: "Expires",
    continueToInternet: "Continue to internet",
    codeFallback: "Your code (keep it as a backup)",
    buyAnother: "Buy another package",
    redeemTitle: "Already have a code?",
    redeemHint: "Enter the code printed on your voucher or sent to you by SMS.",
    redeemPlaceholder: "e.g. WIFI-ABCD2345",
    checkCode: "Check code",
    checking: "Checking…",
    codeRequired: "Enter your code.",
    codeNotFound: "We could not find that code. Check it and try again.",
    somethingWrong: "Something went wrong. Please try again.",
    connectNow: "Connect now",
    connecting: "Connecting…",
    connected: "You are connected. Enjoy your WiFi!",
    statusActive: "Active",
    statusUnused: "Not activated yet",
    statusExpired: "This code has expired",
    statusRevoked: "This code was cancelled",
    statusUsed: "This code has already been used",
    timeLeft: "Time left",
    noTimeLimit: "No time limit",
    unlimitedData: "Unlimited data",
    stkCancelled: "The M-Pesa request was cancelled. You can try again.",
    paymentFailed: "The payment did not go through. Please try again.",
    insufficient: "Your M-Pesa balance is too low. Top up and try again.",
    timeoutError: "M-Pesa did not respond in time. Please try again.",
    timeoutTitle: "Still waiting for M-Pesa",
    timeoutBody: "Your payment may still complete. Check again, or start a new purchase.",
    noPlans: "No packages are available right now. Please try again shortly.",
    plansError: "Could not load packages.",
    selected: "Selected",
    footerNote: "Need help? Ask the staff at the counter.",
    day: "day",
    days: "days",
    hour: "hour",
    hours: "hours",
    minutes: "min",
    left: "left",
  },
  sw: {
    tagline: "WiFi ya haraka · Lipa na M-Pesa",
    buyTab: "Nunua WiFi",
    redeemTab: "Nina code",
    choosePackage: "1. Chagua kifurushi",
    enterPhone: "2. Weka namba yako ya simu",
    payStep: "3. Lipa na M-Pesa",
    phoneLabel: "Namba ya simu",
    phonePlaceholder: "+254 7XX XXX XXX",
    phoneHint: "Tutatuma ombi la M-Pesa kwenye namba hii.",
    phoneInvalid: "Weka namba sahihi ya M-Pesa, mfano 0712 345 678.",
    choosePackageFirst: "Chagua kifurushi kwanza.",
    payWithMpesa: "Lipa na M-Pesa",
    paying: "Angalia simu yako na uweke PIN ya M-Pesa kuthibitisha malipo.",
    waitingPayment: "Tunasubiri uthibitisho wa M-Pesa…",
    doNotClose: "Tafadhali acha ukurasa huu wazi tunapothibitisha malipo.",
    stopWaiting: "Acha kusubiri",
    retry: "Jaribu tena",
    checkAgain: "Angalia tena",
    startOver: "Anza upya",
    success: "Malipo yamepokelewa!",
    yourCode: "Code yako ya WiFi",
    copyCode: "Nakili code",
    copied: "Code imenakiliwa",
    planLabel: "Kifurushi",
    validityLabel: "Muda",
    smsSent: "Pia tumetuma code hii kwa {phone} kwa SMS.",
    howToConnect: "Jinsi ya kuunganisha",
    connectSteps: [
      "Unganisha na mtandao wa \"BillMax WiFi\".",
      "Fungua kivinjari chochote — ukurasa wa WiFi utaonekana.",
      "Weka code yako hapo juu na ugonge Unganisha.",
    ],
    enterCodeOnLogin: "Weka code hii kwenye ukurasa wa kuingia wa WiFi.",
    connectingTitle: "Tunakuunganisha…",
    connectingBody: "Tafadhali subiri tunapowasha kifaa chako kwenye WiFi.",
    onlineTitle: "Umeunganishwa!",
    onlineBody: "Kifaa chako sasa kimeunganishwa na WiFi.",
    expiresLabel: "Inaisha",
    continueToInternet: "Endelea kwenye intaneti",
    codeFallback: "Code yako (ihifadhi kama chelezo)",
    buyAnother: "Nunua kifurushi kingine",
    redeemTitle: "Una code tayari?",
    redeemHint: "Weka code iliyoandikwa kwenye voucher au iliyotumwa kwako kwa SMS.",
    redeemPlaceholder: "mfano WIFI-ABCD2345",
    checkCode: "Angalia code",
    checking: "Inaangalia…",
    codeRequired: "Weka code yako.",
    codeNotFound: "Hatukupata code hiyo. Iangalie na ujaribu tena.",
    somethingWrong: "Kuna hitilafu. Tafadhali jaribu tena.",
    connectNow: "Unganisha sasa",
    connecting: "Inaunganisha…",
    connected: "Umeunganishwa. Furahia WiFi yako!",
    statusActive: "Inatumika",
    statusUnused: "Bado haijawashwa",
    statusExpired: "Code hii imeisha muda",
    statusRevoked: "Code hii ilifutwa",
    statusUsed: "Code hii tayari imetumika",
    timeLeft: "Muda uliobaki",
    noTimeLimit: "Bila kikomo cha muda",
    unlimitedData: "Data bila kikomo",
    stkCancelled: "Ombi la M-Pesa limeghairiwa. Unaweza kujaribu tena.",
    paymentFailed: "Malipo hayakufanikiwa. Tafadhali jaribu tena.",
    insufficient: "Salio lako la M-Pesa ni dogo. Ongeza kisha ujaribu tena.",
    timeoutError: "M-Pesa haikujibu kwa wakati. Tafadhali jaribu tena.",
    timeoutTitle: "Bado tunasubiri M-Pesa",
    timeoutBody: "Malipo yako yanaweza bado kukamilika. Angalia tena, au anza ununuzi mpya.",
    noPlans: "Hakuna vifurushi kwa sasa. Tafadhali jaribu tena baadaye.",
    plansError: "Imeshindikana kupata vifurushi.",
    selected: "Imechaguliwa",
    footerNote: "Unahitaji msaada? Muulize mhudumu kaunta.",
    day: "siku",
    days: "siku",
    hour: "saa",
    hours: "saa",
    minutes: "dakika",
    left: "zimebaki",
  },
}

function normalizePhone(raw: string): string | null {
  let digits = raw.replace(/\D/g, "")
  if (digits.startsWith("254")) digits = digits.slice(3)
  if (digits.startsWith("0")) digits = digits.slice(1)
  return /^[71]\d{8}$/.test(digits) ? `254${digits}` : null
}

function prettyPhone(normalized: string): string {
  if (normalized.startsWith("254") && normalized.length === 12) {
    return `+254 ${normalized.slice(3, 6)} ${normalized.slice(6, 9)} ${normalized.slice(9)}`
  }
  return normalized
}

function formatPrice(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) return "—"
  return value.toLocaleString(undefined, {
    minimumFractionDigits: Number.isInteger(value) ? 0 : 2,
    maximumFractionDigits: 2,
  })
}

function formatDuration(minutes: number | null, copy: PortalCopy): string {
  if (!minutes) return copy.noTimeLimit
  if (minutes >= 1440 && minutes % 1440 === 0) {
    const value = minutes / 1440
    return `${value} ${value === 1 ? copy.day : copy.days}`
  }
  if (minutes >= 60 && minutes % 60 === 0) {
    const value = minutes / 60
    return `${value} ${value === 1 ? copy.hour : copy.hours}`
  }
  return `${minutes} ${copy.minutes}`
}

function planValidity(plan: HotspotPlan, copy: PortalCopy): string {
  return formatDuration(plan.time_limit_minutes, copy)
}

function voucherValidity(voucher: HotspotVoucher, copy: PortalCopy): string {
  return formatDuration(voucher.time_limit_minutes, copy)
}

function timeLeft(voucher: HotspotVoucher, copy: PortalCopy): string | null {
  if (!voucher.expires_at) return null
  const remaining = new Date(voucher.expires_at).getTime() - Date.now()
  if (remaining <= 0) return copy.statusExpired
  const totalMinutes = Math.floor(remaining / 60000)
  const days = Math.floor(totalMinutes / 1440)
  const hours = Math.floor((totalMinutes % 1440) / 60)
  const minutes = totalMinutes % 60
  const parts: string[] = []
  if (days) parts.push(`${days}d`)
  if (hours) parts.push(`${hours}h`)
  if (!days && minutes) parts.push(`${minutes}m`)
  return `${parts.join(" ")} ${copy.left}`
}

function friendlyError(detail: string | undefined, copy: PortalCopy): string {
  if (!detail) return copy.somethingWrong
  const value = detail.toLowerCase()
  if (value.includes("insufficient")) return copy.insufficient
  if (value.includes("cancel")) return copy.stkCancelled
  if (value.includes("expired")) return copy.statusExpired
  if (value.includes("revoked")) return copy.statusRevoked
  if (value.includes("already been used") || value.includes("already used")) return copy.statusUsed
  if (value.includes("not found")) return copy.codeNotFound
  if (value.includes("timeout") || value.includes("timed out")) return copy.timeoutError
  return detail
}

function errorDetail(error: unknown): string | undefined {
  const detail = (error as { response?: { data?: { detail?: string } } })?.response?.data?.detail
  return typeof detail === "string" ? detail : undefined
}

const DEVICE_STORAGE_KEYS = {
  mac: "hotspot_device_mac",
  ip: "hotspot_device_ip",
  linkOrig: "hotspot_device_link_orig",
} as const

function readSessionValue(key: string): string {
  try {
    return sessionStorage.getItem(key)?.trim() ?? ""
  } catch {
    return ""
  }
}

function writeSessionValue(key: string, value: string): void {
  try {
    if (value) sessionStorage.setItem(key, value)
  } catch {
    // Session storage can be unavailable (private mode); params still work in memory.
  }
}

function safeLinkOrig(raw: string): string | null {
  if (!raw) return null
  try {
    const url = new URL(raw, window.location.origin)
    return url.protocol === "http:" || url.protocol === "https:" ? url.toString() : null
  } catch {
    return null
  }
}

function formatExpiry(value: string | null): string | null {
  if (!value) return null
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return null
  return date.toLocaleString(undefined, {
    year: "numeric",
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  })
}

function statusLabel(status: string, copy: PortalCopy): string {
  switch (status) {
    case "active":
      return copy.statusActive
    case "unused":
      return copy.statusUnused
    case "expired":
      return copy.statusExpired
    case "revoked":
      return copy.statusRevoked
    case "used":
      return copy.statusUsed
    default:
      return status
  }
}

type Phase = "idle" | "pending" | "success" | "failed" | "timeout"

export function HotspotPortalPage() {
  const [lang, setLang] = useState<Lang>("en")
  const copy = COPY[lang]
  const [searchParams] = useSearchParams()
  const codeParam = searchParams.get("code")?.trim() ?? ""

  const [device] = useState(() => {
    const mac = searchParams.get("mac")?.trim() || readSessionValue(DEVICE_STORAGE_KEYS.mac)
    const ip = searchParams.get("ip")?.trim() || readSessionValue(DEVICE_STORAGE_KEYS.ip)
    const linkOrig =
      (searchParams.get("link-orig") ?? searchParams.get("link_orig") ?? "").trim() ||
      readSessionValue(DEVICE_STORAGE_KEYS.linkOrig)
    writeSessionValue(DEVICE_STORAGE_KEYS.mac, mac)
    writeSessionValue(DEVICE_STORAGE_KEYS.ip, ip)
    writeSessionValue(DEVICE_STORAGE_KEYS.linkOrig, linkOrig)
    return { mac, ip, linkOrig }
  })

  const [tab, setTab] = useState<"buy" | "redeem">("buy")

  const { data: plansData, isLoading: plansLoading, isError: plansError, refetch: refetchPlans } = useQuery({
    queryKey: ["public-hotspot-plans"],
    queryFn: () => listHotspotPlans(),
    staleTime: 60_000,
    retry: 1,
  })
  const plans = plansData?.plans ?? []
  const currency = plansData?.currency ?? "KES"

  const [selectedPlanId, setSelectedPlanId] = useState<string | null>(null)
  useEffect(() => {
    if (!selectedPlanId && plans.length > 0) setSelectedPlanId(plans[0].id)
  }, [plans, selectedPlanId])
  const selectedPlan = plans.find((plan) => plan.id === selectedPlanId) ?? null

  const [phone, setPhone] = useState("+254")
  const [phase, setPhase] = useState<Phase>("idle")
  const [payError, setPayError] = useState("")
  const [checkoutId, setCheckoutId] = useState<string | null>(null)
  const [purchase, setPurchase] = useState<{ amount: number; planName: string; phone: string } | null>(null)
  const [voucher, setVoucher] = useState<HotspotVoucher | null>(null)
  const [voucherCode, setVoucherCode] = useState<string | null>(null)
  const [smsSent, setSmsSent] = useState(false)
  const [copied, setCopied] = useState(false)
  const [sending, setSending] = useState(false)

  type ConnectPhase = "idle" | "connecting" | "online" | "offline"
  const [connectPhase, setConnectPhase] = useState<ConnectPhase>("idle")
  const [connectResult, setConnectResult] = useState<HotspotConnectResponse | null>(null)
  const [connectResultCode, setConnectResultCode] = useState("")
  const connectRequestRef = useRef("")
  const connectCacheRef = useRef(
    new Map<string, { result: HotspotConnectResponse | null; online: boolean }>(),
  )

  const busy = phase === "pending" || sending

  useEffect(() => {
    if (!checkoutId || phase !== "pending") return
    let cancelled = false
    let timer: ReturnType<typeof setTimeout> | undefined
    let attempts = 0
    const maxAttempts = Math.ceil(120_000 / 2_500)

    const poll = async () => {
      if (cancelled) return
      try {
        const result = await getHotspotPurchaseStatus(checkoutId)
        if (cancelled) return
        if (result.status === "completed") {
          let nextVoucher = result.voucher ?? null
          const code = result.code ?? nextVoucher?.code ?? null
          if (!nextVoucher && code) {
            try {
              nextVoucher = await getHotspotVoucherStatus(code)
            } catch {
              nextVoucher = null
            }
          }
          if (cancelled) return
          setVoucher(nextVoucher)
          setVoucherCode(code)
          setSmsSent(Boolean(result.sms_sent))
          setPhase("success")
          return
        }
        if (result.status === "cancelled") {
          setPayError(copy.stkCancelled)
          setPhase("failed")
          return
        }
        if (result.status === "failed") {
          setPayError(friendlyError(result.message, copy) || copy.paymentFailed)
          setPhase("failed")
          return
        }
      } catch {
        // Network hiccup — keep polling until the timeout.
      }
      attempts += 1
      if (attempts >= maxAttempts) {
        setPhase("timeout")
        return
      }
      timer = setTimeout(poll, 2_500)
    }

    timer = setTimeout(poll, 1_500)
    return () => {
      cancelled = true
      if (timer) clearTimeout(timer)
    }
  }, [checkoutId, phase, copy])

  const resetPurchase = () => {
    setPhase("idle")
    setPayError("")
    setCheckoutId(null)
    setPurchase(null)
    setVoucher(null)
    setVoucherCode(null)
    setSmsSent(false)
    setCopied(false)
    connectRequestRef.current = ""
    setConnectPhase("idle")
    setConnectResult(null)
    setConnectResultCode("")
  }

  const selectPlan = (plan: HotspotPlan) => {
    if (busy) return
    if (phase === "failed" || phase === "timeout") resetPurchase()
    setSelectedPlanId(plan.id)
  }

  const startPurchase = async () => {
    if (!selectedPlan) {
      setPayError(copy.choosePackageFirst)
      return
    }
    const normalized = normalizePhone(phone)
    if (!normalized) {
      setPayError(copy.phoneInvalid)
      return
    }
    setPayError("")
    setCheckoutId(null)
    setVoucher(null)
    setVoucherCode(null)
    setSmsSent(false)
    connectRequestRef.current = ""
    setConnectPhase("idle")
    setConnectResult(null)
    setConnectResultCode("")
    setSending(true)
    setPhase("pending")
    try {
      const result = await purchaseHotspot({ phone: normalized, plan_id: selectedPlan.id })
      if (!result.checkout_request_id) {
        setPayError(result.message || copy.paymentFailed)
        setPhase("failed")
        return
      }
      setPurchase({ amount: result.amount, planName: result.plan_name, phone: normalized })
      setCheckoutId(result.checkout_request_id)
    } catch (error) {
      setPayError(friendlyError(errorDetail(error), copy))
      setPhase("failed")
    } finally {
      setSending(false)
    }
  }

  const copyCode = async (value?: string | null) => {
    const codeToCopy = (value ?? voucherCode ?? "").trim()
    if (!codeToCopy) return
    try {
      await navigator.clipboard.writeText(codeToCopy)
      setCopied(true)
      setTimeout(() => setCopied(false), 2000)
    } catch {
      setCopied(false)
    }
  }

  const successPlanName = voucher?.plan_name ?? purchase?.planName ?? selectedPlan?.name ?? "—"
  const successValidity = voucher ? voucherValidity(voucher, copy) : selectedPlan ? planValidity(selectedPlan, copy) : "—"
  const successPrice = voucher?.price ?? purchase?.amount ?? selectedPlan?.price ?? null
  const successPhone = purchase
    ? prettyPhone(purchase.phone)
    : voucher?.phone
      ? prettyPhone(voucher.phone)
      : ""
  const showSmsNotice = Boolean(successPhone) && (smsSent || Boolean(voucher?.phone))

  // Redeem flow state
  const [redeemCode, setRedeemCode] = useState("")
  const [redeemVoucher, setRedeemVoucher] = useState<HotspotVoucher | null>(null)
  const [redeemError, setRedeemError] = useState("")
  const [redeemNotice, setRedeemNotice] = useState("")
  const [redeemLoading, setRedeemLoading] = useState(false)
  const [activateLoading, setActivateLoading] = useState(false)

  const checkCode = async () => {
    const code = redeemCode.trim().toUpperCase()
    if (!code) {
      setRedeemError(copy.codeRequired)
      setRedeemVoucher(null)
      return
    }
    setRedeemLoading(true)
    setRedeemError("")
    setRedeemNotice("")
    try {
      const result = await getHotspotVoucherStatus(code)
      setRedeemVoucher(result)
      setRedeemCode(result.code)
    } catch (error) {
      setRedeemVoucher(null)
      setRedeemError(friendlyError(errorDetail(error), copy))
    } finally {
      setRedeemLoading(false)
    }
  }

  const activateCode = async () => {
    if (!redeemVoucher) return
    setActivateLoading(true)
    setRedeemError("")
    setRedeemNotice("")
    try {
      const result = await redeemHotspotVoucher(redeemVoucher.code)
      setRedeemVoucher(result)
      setRedeemCode(result.code)
      setRedeemNotice(copy.connected)
    } catch (error) {
      setRedeemError(friendlyError(errorDetail(error), copy))
    } finally {
      setActivateLoading(false)
    }
  }

  const autoRedeemedRef = useRef("")
  useEffect(() => {
    const normalized = codeParam.trim().toUpperCase()
    if (!normalized) return
    setTab("redeem")
    setRedeemCode(normalized)
    if (autoRedeemedRef.current === normalized) return
    autoRedeemedRef.current = normalized

    let cancelled = false
    let completed = false
    const load = async () => {
      setRedeemLoading(true)
      setRedeemError("")
      setRedeemNotice("")
      try {
        const found = await getHotspotVoucherStatus(normalized)
        if (cancelled) return
        setRedeemVoucher(found)
        setRedeemCode(found.code)
        if (found.status !== "unused") {
          completed = true
          return
        }
        try {
          const activated = await redeemHotspotVoucher(found.code)
          if (cancelled) return
          setRedeemVoucher(activated)
          setRedeemCode(activated.code)
          setRedeemNotice(copy.connected)
          completed = true
        } catch (error) {
          if (!cancelled) {
            setRedeemError(friendlyError(errorDetail(error), copy))
            completed = true
          }
        }
      } catch (error) {
        if (!cancelled) {
          setRedeemVoucher(null)
          setRedeemError(friendlyError(errorDetail(error), copy))
          completed = true
        }
      } finally {
        if (!cancelled) setRedeemLoading(false)
      }
    }
    void load()
    return () => {
      cancelled = true
      if (!completed && autoRedeemedRef.current === normalized) {
        autoRedeemedRef.current = ""
      }
    }
  }, [codeParam, copy])

  const buyActiveCode =
    phase === "success" && voucherCode ? voucherCode.trim().toUpperCase() : ""
  const redeemActiveCode = redeemVoucher?.code ? redeemVoucher.code.trim().toUpperCase() : ""
  const activeCode = tab === "buy" ? buyActiveCode : redeemActiveCode

  useEffect(() => {
    if (!activeCode) return
    const cached = connectCacheRef.current.get(activeCode)
    if (cached) {
      setConnectResult(cached.result)
      setConnectResultCode(activeCode)
      setConnectPhase(cached.online ? "online" : "offline")
      return
    }
    if (connectRequestRef.current === activeCode) return
    connectRequestRef.current = activeCode
    const requestedCode = activeCode
    setConnectPhase("connecting")
    setConnectResult(null)
    setConnectResultCode("")

    const apply = (result: HotspotConnectResponse | null, online: boolean) => {
      if (requestedCode !== connectRequestRef.current) return
      connectCacheRef.current.set(requestedCode, { result, online })
      setConnectResult(result)
      setConnectResultCode(requestedCode)
      setConnectPhase(online ? "online" : "offline")
    }

    connectHotspotDevice({
      code: requestedCode,
      ...(device.mac ? { mac: device.mac } : {}),
      ...(device.ip ? { ip: device.ip } : {}),
    })
      .then((result) => apply(result, result.online))
      .catch(() => apply(null, false))
  }, [activeCode, device.mac, device.ip])

  const connectPending = Boolean(activeCode) && connectResultCode !== activeCode
  const connectOnline =
    Boolean(activeCode) && connectResultCode === activeCode && connectPhase === "online"
  const connectOffline =
    Boolean(activeCode) && connectResultCode === activeCode && connectPhase !== "online"

  const onlineVoucher = connectResult?.voucher ?? voucher ?? redeemVoucher ?? null
  const onlinePlanName =
    onlineVoucher?.plan_name ??
    (tab === "buy" ? (purchase?.planName ?? selectedPlan?.name) : null) ??
    "—"
  const onlineExpiryValue = connectResult?.expires_at ?? onlineVoucher?.expires_at ?? null
  const onlineExpiry =
    formatExpiry(onlineExpiryValue) ??
    (onlineVoucher ? voucherValidity(onlineVoucher, copy) : copy.noTimeLimit)
  const onlineCode = (connectResult?.code ?? activeCode).trim()

  const continueToInternet = () => {
    const target = safeLinkOrig(device.linkOrig)
    if (target) {
      window.location.href = target
      return
    }
    const url = new URL(window.location.href)
    url.searchParams.delete("code")
    window.location.replace(url.toString())
  }

  const renderConnectingCard = () => (
    <Card className="border-emerald-200 dark:border-emerald-900">
      <CardContent className="space-y-4 p-6 text-center">
        <div className="mx-auto flex h-14 w-14 items-center justify-center rounded-full bg-emerald-100 dark:bg-emerald-950/50">
          <Loader2 className="h-8 w-8 animate-spin text-emerald-600 dark:text-emerald-400" />
        </div>
        <div className="space-y-1">
          <h2 className="text-xl font-bold">{copy.connectingTitle}</h2>
          <p className="text-sm text-muted-foreground">{copy.connectingBody}</p>
        </div>
        <div className="rounded-xl border border-dashed bg-muted/40 px-3 py-3">
          <p className="text-2xs uppercase tracking-wide text-muted-foreground">{copy.yourCode}</p>
          <p className="mt-1 select-all break-all font-mono text-xl font-bold tracking-[0.15em]">
            {activeCode || "—"}
          </p>
        </div>
      </CardContent>
    </Card>
  )

  const renderOnlineCard = () => (
    <Card className="border-emerald-300 dark:border-emerald-800">
      <CardContent className="space-y-5 p-5 text-center">
        <div className="mx-auto flex h-16 w-16 items-center justify-center rounded-full bg-emerald-100 dark:bg-emerald-950/50">
          <Wifi className="h-9 w-9 text-emerald-600 dark:text-emerald-400" />
        </div>
        <div className="space-y-1">
          <h2 className="text-2xl font-bold">{copy.onlineTitle}</h2>
          <p className="text-sm text-muted-foreground">{copy.onlineBody}</p>
        </div>

        <div className="grid grid-cols-2 gap-2 text-left">
          <div className="rounded-xl bg-muted/60 p-3">
            <p className="text-2xs uppercase tracking-wide text-muted-foreground">
              {copy.planLabel}
            </p>
            <p className="mt-0.5 text-sm font-semibold">{onlinePlanName}</p>
          </div>
          <div className="rounded-xl bg-muted/60 p-3">
            <p className="text-2xs uppercase tracking-wide text-muted-foreground">
              {copy.expiresLabel}
            </p>
            <p className="mt-0.5 text-sm font-semibold">{onlineExpiry}</p>
          </div>
        </div>

        <Button
          size="lg"
          className="w-full bg-emerald-600 text-base font-semibold hover:bg-emerald-700"
          onClick={continueToInternet}
        >
          <ArrowRight className="mr-2 h-4 w-4" /> {copy.continueToInternet}
        </Button>

        <div className="rounded-xl border border-dashed border-muted-foreground/20 bg-muted/40 px-3 py-3">
          <p className="text-2xs uppercase tracking-wide text-muted-foreground">
            {copy.codeFallback}
          </p>
          <p className="mt-1 select-all break-all font-mono text-lg font-bold tracking-[0.15em]">
            {onlineCode || "—"}
          </p>
          <Button variant="ghost" size="sm" className="mt-1" onClick={() => void copyCode(onlineCode)}>
            {copied ? <Check className="mr-1.5 h-3.5 w-3.5" /> : <Copy className="mr-1.5 h-3.5 w-3.5" />}
            {copied ? copy.copied : copy.copyCode}
          </Button>
        </div>
      </CardContent>
    </Card>
  )

  const languageToggle = (
    <div className="flex items-center rounded-full border bg-muted p-0.5 text-xs" role="group" aria-label="Language">
      {(["en", "sw"] as Lang[]).map((option) => (
        <button
          key={option}
          type="button"
          onClick={() => setLang(option)}
          className={cn(
            "rounded-full px-2.5 py-1 font-semibold transition-colors",
            lang === option ? "bg-background text-foreground shadow-sm" : "text-muted-foreground hover:text-foreground",
          )}
          aria-pressed={lang === option}
        >
          {option === "en" ? "EN" : "SW"}
        </button>
      ))}
    </div>
  )

  const renderBuy = () => {
    if (phase === "success" && voucherCode) {
      if (connectOnline) {
        return <div className="space-y-3">{renderOnlineCard()}</div>
      }
      if (connectPending) {
        return <div className="space-y-3">{renderConnectingCard()}</div>
      }
      return (
        <div className="space-y-3">
          <Card className="border-emerald-200 dark:border-emerald-900">
            <CardContent className="space-y-5 p-5 text-center">
              <div className="mx-auto flex h-14 w-14 items-center justify-center rounded-full bg-emerald-100 dark:bg-emerald-950/50">
                <CheckCircle2 className="h-8 w-8 text-emerald-600 dark:text-emerald-400" />
              </div>
              <div className="space-y-1">
                <h2 className="text-xl font-bold">{copy.success}</h2>
                <p className="text-sm text-muted-foreground">{copy.yourCode}</p>
              </div>

              {connectOffline && (
                <p className="rounded-lg bg-blue-50 px-3 py-2 text-sm font-medium text-blue-700 dark:bg-blue-950/40 dark:text-blue-300">
                  {copy.enterCodeOnLogin}
                </p>
              )}

              <div className="rounded-2xl border-2 border-dashed border-emerald-300 bg-emerald-50 px-4 py-6 dark:border-emerald-800 dark:bg-emerald-950/30">
                <p className="select-all break-all font-mono text-3xl font-extrabold tracking-[0.15em] text-emerald-700 dark:text-emerald-300 sm:text-4xl">
                  {voucherCode}
                </p>
              </div>

              <Button size="lg" className="w-full" onClick={() => void copyCode(voucherCode)}>
                {copied ? <Check className="mr-2 h-4 w-4" /> : <Copy className="mr-2 h-4 w-4" />}
                {copied ? copy.copied : copy.copyCode}
              </Button>

              <div className="grid grid-cols-2 gap-2 text-left">
                <div className="rounded-xl bg-muted/60 p-3">
                  <p className="text-2xs uppercase tracking-wide text-muted-foreground">{copy.planLabel}</p>
                  <p className="mt-0.5 text-sm font-semibold">{successPlanName}</p>
                </div>
                <div className="rounded-xl bg-muted/60 p-3">
                  <p className="text-2xs uppercase tracking-wide text-muted-foreground">{copy.validityLabel}</p>
                  <p className="mt-0.5 text-sm font-semibold">{successValidity}</p>
                </div>
                <div className="rounded-xl bg-muted/60 p-3">
                  <p className="text-2xs uppercase tracking-wide text-muted-foreground">{copy.planLabel}</p>
                  <p className="mt-0.5 text-sm font-semibold">
                    {currency === "KES" ? "KSh" : currency} {formatPrice(successPrice)}
                  </p>
                </div>
                <div className="rounded-xl bg-muted/60 p-3">
                  <p className="text-2xs uppercase tracking-wide text-muted-foreground">Data</p>
                  <p className="mt-0.5 text-sm font-semibold">
                    {voucher?.data_limit_mb ? `${voucher.data_limit_mb} MB` : copy.unlimitedData}
                  </p>
                </div>
              </div>

              {showSmsNotice && (
                <p className="rounded-lg bg-blue-50 px-3 py-2 text-xs text-blue-700 dark:bg-blue-950/40 dark:text-blue-300">
                  {copy.smsSent.replace("{phone}", successPhone)}
                </p>
              )}

              <div className="space-y-2 text-left">
                <p className="text-sm font-semibold">{copy.howToConnect}</p>
                <ol className="space-y-2">
                  {copy.connectSteps.map((step, index) => (
                    <li key={step} className="flex gap-2 text-sm text-muted-foreground">
                      <span className="flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-emerald-100 text-2xs font-bold text-emerald-700 dark:bg-emerald-950/60 dark:text-emerald-300">
                        {index + 1}
                      </span>
                      <span>{step}</span>
                    </li>
                  ))}
                </ol>
              </div>

              <Button variant="outline" className="w-full" onClick={resetPurchase}>
                {copy.buyAnother}
              </Button>
            </CardContent>
          </Card>
        </div>
      )
    }

    return (
      <div className="space-y-3">
        <Card>
          <CardContent className="space-y-3 p-4">
            <p className="text-sm font-semibold">{copy.choosePackage}</p>
            {plansLoading && (
              <div className="flex items-center justify-center py-6 text-muted-foreground">
                <Loader2 className="h-5 w-5 animate-spin" />
              </div>
            )}
            {!plansLoading && plansError && (
              <div className="flex items-center justify-between gap-3 rounded-lg border border-destructive/30 bg-destructive/5 p-3 text-sm">
                <span className="text-destructive">{copy.plansError}</span>
                <Button size="sm" variant="outline" onClick={() => void refetchPlans()}>
                  <RefreshCw className="mr-1 h-3.5 w-3.5" /> {copy.retry}
                </Button>
              </div>
            )}
            {!plansLoading && !plansError && plans.length === 0 && (
              <p className="rounded-lg bg-muted p-3 text-sm text-muted-foreground">{copy.noPlans}</p>
            )}
            <div className="grid gap-2">
              {plans.map((plan) => {
                const active = plan.id === selectedPlanId
                return (
                  <button
                    key={plan.id}
                    type="button"
                    onClick={() => selectPlan(plan)}
                    disabled={busy}
                    className={cn(
                      "flex w-full items-center justify-between gap-3 rounded-xl border p-4 text-left transition-all active:scale-[0.99] disabled:opacity-60",
                      active
                        ? "border-emerald-500 bg-emerald-50 ring-2 ring-emerald-500/30 dark:bg-emerald-950/30"
                        : "bg-card hover:border-emerald-400",
                    )}
                  >
                    <div className="min-w-0">
                      <p className="truncate font-semibold">{plan.name}</p>
                      {plan.description && (
                        <p className="mt-0.5 line-clamp-2 text-xs text-muted-foreground">{plan.description}</p>
                      )}
                      <p className="mt-1 flex flex-wrap items-center gap-x-2 gap-y-0.5 text-xs font-medium text-emerald-700 dark:text-emerald-400">
                        <span className="inline-flex items-center gap-1">
                          <Clock className="h-3 w-3" /> {planValidity(plan, copy)}
                        </span>
                        {plan.data_limit_mb ? (
                          <span className="text-muted-foreground">· {plan.data_limit_mb} MB</span>
                        ) : null}
                      </p>
                    </div>
                    <div className="shrink-0 text-right">
                      <p className="text-lg font-bold">{currency === "KES" ? "KSh" : currency} {formatPrice(plan.price)}</p>
                      {active && <span className="text-2xs font-semibold text-emerald-700 dark:text-emerald-400">{copy.selected}</span>}
                    </div>
                  </button>
                )
              })}
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardContent className="space-y-2 p-4">
            <p className="text-sm font-semibold">{copy.enterPhone}</p>
            <label className="sr-only" htmlFor="hotspot-phone">{copy.phoneLabel}</label>
            <div className="relative">
              <Smartphone className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-foreground" />
              <input
                id="hotspot-phone"
                type="tel"
                inputMode="tel"
                autoComplete="tel"
                value={phone}
                onChange={(event) => {
                  setPhone(event.target.value)
                  if (payError) setPayError("")
                }}
                disabled={busy}
                placeholder={copy.phonePlaceholder}
                className="h-12 w-full rounded-xl border border-input bg-background pl-10 pr-3 text-base tracking-wide shadow-sm transition-colors placeholder:text-muted-foreground/60 focus-visible:border-emerald-500 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-emerald-500/40 disabled:opacity-60"
              />
            </div>
            <p className="text-xs text-muted-foreground">{copy.phoneHint}</p>
          </CardContent>
        </Card>

        <Card>
          <CardContent className="space-y-3 p-4">
            <p className="text-sm font-semibold">{copy.payStep}</p>

            {(phase === "idle" || phase === "failed") && (
              <>
                {payError && (
                  <div className="flex items-start gap-2 rounded-lg border border-destructive/30 bg-destructive/5 p-3 text-sm text-destructive">
                    <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
                    <span>{payError}</span>
                  </div>
                )}
                <Button
                  size="xl"
                  className="w-full bg-emerald-600 text-base font-semibold hover:bg-emerald-700"
                  onClick={() => void startPurchase()}
                  disabled={!selectedPlan || sending}
                >
                  {sending ? <Loader2 className="mr-2 h-5 w-5 animate-spin" /> : <Smartphone className="mr-2 h-5 w-5" />}
                  {copy.payWithMpesa}
                  {selectedPlan ? ` · ${currency === "KES" ? "KSh" : currency} ${formatPrice(selectedPlan.price)}` : ""}
                </Button>
                <p className="flex items-center justify-center gap-1 text-2xs text-muted-foreground">
                  <ShieldCheck className="h-3 w-3" /> M-Pesa is secure
                </p>
              </>
            )}

            {phase === "pending" && (
              <>
                <div className="rounded-xl border border-amber-200 bg-amber-50 p-4 text-center dark:border-amber-900 dark:bg-amber-950/30">
                  <Loader2 className="mx-auto h-6 w-6 animate-spin text-amber-600 dark:text-amber-400" />
                  <p className="mt-2 text-sm font-semibold text-amber-800 dark:text-amber-200">{copy.waitingPayment}</p>
                  <p className="mt-1 text-xs text-amber-700/80 dark:text-amber-300/80">{copy.paying}</p>
                  {purchase && (
                    <p className="mt-2 text-xs font-semibold text-amber-800 dark:text-amber-200">
                      {currency === "KES" ? "KSh" : currency} {formatPrice(purchase.amount)} · {prettyPhone(purchase.phone)}
                    </p>
                  )}
                </div>
                <p className="text-center text-xs text-muted-foreground">{copy.doNotClose}</p>
                <Button variant="ghost" className="w-full" onClick={resetPurchase}>
                  {copy.stopWaiting}
                </Button>
              </>
            )}

            {phase === "timeout" && (
              <>
                <div className="flex items-start gap-2 rounded-lg border border-warning/40 bg-warning/10 p-3 text-sm">
                  <Clock className="mt-0.5 h-4 w-4 shrink-0 text-warning" />
                  <div>
                    <p className="font-semibold">{copy.timeoutTitle}</p>
                    <p className="mt-0.5 text-xs text-muted-foreground">{copy.timeoutBody}</p>
                  </div>
                </div>
                <div className="grid grid-cols-2 gap-2">
                  <Button
                    className="bg-emerald-600 hover:bg-emerald-700"
                    onClick={() => setPhase("pending")}
                  >
                    <RefreshCw className="mr-1.5 h-4 w-4" /> {copy.checkAgain}
                  </Button>
                  <Button variant="outline" onClick={resetPurchase}>
                    {copy.startOver}
                  </Button>
                </div>
              </>
            )}
          </CardContent>
        </Card>
      </div>
    )
  }

  const renderRedeem = () => {
    const left = redeemVoucher ? timeLeft(redeemVoucher, copy) : null
    const status = redeemVoucher?.status
    if (redeemVoucher && connectOnline) {
      return <div className="space-y-3">{renderOnlineCard()}</div>
    }
    if (redeemVoucher && connectPending) {
      return <div className="space-y-3">{renderConnectingCard()}</div>
    }
    return (
      <div className="space-y-3">
        <Card>
          <CardContent className="space-y-3 p-4">
            <div className="space-y-1">
              <p className="text-sm font-semibold">{copy.redeemTitle}</p>
              <p className="text-xs text-muted-foreground">{copy.redeemHint}</p>
            </div>
            <label className="sr-only" htmlFor="hotspot-code">{copy.yourCode}</label>
            <input
              id="hotspot-code"
              value={redeemCode}
              onChange={(event) => {
                setRedeemCode(event.target.value.toUpperCase())
                if (redeemError) setRedeemError("")
              }}
              placeholder={copy.redeemPlaceholder}
              autoCapitalize="characters"
              autoComplete="off"
              className="h-12 w-full rounded-xl border border-input bg-background px-3 text-center font-mono text-lg font-semibold uppercase tracking-widest shadow-sm transition-colors placeholder:font-sans placeholder:text-sm placeholder:font-normal placeholder:tracking-normal placeholder:text-muted-foreground/60 focus-visible:border-emerald-500 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-emerald-500/40"
            />
            <Button
              size="lg"
              className="w-full bg-emerald-600 hover:bg-emerald-700"
              onClick={() => void checkCode()}
              disabled={redeemLoading}
            >
              {redeemLoading ? <Loader2 className="mr-2 h-4 w-4 animate-spin" /> : <ArrowRight className="mr-2 h-4 w-4" />}
              {redeemLoading ? copy.checking : copy.checkCode}
            </Button>
            {redeemError && (
              <div className="flex items-start gap-2 rounded-lg border border-destructive/30 bg-destructive/5 p-3 text-sm text-destructive">
                <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
                <span>{redeemError}</span>
              </div>
            )}
          </CardContent>
        </Card>

        {redeemVoucher && (
          <Card
            className={cn(
              status === "active" && "border-emerald-300 dark:border-emerald-800",
              (status === "expired" || status === "revoked" || status === "used") && "border-destructive/30",
            )}
          >
            <CardContent className="space-y-4 p-4">
              <div className="flex items-start justify-between gap-3">
                <div>
                  <p className="text-2xs uppercase tracking-wide text-muted-foreground">{copy.planLabel}</p>
                  <p className="text-lg font-bold">{redeemVoucher.plan_name}</p>
                  <p className="text-sm text-muted-foreground">
                    {voucherValidity(redeemVoucher, copy)}
                    {redeemVoucher.data_limit_mb ? ` · ${redeemVoucher.data_limit_mb} MB` : ""}
                  </p>
                </div>
                <span
                  className={cn(
                    "inline-flex items-center gap-1 rounded-full px-2.5 py-1 text-xs font-semibold",
                    status === "active" && "bg-emerald-100 text-emerald-700 dark:bg-emerald-950/60 dark:text-emerald-300",
                    status === "unused" && "bg-amber-100 text-amber-700 dark:bg-amber-950/60 dark:text-amber-300",
                    (status === "expired" || status === "revoked" || status === "used") &&
                      "bg-destructive/10 text-destructive",
                  )}
                >
                  {status === "active" ? <Wifi className="h-3 w-3" /> : <Ban className="h-3 w-3" />}
                  {statusLabel(status ?? "", copy)}
                </span>
              </div>

              <div className="rounded-xl border-2 border-dashed border-muted-foreground/20 bg-muted/40 px-3 py-4 text-center">
                <p className="select-all break-all font-mono text-2xl font-extrabold tracking-[0.15em]">
                  {redeemVoucher.code}
                </p>
              </div>

              {left && (
                <div className="flex items-center justify-between rounded-lg bg-muted/60 px-3 py-2 text-sm">
                  <span className="text-muted-foreground">{copy.timeLeft}</span>
                  <span className="font-semibold">{left}</span>
                </div>
              )}

              {status === "active" && (
                <div
                  className={cn(
                    "rounded-lg px-3 py-2 text-sm font-medium",
                    connectOffline
                      ? "bg-blue-50 text-blue-700 dark:bg-blue-950/40 dark:text-blue-300"
                      : "bg-emerald-50 text-emerald-700 dark:bg-emerald-950/40 dark:text-emerald-300",
                  )}
                >
                  {connectOffline ? copy.enterCodeOnLogin : redeemNotice || copy.connected}
                </div>
              )}

              {status === "unused" && connectOffline && (
                <p className="rounded-lg bg-blue-50 px-3 py-2 text-sm font-medium text-blue-700 dark:bg-blue-950/40 dark:text-blue-300">
                  {copy.enterCodeOnLogin}
                </p>
              )}

              {(status === "expired" || status === "revoked" || status === "used") && (
                <div className="rounded-lg bg-destructive/5 px-3 py-2 text-sm text-destructive">
                  {statusLabel(status, copy)}
                </div>
              )}

              {status === "unused" && (
                <>
                  {redeemError && (
                    <div className="flex items-start gap-2 rounded-lg border border-destructive/30 bg-destructive/5 p-3 text-sm text-destructive">
                      <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
                      <span>{redeemError}</span>
                    </div>
                  )}
                  <Button
                    size="lg"
                    className="w-full bg-emerald-600 hover:bg-emerald-700"
                    onClick={() => void activateCode()}
                    disabled={activateLoading}
                  >
                    {activateLoading ? (
                      <Loader2 className="mr-2 h-4 w-4 animate-spin" />
                    ) : (
                      <Wifi className="mr-2 h-4 w-4" />
                    )}
                    {activateLoading ? copy.connecting : copy.connectNow}
                  </Button>
                </>
              )}

              {status === "active" && (
                <div className="space-y-2">
                  <p className="text-sm font-semibold">{copy.howToConnect}</p>
                  <ol className="space-y-2">
                    {copy.connectSteps.map((step, index) => (
                      <li key={step} className="flex gap-2 text-sm text-muted-foreground">
                        <span className="flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-emerald-100 text-2xs font-bold text-emerald-700 dark:bg-emerald-950/60 dark:text-emerald-300">
                          {index + 1}
                        </span>
                        <span>{step}</span>
                      </li>
                    ))}
                  </ol>
                </div>
              )}
            </CardContent>
          </Card>
        )}
      </div>
    )
  }

  return (
    <div className="min-h-[100dvh] bg-gradient-to-b from-emerald-50 via-background to-background dark:from-emerald-950/20 dark:via-background dark:to-background">
      <header className="sticky top-0 z-10 border-b border-border/60 bg-background/85 backdrop-blur">
        <div className="mx-auto flex w-full max-w-md items-center justify-between gap-3 px-4 py-3">
          <div className="flex min-w-0 items-center gap-2.5">
            <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-emerald-600 text-white shadow-sm">
              <Wifi className="h-5 w-5" />
            </div>
            <div className="min-w-0">
              <p className="truncate text-sm font-bold leading-tight">BillMax WiFi</p>
              <p className="truncate text-2xs text-muted-foreground">{copy.tagline}</p>
            </div>
          </div>
          {languageToggle}
        </div>
      </header>

      <main className="mx-auto w-full max-w-md px-4 pb-10 pt-4">
        <div className="mb-4 grid grid-cols-2 gap-1 rounded-xl bg-muted p-1">
          <button
            type="button"
            onClick={() => setTab("buy")}
            className={cn(
              "flex h-10 items-center justify-center gap-1.5 rounded-lg text-sm font-semibold transition-all",
              tab === "buy" ? "bg-background text-foreground shadow-sm" : "text-muted-foreground hover:text-foreground",
            )}
          >
            <Smartphone className="h-4 w-4" /> {copy.buyTab}
          </button>
          <button
            type="button"
            onClick={() => setTab("redeem")}
            className={cn(
              "flex h-10 items-center justify-center gap-1.5 rounded-lg text-sm font-semibold transition-all",
              tab === "redeem" ? "bg-background text-foreground shadow-sm" : "text-muted-foreground hover:text-foreground",
            )}
          >
            <CheckCircle2 className="h-4 w-4" /> {copy.redeemTab}
          </button>
        </div>

        {tab === "buy" ? renderBuy() : renderRedeem()}

        <p className="mt-6 text-center text-xs text-muted-foreground">{copy.footerNote}</p>
      </main>
    </div>
  )
}

export default HotspotPortalPage

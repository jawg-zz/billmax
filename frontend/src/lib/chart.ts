import type { CSSProperties } from "react"

export const chartTooltipStyle: CSSProperties = {
  backgroundColor: "hsl(var(--card))",
  border: "1px solid hsl(var(--border))",
  borderRadius: "0.5rem",
  color: "hsl(var(--foreground))",
  fontSize: "0.75rem",
  boxShadow: "0 8px 24px rgb(0 0 0 / 0.12)",
}

export const chartTooltipProps = {
  contentStyle: chartTooltipStyle,
  labelStyle: { color: "hsl(var(--muted-foreground))" },
  itemStyle: { color: "hsl(var(--foreground))" },
}

export const chartAxisTick = {
  fill: "hsl(var(--muted-foreground))",
  fontSize: 11,
}

export const chartLegendStyle: CSSProperties = {
  color: "hsl(var(--muted-foreground))",
  fontSize: "0.75rem",
}

export const chartCapBarFill = "hsl(var(--muted-foreground) / 0.22)"

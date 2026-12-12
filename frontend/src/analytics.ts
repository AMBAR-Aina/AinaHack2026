import type { AnalyticsPanel } from "./api";

type Point = AnalyticsPanel["points"][number];
type Metric = AnalyticsPanel["query"]["metric"];

export type SeriesRow = { label: string } & Record<string, number | string>;

const valueLabels: Record<string, string> = {
  instagram: "Instagram",
  tiktok: "TikTok",
  twitter: "X",
  youtube: "YouTube",
  web: "Web",
  extension: "Extensió",
  android: "Android",
  ios: "iOS",
  studio: "Studio",
  text: "Text",
  audio: "Àudio",
  rss: "RSS",
  politics: "Política",
  health: "Salut",
  climate: "Clima",
  economy: "Economia",
  immigration: "Immigració",
  technology: "Tecnologia",
  sports: "Esports",
  nutrition: "Nutrició",
  society: "Societat",
  other: "Altres",
  none: "Sense tema",
  ca: "Català",
  es: "Castellà",
  en: "Anglès",
  green: "Cert",
  amber: "Enganyós",
  red: "Fals",
  detections: "Deteccions",
  views: "Visualitzacions",
  false_share: "% falses",
  users: "Usuaris",
  total: "Total",
};

const verdictColors: Record<string, string> = {
  green: "#2E9E6E",
  amber: "#E08A1E",
  red: "#E5484D",
};

const categoricalColors = [
  "#173F33",
  "#C8742A",
  "#2F6B55",
  "#5B74E8",
  "#E9A866",
  "#8C4D17",
  "#6B6A66",
  "#A3B18A",
  "#3E5C76",
  "#B5838D",
];

const dimensionValues = [
  ["instagram", "tiktok", "twitter", "youtube", "web"],
  ["extension", "android", "ios", "studio"],
  ["text", "audio", "rss"],
  [
    "politics",
    "health",
    "climate",
    "economy",
    "immigration",
    "technology",
    "sports",
    "nutrition",
    "society",
    "other",
  ],
  ["ca", "es", "en"],
];

export const singleSeriesColor = "#2F6B55";

export function displayLabel(value: string): string {
  return valueLabels[value] ?? value;
}

export function seriesColor(series: string): string {
  const verdictColor = verdictColors[series];
  if (verdictColor !== undefined) return verdictColor;
  const values = dimensionValues.find((group) => group.includes(series)) ?? [];
  return (
    categoricalColors[Math.max(0, values.indexOf(series))] ?? singleSeriesColor
  );
}

export function formatValue(value: number, metric: Metric): string {
  if (metric === "false_share") return `${value.toLocaleString("ca")} %`;
  return value.toLocaleString("ca", {
    notation: value >= 100_000 ? "compact" : "standard",
    maximumFractionDigits: 1,
  });
}

export function seriesNames(points: Point[]): string[] {
  return [...new Set(points.map((point) => point.series))];
}

export function pivotBySeries(points: Point[]): SeriesRow[] {
  const names = seriesNames(points);
  const rows = new Map<string, SeriesRow>();
  for (const point of points) {
    const row: SeriesRow = rows.get(point.label) ?? {
      label: point.label,
      ...Object.fromEntries(names.map((name) => [name, 0])),
    };
    row[point.series] = point.value;
    rows.set(point.label, row);
  }
  return [...rows.values()];
}

import {
  CircleAlert,
  Code2,
  type LucideIcon,
  ScanSearch,
  Users,
  X,
} from "lucide-react";
import { useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Line,
  LineChart,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import {
  displayLabel,
  formatValue,
  pivotBySeries,
  seriesColor,
  seriesNames,
  singleSeriesColor,
} from "./analytics";
import type { AnalyticsPanel } from "./api";

type Metric = AnalyticsPanel["query"]["metric"];

const axisTick = { fill: "var(--falc-grey)", fontSize: 11 };
const tooltipStyle = {
  backgroundColor: "var(--falc-white)",
  borderColor: "var(--falc-line)",
  borderRadius: "10px",
  fontSize: "13px",
};
const metricIcons: Record<Metric, LucideIcon> = {
  detections: ScanSearch,
  views: ScanSearch,
  false_share: CircleAlert,
  users: Users,
};

function legendText(value: string) {
  return <span className="text-xs text-ink">{displayLabel(value)}</span>;
}

function RankedList({ panel }: { panel: AnalyticsPanel }) {
  const metric = panel.query.metric;
  const largest = Math.max(...panel.points.map((point) => point.value), 1);
  return (
    <ol className="space-y-1.5">
      {panel.points.map((point, index) => (
        <li
          className="relative flex items-center gap-3 overflow-hidden rounded-xl px-3 py-2.5 text-sm"
          key={point.label}
        >
          <span
            aria-hidden="true"
            className="absolute inset-y-0 left-0 rounded-xl bg-salvia/70"
            style={{ width: `${(point.value / largest) * 100}%` }}
          />
          <span className="relative w-5 shrink-0 font-bold text-grey tabular-nums">
            {index + 1}
          </span>
          <span className="relative min-w-0 flex-1">
            {displayLabel(point.label)}
          </span>
          <span className="relative shrink-0 font-bold tabular-nums">
            {formatValue(point.value, metric)}
          </span>
        </li>
      ))}
    </ol>
  );
}

function PartsOfWhole({
  panel,
  height,
}: {
  panel: AnalyticsPanel;
  height: number;
}) {
  const metric = panel.query.metric;
  const total = panel.points.reduce((sum, point) => sum + point.value, 0);
  const rows = panel.points.map((point) => ({
    name: displayLabel(point.label),
    key: point.label,
    value: point.value,
  }));
  return (
    <div className="flex flex-col items-center gap-4 @[26rem]:flex-row">
      <div className="w-full max-w-[220px] shrink-0">
        <ResponsiveContainer height={height} width="100%">
          <PieChart>
            <Pie
              data={rows}
              dataKey="value"
              innerRadius="62%"
              isAnimationActive={false}
              nameKey="name"
              outerRadius="95%"
              paddingAngle={1}
              stroke="var(--falc-white)"
              strokeWidth={2}
            >
              {rows.map((row) => (
                <Cell fill={seriesColor(row.key)} key={row.key} />
              ))}
            </Pie>
            <Tooltip
              contentStyle={tooltipStyle}
              formatter={(value) => formatValue(Number(value), metric)}
            />
          </PieChart>
        </ResponsiveContainer>
      </div>
      <ul className="w-full flex-1 space-y-2 text-sm">
        {rows.map((row) => (
          <li className="flex items-center gap-2.5" key={row.key}>
            <span
              aria-hidden="true"
              className="size-2.5 shrink-0 rounded-full"
              style={{ backgroundColor: seriesColor(row.key) }}
            />
            <span className="min-w-0 flex-1">{row.name}</span>
            <span className="font-bold tabular-nums">
              {formatValue(row.value, metric)}
            </span>
            <span className="w-12 text-right text-grey tabular-nums">
              {total > 0 ? `${Math.round((row.value / total) * 100)} %` : ""}
            </span>
          </li>
        ))}
      </ul>
    </div>
  );
}

function PanelPlot({
  panel,
  height,
}: {
  panel: AnalyticsPanel;
  height: number;
}) {
  const metric = panel.query.metric;
  const format = (value: unknown) => formatValue(Number(value), metric);
  const firstPoint = panel.points[0];

  if (panel.chart === "number") {
    return (
      <p className="font-display text-[44px]/[48px] font-bold tracking-[-1.4px]">
        {firstPoint ? format(firstPoint.value) : "–"}
      </p>
    );
  }

  if (panel.points.length === 0) {
    return <p className="py-6 text-sm text-grey">Cap detecció coincideix.</p>;
  }

  if (panel.chart === "table") {
    return <RankedList panel={panel} />;
  }

  if (panel.chart === "pie") {
    return <PartsOfWhole height={Math.min(height, 220)} panel={panel} />;
  }

  if (panel.chart === "line") {
    const rows = pivotBySeries(panel.points);
    const names = seriesNames(panel.points);
    return (
      <ResponsiveContainer height={height} width="100%">
        <LineChart data={rows} margin={{ left: -8, right: 12, top: 8 }}>
          <CartesianGrid stroke="var(--falc-line)" vertical={false} />
          <XAxis
            dataKey="label"
            minTickGap={24}
            tick={axisTick}
            tickFormatter={(label: string) =>
              label.length > 10 ? label.slice(11) : label
            }
            tickLine={false}
          />
          <YAxis
            axisLine={false}
            tick={axisTick}
            tickFormatter={format}
            tickLine={false}
          />
          <Tooltip
            contentStyle={tooltipStyle}
            formatter={(value, name) => [
              format(value),
              displayLabel(String(name)),
            ]}
          />
          {names.length > 1 && (
            <Legend
              align="right"
              formatter={legendText}
              iconType="circle"
              verticalAlign="top"
            />
          )}
          {names.map((name) => (
            <Line
              dataKey={name}
              dot={false}
              isAnimationActive={false}
              key={name}
              name={name}
              stroke={seriesColor(name)}
              strokeWidth={2.5}
              type="monotone"
            />
          ))}
        </LineChart>
      </ResponsiveContainer>
    );
  }

  const rows = panel.points.map((point) => ({
    name: displayLabel(point.label),
    value: point.value,
  }));
  return (
    <ResponsiveContainer height={Math.max(160, rows.length * 38)} width="100%">
      <BarChart data={rows} layout="vertical" margin={{ left: 8, right: 16 }}>
        <CartesianGrid horizontal={false} stroke="var(--falc-line)" />
        <XAxis
          axisLine={false}
          tick={axisTick}
          tickFormatter={format}
          tickLine={false}
          type="number"
        />
        <YAxis
          axisLine={false}
          dataKey="name"
          tick={{ ...axisTick, fill: "var(--falc-ink)", fontSize: 12 }}
          tickLine={false}
          type="category"
          width={104}
        />
        <Tooltip
          contentStyle={tooltipStyle}
          cursor={{ fill: "var(--falc-paper-2)" }}
          formatter={format}
        />
        <Bar
          dataKey="value"
          fill={singleSeriesColor}
          isAnimationActive={false}
          maxBarSize={22}
          name={displayLabel(metric)}
          radius={[0, 6, 6, 0]}
        />
      </BarChart>
    </ResponsiveContainer>
  );
}

function PanelData({ panel }: { panel: AnalyticsPanel }) {
  const metric = panel.query.metric;
  return (
    <div className="space-y-2 border-t border-line pt-4 text-xs text-grey">
      <table className="w-full text-left">
        <thead>
          <tr className="border-b border-line">
            <th className="py-1.5" scope="col">
              Etiqueta
            </th>
            <th className="py-1.5" scope="col">
              Sèrie
            </th>
            <th className="py-1.5 text-right" scope="col">
              Valor
            </th>
          </tr>
        </thead>
        <tbody className="divide-y divide-line">
          {panel.points.map((point) => (
            <tr key={`${point.label}-${point.series}`}>
              <td className="py-1.5">{displayLabel(point.label)}</td>
              <td className="py-1.5">{displayLabel(point.series)}</td>
              <td className="py-1.5 text-right tabular-nums">
                {formatValue(point.value, metric)}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      <pre className="overflow-x-auto rounded-lg bg-paper-2 p-3 font-mono">
        {panel.sql}
      </pre>
    </div>
  );
}

function IconButton({
  label,
  icon: Icon,
  isPressed,
  onClick,
}: {
  label: string;
  icon: LucideIcon;
  isPressed?: boolean;
  onClick: () => void;
}) {
  return (
    <button
      aria-label={label}
      aria-pressed={isPressed}
      className="flex size-8 shrink-0 items-center justify-center rounded-full text-grey transition-colors hover:bg-paper-2 hover:text-ink aria-pressed:bg-salvia aria-pressed:text-ampolla"
      onClick={onClick}
      title={label}
      type="button"
    >
      <Icon aria-hidden="true" className="size-4" />
    </button>
  );
}

export function MetricCard({ panel }: { panel: AnalyticsPanel }) {
  const metric = panel.query.metric;
  const Icon = metricIcons[metric];
  return (
    <article className="card flex flex-col gap-4 p-5">
      <div className="flex items-start justify-between gap-3">
        <h3 className="text-[13px] leading-snug text-grey">
          {panel.query.title}
        </h3>
        <span
          className={`flex size-8 shrink-0 items-center justify-center rounded-full ${metric === "false_share" ? "bg-fals/12 text-fals" : "bg-salvia text-ampolla"}`}
        >
          <Icon aria-hidden="true" className="size-4" />
        </span>
      </div>
      <PanelPlot height={0} panel={panel} />
    </article>
  );
}

export function AnalyticsChart({
  panel,
  title,
  height = 260,
  isSqlShown = false,
  onClose,
}: {
  panel: AnalyticsPanel;
  title?: string;
  height?: number;
  isSqlShown?: boolean;
  onClose?: () => void;
}) {
  const [isDataShown, setIsDataShown] = useState(false);
  return (
    <article className="@container card flex flex-col gap-4 p-5">
      <div className="flex items-start gap-2">
        <h3 className="min-w-0 flex-1 text-[15px] leading-snug font-bold">
          {title ?? panel.query.title}
        </h3>
        <IconButton
          icon={Code2}
          isPressed={isDataShown}
          label="Dades i SQL"
          onClick={() => setIsDataShown(!isDataShown)}
        />
        {onClose && <IconButton icon={X} label="Tanca" onClick={onClose} />}
      </div>
      <PanelPlot height={height} panel={panel} />
      {isSqlShown && !isDataShown && (
        <pre className="overflow-x-auto rounded-lg bg-paper-2 p-3 font-mono text-xs text-grey">
          {panel.sql}
        </pre>
      )}
      {isDataShown && <PanelData panel={panel} />}
    </article>
  );
}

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

const axisTick = { fill: "var(--falc-grey)", fontSize: 11 };
const tooltipStyle = {
  backgroundColor: "var(--falc-white)",
  borderColor: "var(--falc-line)",
  borderRadius: "10px",
  fontSize: "13px",
};

function legendText(value: string) {
  return <span className="text-xs text-ink">{displayLabel(value)}</span>;
}

function PanelPlot({ panel }: { panel: AnalyticsPanel }) {
  const metric = panel.query.metric;
  const format = (value: unknown) => formatValue(Number(value), metric);
  const firstPoint = panel.points[0];

  if (panel.chart === "number") {
    return (
      <p className="py-1 font-display text-[40px]/[44px] font-bold tracking-[-1.4px]">
        {firstPoint ? format(firstPoint.value) : "–"}
      </p>
    );
  }

  if (panel.points.length === 0) {
    return <p className="py-6 text-sm text-grey">Cap detecció coincideix.</p>;
  }

  if (panel.chart === "table") {
    return (
      <ol className="space-y-2 text-sm">
        {panel.points.map((point) => (
          <li
            className="flex items-start justify-between gap-3"
            key={point.label}
          >
            <span>{point.label}</span>
            <span className="shrink-0 font-bold tabular-nums">
              {format(point.value)}
            </span>
          </li>
        ))}
      </ol>
    );
  }

  if (panel.chart === "line") {
    const rows = pivotBySeries(panel.points);
    const names = seriesNames(panel.points);
    return (
      <ResponsiveContainer height={260} width="100%">
        <LineChart data={rows} margin={{ left: -8, right: 12, top: 8 }}>
          <CartesianGrid stroke="var(--falc-line)" vertical={false} />
          <XAxis
            dataKey="label"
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
          {names.length > 1 && <Legend formatter={legendText} />}
          {names.map((name) => (
            <Line
              dataKey={name}
              dot={false}
              isAnimationActive={false}
              key={name}
              name={name}
              stroke={seriesColor(name)}
              strokeWidth={2}
              type="linear"
            />
          ))}
        </LineChart>
      </ResponsiveContainer>
    );
  }

  const rows = panel.points.map((point) => ({
    name: displayLabel(point.label),
    key: point.label,
    value: point.value,
  }));

  if (panel.chart === "pie") {
    return (
      <ResponsiveContainer height={260} width="100%">
        <PieChart>
          <Pie
            data={rows}
            dataKey="value"
            innerRadius="55%"
            isAnimationActive={false}
            nameKey="name"
            outerRadius="85%"
            paddingAngle={1}
            stroke="var(--falc-white)"
            strokeWidth={2}
          >
            {rows.map((row) => (
              <Cell fill={seriesColor(row.key)} key={row.key} />
            ))}
          </Pie>
          <Tooltip contentStyle={tooltipStyle} formatter={format} />
          <Legend formatter={(value: string) => legendText(value)} />
        </PieChart>
      </ResponsiveContainer>
    );
  }

  return (
    <ResponsiveContainer height={Math.max(160, rows.length * 34)} width="100%">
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
          dataKey="name"
          tick={axisTick}
          tickLine={false}
          type="category"
          width={92}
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
          radius={[0, 4, 4, 0]}
        />
      </BarChart>
    </ResponsiveContainer>
  );
}

export function AnalyticsChart({ panel }: { panel: AnalyticsPanel }) {
  const metric = panel.query.metric;
  return (
    <article className="card space-y-3 p-5">
      <h3 className="text-[14px] font-bold leading-snug">
        {panel.query.title}
      </h3>
      <PanelPlot panel={panel} />
      <details className="text-xs text-grey">
        <summary className="cursor-pointer font-semibold">Dades i SQL</summary>
        <table className="mt-2 w-full text-left">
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
        <pre className="mt-2 overflow-x-auto rounded-lg bg-paper-2 p-2 font-mono">
          {panel.sql}
        </pre>
      </details>
    </article>
  );
}

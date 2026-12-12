import { useQuery } from "@tanstack/react-query";
import {
  CircleExclamationPoint,
  FileCheck,
  type LucideIcon,
  Mic,
  Share2,
  UserPlus,
  Users,
  UserX,
} from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { seriesColor, singleSeriesColor } from "./analytics";
import { fetchAdminMetrics } from "./api";
import { PageHeader } from "./PageHeader";

const axisTick = { fill: "var(--falc-grey)", fontSize: 11 };

function Tile({
  Icon,
  label,
  value,
}: {
  Icon: LucideIcon;
  label: string;
  value: number;
}) {
  return (
    <article className="card space-y-2 p-5">
      <p className="label flex items-center gap-2 text-grey">
        <Icon aria-hidden="true" className="size-4 shrink-0" />
        {label}
      </p>
      <p className="font-display text-[40px]/[44px] font-bold tracking-[-1.4px] tabular-nums">
        {value.toLocaleString("ca")}
      </p>
    </article>
  );
}

function VerdictBar({
  green,
  amber,
  red,
}: {
  green: number;
  amber: number;
  red: number;
}) {
  const total = Math.max(1, green + amber + red);
  const parts = [
    { key: "green", label: "Cert", count: green, color: seriesColor("green") },
    {
      key: "amber",
      label: "Enganyós",
      count: amber,
      color: seriesColor("amber"),
    },
    { key: "red", label: "Fals", count: red, color: seriesColor("red") },
  ];
  return (
    <article className="card space-y-3 p-5">
      <div className="flex h-3 overflow-hidden rounded-full">
        {parts.map((part) => (
          <span
            key={part.key}
            style={{
              backgroundColor: part.color,
              width: `${(part.count / total) * 100}%`,
            }}
          />
        ))}
      </div>
      <ul className="flex flex-wrap gap-x-5 gap-y-1 text-sm">
        {parts.map((part) => (
          <li className="flex items-center gap-2" key={part.key}>
            <span
              aria-hidden="true"
              className="size-2.5 rounded-full"
              style={{ backgroundColor: part.color }}
            />
            {part.label}
            <span className="font-bold tabular-nums">{part.count}</span>
          </li>
        ))}
      </ul>
    </article>
  );
}

export function Admin({ accessToken }: { accessToken: string }) {
  const metricsQuery = useQuery({
    queryKey: ["admin-metrics"],
    queryFn: () => fetchAdminMetrics(accessToken),
  });
  const metrics = metricsQuery.data;

  return (
    <section aria-labelledby="admin-heading" className="space-y-6">
      <PageHeader
        description="Dades reals de Supabase."
        eyebrow="Admin"
        title="Mètriques."
        titleId="admin-heading"
      />
      {metricsQuery.isPending && (
        <p className="text-sm text-grey">Carregant…</p>
      )}
      {metricsQuery.error && (
        <p className="card flex items-center gap-3 p-4 text-sm" role="alert">
          <CircleExclamationPoint
            aria-hidden="true"
            className="size-5 shrink-0 text-fusta-dark"
          />
          {metricsQuery.error.message}
        </p>
      )}
      {metrics !== undefined && (
        <>
          <div className="grid gap-4 sm:grid-cols-3">
            <Tile Icon={Users} label="Usuaris" value={metrics.users} />
            <Tile
              Icon={FileCheck}
              label="Verificacions"
              value={metrics.fact_checks}
            />
            <Tile
              Icon={UserX}
              label="Sense compte"
              value={metrics.anonymous_fact_checks}
            />
            <Tile Icon={Mic} label="Àudio" value={metrics.audio_fact_checks} />
            <Tile
              Icon={Share2}
              label="Veredictes compartits"
              value={metrics.shared_verdicts}
            />
            <Tile
              Icon={UserPlus}
              label="Testers pendents"
              value={metrics.pending_tester_requests}
            />
          </div>
          <VerdictBar
            amber={metrics.amber_claims}
            green={metrics.green_claims}
            red={metrics.red_claims}
          />
          <article className="card p-5">
            <ResponsiveContainer height={240} width="100%">
              <BarChart
                data={metrics.hourly_fact_checks}
                margin={{ left: -16, right: 8, top: 8 }}
              >
                <CartesianGrid stroke="var(--falc-line)" vertical={false} />
                <XAxis
                  dataKey="hour"
                  tick={axisTick}
                  tickFormatter={(hour: string) =>
                    `${new Date(hour).getHours()}h`
                  }
                  tickLine={false}
                />
                <YAxis
                  allowDecimals={false}
                  axisLine={false}
                  tick={axisTick}
                  tickLine={false}
                />
                <Tooltip
                  cursor={{ fill: "var(--falc-paper-2)" }}
                  labelFormatter={(hour) =>
                    new Date(String(hour)).toLocaleString("ca", {
                      weekday: "short",
                      hour: "2-digit",
                      minute: "2-digit",
                    })
                  }
                />
                <Bar
                  dataKey="count"
                  fill={singleSeriesColor}
                  isAnimationActive={false}
                  name="Verificacions"
                  radius={[4, 4, 0, 0]}
                />
              </BarChart>
            </ResponsiveContainer>
          </article>
        </>
      )}
    </section>
  );
}

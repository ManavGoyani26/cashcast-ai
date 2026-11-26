import {
  Area,
  CartesianGrid,
  ComposedChart,
  Legend,
  Line,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { DailyForecastPoint } from "../types/cashcast";
import { formatCAD } from "../lib/utils";

interface ForecastChartProps {
  baselineDaily: DailyForecastPoint[];
  simulatedDaily?: DailyForecastPoint[];
  minimumReserve: number;
}

export function ForecastChart({
  baselineDaily,
  simulatedDaily,
  minimumReserve,
}: ForecastChartProps) {
  const isComparing = Boolean(simulatedDaily && simulatedDaily.length > 0);

  const data = baselineDaily.map((pt, idx) => {
    const simPt = simulatedDaily?.[idx];
    const active = simPt ?? pt;
    return {
      date: pt.date.slice(5),
      fullDate: pt.date,
      p10: active.p10,
      bandRange: [active.p10, active.p90] as [number, number],
      p50: active.p50,
      p90: active.p90,
      deterministic: active.deterministic_balance,
      baselineP50: pt.p50,
      simulatedP50: simPt?.p50,
      shortfallPct: Math.round(active.shortfall_probability * 1000) / 10,
    };
  });

  return (
    <div className="w-full h-80">
      <ResponsiveContainer width="100%" height="100%">
        <ComposedChart data={data} margin={{ top: 10, right: 16, left: 6, bottom: 0 }}>
          <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
          <XAxis
            dataKey="date"
            tick={{ fontSize: 11, fill: "#64748b" }}
            interval={5}
          />
          <YAxis
            tick={{ fontSize: 11, fill: "#64748b" }}
            tickFormatter={(v: number) =>
              v >= 1000 || v <= -1000 ? `$${(v / 1000).toFixed(0)}k` : `$${v}`
            }
          />
          <Tooltip
            contentStyle={{
              borderRadius: "12px",
              border: "1px solid #e2e8f0",
              boxShadow: "0 4px 12px rgba(15,23,42,0.08)",
              fontSize: "12px",
            }}
            formatter={(value: unknown, name: unknown) => {
              if (Array.isArray(value)) {
                return [
                  `${formatCAD(Number(value[0]))} to ${formatCAD(Number(value[1]))}`,
                  "P10–P90 Uncertainty Band",
                ];
              }
              return [formatCAD(Number(value)), String(name)];
            }}
            labelFormatter={(label) => `Date: ${String(label)}`}
          />
          <Legend wrapperStyle={{ fontSize: "12px", paddingTop: "8px" }} />
          <ReferenceLine
            y={0}
            stroke="#e11d48"
            strokeWidth={1.5}
            strokeDasharray="4 4"
            label={{
              value: "$0 Cash Floor",
              position: "insideBottomLeft",
              fill: "#e11d48",
              fontSize: 10,
            }}
          />
          <ReferenceLine
            y={minimumReserve}
            stroke="#d97706"
            strokeDasharray="3 3"
            label={{
              value: `Reserve (${formatCAD(minimumReserve)})`,
              position: "insideTopRight",
              fill: "#b45309",
              fontSize: 10,
            }}
          />
          <Area
            type="monotone"
            dataKey="bandRange"
            name={isComparing ? "Simulated P10–P90 Band" : "P10–P90 Uncertainty Band"}
            stroke="none"
            fill={isComparing ? "#818cf8" : "#38bdf8"}
            fillOpacity={0.2}
          />
          {isComparing ? (
            <>
              <Line
                type="monotone"
                dataKey="baselineP50"
                name="Baseline P50"
                stroke="#64748b"
                strokeWidth={2}
                strokeDasharray="5 5"
                dot={false}
              />
              <Line
                type="monotone"
                dataKey="simulatedP50"
                name="Simulated P50"
                stroke="#1d4ed8"
                strokeWidth={2.5}
                dot={false}
              />
            </>
          ) : (
            <>
              <Line
                type="monotone"
                dataKey="p50"
                name="Median Forecast (P50)"
                stroke="#1d4ed8"
                strokeWidth={2.5}
                dot={false}
              />
              <Line
                type="monotone"
                dataKey="deterministic"
                name="Scheduled Commitments"
                stroke="#64748b"
                strokeWidth={1.5}
                strokeDasharray="4 4"
                dot={false}
              />
            </>
          )}
        </ComposedChart>
      </ResponsiveContainer>
    </div>
  );
}

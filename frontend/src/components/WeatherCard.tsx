import {
  Cloud,
  CloudLightning,
  CloudRain,
  CloudSun,
  Sun,
} from "lucide-react";
import type { WeatherCondition, WeeklyWeatherCard } from "../types/cashcast";
import { cn, formatCAD, formatPercent } from "../lib/utils";
import { Badge } from "./ui/primitives";

const WEATHER_STYLES: Record<
  WeatherCondition,
  {
    bg: string;
    border: string;
    iconColor: string;
    Icon: typeof Sun;
  }
> = {
  sunny: {
    bg: "bg-gradient-to-b from-amber-50/70 to-white",
    border: "border-amber-200/80",
    iconColor: "text-amber-500",
    Icon: Sun,
  },
  partly_cloudy: {
    bg: "bg-gradient-to-b from-sky-50/70 to-white",
    border: "border-sky-200/80",
    iconColor: "text-sky-600",
    Icon: CloudSun,
  },
  cloudy: {
    bg: "bg-gradient-to-b from-slate-100/80 to-white",
    border: "border-slate-300",
    iconColor: "text-slate-500",
    Icon: Cloud,
  },
  rainy: {
    bg: "bg-gradient-to-b from-indigo-50/80 to-white",
    border: "border-indigo-200",
    iconColor: "text-indigo-600",
    Icon: CloudRain,
  },
  stormy: {
    bg: "bg-gradient-to-b from-rose-50/85 to-white",
    border: "border-rose-300",
    iconColor: "text-rose-600",
    Icon: CloudLightning,
  },
};

function formatShortDate(iso: string): string {
  const [, m, d] = iso.split("-").map(Number);
  const months = [
    "",
    "Jan",
    "Feb",
    "Mar",
    "Apr",
    "May",
    "Jun",
    "Jul",
    "Aug",
    "Sep",
    "Oct",
    "Nov",
    "Dec",
  ];
  return `${months[m]} ${d}`;
}

export function WeatherIcon({
  condition,
  className,
}: {
  condition: WeatherCondition;
  className?: string;
}) {
  const cfg = WEATHER_STYLES[condition];
  const Icon = cfg.Icon;
  return <Icon className={cn(cfg.iconColor, className)} aria-hidden="true" />;
}

export function WeatherCard({
  week,
  selected,
  onSelect,
}: {
  week: WeeklyWeatherCard;
  selected?: boolean;
  onSelect?: () => void;
}) {
  const style = WEATHER_STYLES[week.weather_condition];

  return (
    <button
      type="button"
      onClick={onSelect}
      className={cn(
        "flex flex-col justify-between rounded-2xl border p-4 text-left transition-all cursor-pointer",
        style.bg,
        style.border,
        selected
          ? "ring-2 ring-blue-600 shadow-sm"
          : "hover:shadow-sm hover:-translate-y-0.5"
      )}
    >
      <div>
        <div className="flex items-start justify-between gap-2">
          <div>
            <p className="text-xs font-semibold uppercase tracking-wider text-slate-500">
              Week {week.week_number}
            </p>
            <p className="text-xs text-slate-600 mt-0.5">
              {formatShortDate(week.start_date)} – {formatShortDate(week.end_date)}
            </p>
          </div>
          <WeatherIcon condition={week.weather_condition} className="h-7 w-7 shrink-0" />
        </div>

        <div className="mt-3">
          <Badge variant={week.weather_condition}>
            {week.weather_label} · {week.risk_badge}
          </Badge>
        </div>

        <div className="mt-3.5">
          <p className="text-xs text-slate-500">Projected Closing Cash (P50)</p>
          <p
            className={cn(
              "text-xl font-bold tracking-tight mt-0.5",
              week.projected_closing_balance < 0 ? "text-rose-700" : "text-slate-900"
            )}
          >
            {formatCAD(week.projected_closing_balance)}
          </p>
          <p className="text-[11px] text-slate-500 mt-0.5">
            Range: {formatCAD(week.closing_p10)} to {formatCAD(week.closing_p90)}
          </p>
        </div>
      </div>

      <div className="mt-3.5 pt-3 border-t border-slate-200/70">
        <div className="flex items-center justify-between text-xs">
          <span className="text-slate-600">Any-day shortfall risk</span>
          <span
            className={cn(
              "font-semibold",
              week.shortfall_probability >= 0.3
                ? "text-rose-700"
                : week.shortfall_probability >= 0.15
                ? "text-amber-700"
                : "text-slate-800"
            )}
          >
            {formatPercent(week.shortfall_probability)}
          </span>
        </div>
        {week.primary_risk && (
          <p className="mt-2 text-[11px] leading-snug text-slate-700 bg-white/80 rounded-lg p-2 border border-slate-200/70">
            {week.primary_risk}
          </p>
        )}
      </div>
    </button>
  );
}

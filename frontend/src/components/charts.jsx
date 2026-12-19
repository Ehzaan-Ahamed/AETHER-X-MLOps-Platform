import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Line,
  LineChart,
  PolarAngleAxis,
  PolarGrid,
  Radar,
  RadarChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

const AXIS = { stroke: "#475569", fontSize: 11 };
const GRID = "#1e293b";

const tooltipStyle = {
  contentStyle: {
    background: "rgba(8, 13, 28, 0.95)",
    border: "1px solid rgba(148,163,184,0.2)",
    borderRadius: 12,
    fontSize: 12,
    color: "#e2e8f0",
  },
  labelStyle: { color: "#94a3b8", fontSize: 11 },
};

export function AreaTrend({ data, xKey, series, height = 220, stacked = false, rightAxisKey = null }) {
  return (
    <ResponsiveContainer width="100%" height={height}>
      <AreaChart data={data} margin={{ top: 8, right: rightAxisKey ? 0 : 8, left: -18, bottom: 0 }}>
        <defs>
          {series.map((s) => (
            <linearGradient key={s.key} id={`grad-${s.key}`} x1="0" y1="0" x2="0" y2="1">
              <stop offset="5%" stopColor={s.color} stopOpacity={0.45} />
              <stop offset="95%" stopColor={s.color} stopOpacity={0.02} />
            </linearGradient>
          ))}
        </defs>
        <CartesianGrid stroke={GRID} strokeDasharray="3 3" vertical={false} />
        <XAxis dataKey={xKey} {...AXIS} tickLine={false} />
        <YAxis yAxisId="left" {...AXIS} tickLine={false} axisLine={false} />
        {rightAxisKey && (
          <YAxis yAxisId="right" orientation="right" {...AXIS} tickLine={false} axisLine={false} />
        )}
        <Tooltip {...tooltipStyle} />
        {series.length > 1 && <Legend wrapperStyle={{ fontSize: 11, color: "#94a3b8" }} />}
        {series.map((s) => (
          <Area
            key={s.key}
            yAxisId={rightAxisKey === s.key ? "right" : "left"}
            type="monotone"
            dataKey={s.key}
            name={s.name || s.key}
            stroke={s.color}
            strokeWidth={2}
            fill={`url(#grad-${s.key})`}
            stackId={stacked ? "1" : undefined}
            dot={false}
          />
        ))}
      </AreaChart>
    </ResponsiveContainer>
  );
}

export function LineTrend({ data, xKey, series, height = 220 }) {
  return (
    <ResponsiveContainer width="100%" height={height}>
      <LineChart data={data} margin={{ top: 8, right: 8, left: -18, bottom: 0 }}>
        <CartesianGrid stroke={GRID} strokeDasharray="3 3" vertical={false} />
        <XAxis dataKey={xKey} {...AXIS} tickLine={false} />
        <YAxis {...AXIS} tickLine={false} axisLine={false} />
        <Tooltip {...tooltipStyle} />
        {series.length > 1 && <Legend wrapperStyle={{ fontSize: 11, color: "#94a3b8" }} />}
        {series.map((s) => (
          <Line key={s.key} type="monotone" dataKey={s.key} name={s.name || s.key} stroke={s.color} strokeWidth={2} dot={false} />
        ))}
      </LineChart>
    </ResponsiveContainer>
  );
}

export function Bars({ data, xKey, yKey, height = 240, color = "#22d3ee", layout = "horizontal" }) {
  return (
    <ResponsiveContainer width="100%" height={height}>
      <BarChart data={data} layout={layout} margin={{ top: 8, right: 12, left: layout === "vertical" ? 30 : -18, bottom: 0 }}>
        <CartesianGrid stroke={GRID} strokeDasharray="3 3" vertical={layout === "vertical"} horizontal={layout === "horizontal"} />
        {layout === "vertical" ? (
          <>
            <XAxis type="number" {...AXIS} tickLine={false} />
            <YAxis type="category" dataKey={xKey} {...AXIS} width={110} tickLine={false} />
          </>
        ) : (
          <>
            <XAxis dataKey={xKey} {...AXIS} tickLine={false} />
            <YAxis {...AXIS} tickLine={false} axisLine={false} />
          </>
        )}
        <Tooltip {...tooltipStyle} />
        <Bar dataKey={yKey} radius={[6, 6, 0, 0]} fill={color}>
          {data.map((entry, index) => (
            <Cell key={index} fill={entry.color || color} />
          ))}
        </Bar>
      </BarChart>
    </ResponsiveContainer>
  );
}

export function MetricRadar({ data, series, height = 260 }) {
  return (
    <ResponsiveContainer width="100%" height={height}>
      <RadarChart data={data} outerRadius="72%">
        <PolarGrid stroke={GRID} />
        <PolarAngleAxis dataKey="metric" tick={{ fill: "#94a3b8", fontSize: 11 }} />
        {series.map((s) => (
          <Radar key={s.key} name={s.name} dataKey={s.key} stroke={s.color} fill={s.color} fillOpacity={0.22} />
        ))}
        <Legend wrapperStyle={{ fontSize: 11, color: "#94a3b8" }} />
        <Tooltip {...tooltipStyle} />
      </RadarChart>
    </ResponsiveContainer>
  );
}

export function Heatmap({ columns, matrix }) {
  if (!columns?.length || !matrix?.length) {
    return <p className="py-8 text-center text-sm text-slate-500">Not enough numeric columns for a correlation matrix.</p>;
  }
  const color = (value) => {
    const v = Math.max(-1, Math.min(1, Number(value) || 0));
    if (v >= 0) return `rgba(34, 211, 238, ${0.12 + v * 0.6})`;
    return `rgba(244, 63, 94, ${0.12 + Math.abs(v) * 0.6})`;
  };
  return (
    <div className="overflow-auto">
      <table className="border-separate border-spacing-1 text-[10px]">
        <thead>
          <tr>
            <th />
            {columns.map((column) => (
              <th key={column} className="max-w-[70px] truncate px-1 font-medium text-slate-500" title={column}>
                {column}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {matrix.map((row, rowIndex) => (
            <tr key={rowIndex}>
              <td className="max-w-[110px] truncate pr-2 text-right font-medium text-slate-500" title={columns[rowIndex]}>
                {columns[rowIndex]}
              </td>
              {row.map((value, columnIndex) => (
                <td
                  key={columnIndex}
                  className="h-7 w-10 rounded text-center text-[10px] font-medium text-slate-100"
                  style={{ background: color(value) }}
                  title={`${columns[rowIndex]} ↔ ${columns[columnIndex]}: ${Number(value).toFixed(3)}`}
                >
                  {Number(value).toFixed(1)}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

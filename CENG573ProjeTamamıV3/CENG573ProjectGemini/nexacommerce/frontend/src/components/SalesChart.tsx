import React from 'react';

interface SalesChartPoint {
  date: string;
  revenue: number;
  orders: number;
}

export const SalesChart: React.FC<{
  data: SalesChartPoint[];
  statusDistribution?: Record<string, number>;
}> = ({ data, statusDistribution }) => {
  const maxRevenue = Math.max(100, ...data.map((d) => d.revenue));
  const distEntries = Object.entries(statusDistribution || {});
  const totalDist = Math.max(1, distEntries.reduce((acc, [, count]) => acc + count, 0));

  return (
    <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
      <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm lg:col-span-2">
        <div className="mb-4 flex items-center justify-between">
          <div>
            <h3 className="text-sm font-bold text-slate-900">14-Day Revenue Performance</h3>
            <p className="text-xs text-slate-500">Captured &amp; fulfilled daily gross volume (USD)</p>
          </div>
        </div>
        {data.length === 0 ? (
          <p className="py-12 text-center text-sm text-slate-400">No daily revenue records available yet.</p>
        ) : (
          <div className="h-52 w-full">
            <svg viewBox="0 0 640 200" className="h-full w-full overflow-visible" role="img" aria-label="Sales revenue bar chart">
              {[0, 0.25, 0.5, 0.75, 1].map((tick) => {
                const y = 170 - tick * 145;
                return (
                  <g key={tick}>
                    <line x1={44} y1={y} x2={630} y2={y} stroke="#e2e8f0" strokeDasharray="3 3" />
                    <text x={38} y={y + 4} textAnchor="end" className="fill-slate-400 text-[10px]">
                      ${Math.round(maxRevenue * tick)}
                    </text>
                  </g>
                );
              })}
              {data.map((pt, idx) => {
                const slotWidth = 576 / Math.max(1, data.length);
                const barWidth = Math.min(28, slotWidth * 0.62);
                const x = 52 + idx * slotWidth + (slotWidth - barWidth) / 2;
                const barHeight = Math.max(4, (pt.revenue / maxRevenue) * 145);
                const y = 170 - barHeight;
                return (
                  <g key={pt.date}>
                    <rect
                      x={x}
                      y={y}
                      width={barWidth}
                      height={barHeight}
                      rx={5}
                      className="fill-indigo-600 hover:fill-indigo-500 transition-colors"
                    >
                      <title>{`${pt.date}: $${pt.revenue.toFixed(2)} (${pt.orders} orders)`}</title>
                    </rect>
                    <text
                      x={x + barWidth / 2}
                      y={188}
                      textAnchor="middle"
                      className="fill-slate-500 text-[9px]"
                    >
                      {pt.date.slice(5)}
                    </text>
                  </g>
                );
              })}
            </svg>
          </div>
        )}
      </div>

      <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
        <h3 className="text-sm font-bold text-slate-900">Order Status Distribution</h3>
        <p className="mb-4 text-xs text-slate-500">Breakdown across order lifecycle states</p>
        <div className="space-y-3">
          {distEntries.length === 0 ? (
            <p className="text-xs text-slate-400">No orders recorded.</p>
          ) : (
            distEntries.map(([st, count]) => {
              const pct = Math.round((count / totalDist) * 100);
              return (
                <div key={st}>
                  <div className="mb-1 flex justify-between text-xs">
                    <span className="font-medium capitalize text-slate-700">{st.replace(/_/g, ' ')}</span>
                    <span className="font-semibold text-slate-900">
                      {count} ({pct}%)
                    </span>
                  </div>
                  <svg
                    aria-hidden="true"
                    viewBox="0 0 100 8"
                    preserveAspectRatio="none"
                    className="h-2 w-full overflow-hidden rounded-full bg-slate-100"
                  >
                    <rect
                      x={0}
                      y={0}
                      width={Math.max(4, pct)}
                      height={8}
                      rx={4}
                      className="fill-indigo-600"
                    />
                  </svg>
                </div>
              );
            })
          )}
        </div>
      </div>
    </div>
  );
};

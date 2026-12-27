import React, { useEffect, useRef } from 'react';
import { AlertTriangle, ChevronLeft, ChevronRight, Inbox, Loader2, X } from 'lucide-react';

export const LoadingSpinner: React.FC<{ label?: string }> = ({ label = 'Loading data...' }) => (
  <div className="flex flex-col items-center justify-center py-14 text-slate-600" role="status">
    <Loader2 className="w-8 h-8 animate-spin text-indigo-600 mb-2.5" />
    <span className="text-sm font-medium">{label}</span>
  </div>
);

export const ErrorState: React.FC<{ message: string; onRetry?: () => void }> = ({ message, onRetry }) => (
  <div className="rounded-2xl border border-red-200 bg-red-50 p-6 text-center my-4" role="alert">
    <AlertTriangle className="w-8 h-8 text-red-600 mx-auto mb-2" />
    <p className="text-sm font-semibold text-red-900 mb-1">Unable to complete request</p>
    <p className="text-sm text-red-700 mb-4">{message}</p>
    {onRetry && (
      <button
        type="button"
        onClick={onRetry}
        className="rounded-lg bg-red-600 px-4 py-2 text-xs font-semibold text-white hover:bg-red-700"
      >
        Try Again
      </button>
    )}
  </div>
);

export const EmptyState: React.FC<{
  title: string;
  description: string;
  action?: React.ReactNode;
}> = ({ title, description, action }) => (
  <div className="rounded-2xl border border-dashed border-slate-300 bg-white p-10 text-center">
    <Inbox className="w-10 h-10 text-slate-400 mx-auto mb-3" />
    <h3 className="text-base font-semibold text-slate-900 mb-1">{title}</h3>
    <p className="text-sm text-slate-500 max-w-md mx-auto mb-5">{description}</p>
    {action}
  </div>
);

export const PaginationControls: React.FC<{
  page: number;
  totalPages: number;
  onPageChange: (page: number) => void;
}> = ({ page, totalPages, onPageChange }) => {
  if (totalPages <= 1) return null;
  return (
    <nav aria-label="Pagination" className="flex items-center justify-center gap-2 mt-8">
      <button
        type="button"
        disabled={page <= 1}
        onClick={() => onPageChange(page - 1)}
        className="inline-flex items-center gap-1 rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-40"
      >
        <ChevronLeft className="w-4 h-4" /> Previous
      </button>
      <span className="px-3 py-1.5 text-sm font-medium text-slate-700">
        Page <strong className="text-slate-900">{page}</strong> of{' '}
        <strong className="text-slate-900">{totalPages}</strong>
      </span>
      <button
        type="button"
        disabled={page >= totalPages}
        onClick={() => onPageChange(page + 1)}
        className="inline-flex items-center gap-1 rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-40"
      >
        Next <ChevronRight className="w-4 h-4" />
      </button>
    </nav>
  );
};

export const ModalDialog: React.FC<{
  open: boolean;
  title: string;
  onClose: () => void;
  children: React.ReactNode;
}> = ({ open, title, onClose, children }) => {
  const dialogRef = useRef<HTMLDialogElement | null>(null);

  useEffect(() => {
    const dialog = dialogRef.current;
    if (!dialog) return;
    if (open && !dialog.open) {
      if (typeof dialog.showModal === 'function') {
        dialog.showModal();
      } else {
        dialog.setAttribute('open', 'true');
      }
    } else if (!open && dialog.open) {
      if (typeof dialog.close === 'function') {
        dialog.close();
      } else {
        dialog.removeAttribute('open');
      }
    }
  }, [open]);

  return (
    <dialog
      ref={dialogRef}
      onClose={onClose}
      aria-labelledby="modal-dialog-heading"
      className="m-auto w-full max-w-lg rounded-2xl border border-slate-200 bg-white p-0 shadow-2xl"
    >
      <div className="flex items-center justify-between border-b border-slate-200 px-6 py-4">
        <h2 id="modal-dialog-heading" className="text-lg font-bold text-slate-900">
          {title}
        </h2>
        <button
          type="button"
          onClick={onClose}
          aria-label="Close modal"
          className="rounded-lg p-1.5 text-slate-500 hover:bg-slate-100 hover:text-slate-800"
        >
          <X className="w-5 h-5" />
        </button>
      </div>
      <div className="p-6">{children}</div>
    </dialog>
  );
};

export const ResponsiveTable: React.FC<{
  label: string;
  children: React.ReactNode;
}> = ({ label, children }) => (
  <div
    tabIndex={0}
    role="region"
    aria-label={label}
    className="overflow-x-auto rounded-xl border border-slate-200 bg-white shadow-xs focus:outline-2 focus:outline-indigo-600"
  >
    <table className="min-w-full divide-y divide-slate-200 text-sm">{children}</table>
  </div>
);

export const StatusBadge: React.FC<{ status: string }> = ({ status }) => {
  const normalized = status.toLowerCase();
  let palette = 'bg-slate-100 text-slate-800';
  if (['paid', 'succeeded', 'delivered', 'active', 'approved', 'resolved', 'completed'].includes(normalized)) {
    palette = 'bg-emerald-100 text-emerald-800';
  } else if (['pending', 'pending_payment', 'processing', 'shipped', 'in_progress', 'requested', 'open'].includes(normalized)) {
    palette = 'bg-amber-100 text-amber-900';
  } else if (['canceled', 'failed', 'rejected', 'inactive', 'locked'].includes(normalized)) {
    palette = 'bg-red-100 text-red-800';
  } else if (['refunded', 'partially_refunded', 'return_requested', 'returned'].includes(normalized)) {
    palette = 'bg-purple-100 text-purple-800';
  }
  return (
    <span className={`inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-semibold ${palette}`}>
      {status.replace(/_/g, ' ')}
    </span>
  );
};

export const DashboardBarChart: React.FC<{
  data: Array<{ date: string; revenue: number }>;
}> = ({ data }) => {
  if (!data || data.length === 0) {
    return <p className="text-sm text-slate-500 py-8 text-center">No settled revenue data recorded yet.</p>;
  }
  const maxVal = Math.max(...data.map((d) => d.revenue), 1);

  return (
    <div className="pt-2">
      <svg
        viewBox={`0 0 ${data.length * 56} 180`}
        className="w-full h-44 overflow-visible"
        role="img"
        aria-label="Daily revenue chart"
      >
        {data.map((item, idx) => {
          const barHeight = Math.max(8, Math.round((item.revenue / maxVal) * 130));
          const x = idx * 56 + 10;
          const y = 145 - barHeight;
          return (
            <g key={item.date}>
              <rect
                x={x}
                y={y}
                width={34}
                height={barHeight}
                rx={6}
                className="fill-indigo-600 hover:fill-indigo-500 transition-colors"
              />
              <text x={x + 17} y={y - 6} textAnchor="middle" className="fill-slate-700 text-[10px] font-semibold">
                ${Math.round(item.revenue)}
              </text>
              <text x={x + 17} y={164} textAnchor="middle" className="fill-slate-500 text-[10px]">
                {item.date.slice(5)}
              </text>
            </g>
          );
        })}
      </svg>
    </div>
  );
};

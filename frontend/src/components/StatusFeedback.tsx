import React from 'react';
import type { ToastNotice } from '../types/api';

export const ToastStack: React.FC<{
  toasts: ToastNotice[];
  onDismiss: (id: string) => void;
}> = ({ toasts, onDismiss }) => {
  if (toasts.length === 0) return null;

  return (
    <div
      aria-live="polite"
      aria-label="Notifications"
      className="fixed bottom-4 right-4 z-50 flex flex-col gap-2 max-w-sm w-full pointer-events-none"
    >
      {toasts.map((toast) => {
        const toneClasses =
          toast.tone === 'success'
            ? 'bg-verified-container border-verified text-on-verified-container'
            : toast.tone === 'error'
            ? 'bg-contradiction-container border-contradiction text-on-contradiction-container'
            : toast.tone === 'warning'
            ? 'bg-warning-container border-warning text-on-warning-container'
            : 'bg-light-surface-container dark:bg-dark-surface-container border-cyan-accent text-light-on-surface dark:text-dark-on-surface';

        return (
          <div
            key={toast.id}
            role="status"
            className={`pointer-events-auto p-3.5 rounded-sm border shadow-md flex items-start justify-between gap-3 ${toneClasses}`}
          >
            <div className="min-w-0">
              <p className="font-label text-label-md">{toast.title}</p>
              <p className="font-body text-body-sm opacity-90 mt-0.5">{toast.message}</p>
            </div>
            <button
              type="button"
              onClick={() => onDismiss(toast.id)}
              aria-label="Dismiss notification"
              className="p-0.5 opacity-80 hover:opacity-100 shrink-0"
            >
              <span className="material-symbols-outlined text-[16px]" aria-hidden="true">
                close
              </span>
            </button>
          </div>
        );
      })}
    </div>
  );
};

export const LoadingPanel: React.FC<{ label?: string }> = ({
  label = 'Loading investigation records...',
}) => (
  <div
    role="status"
    aria-live="polite"
    className="p-8 rounded-sm border border-light-outline-variant dark:border-dark-outline-variant bg-light-surface-container-low dark:bg-dark-surface-container-low flex items-center justify-center gap-3"
  >
    <span
      className="w-4 h-4 rounded-full border-2 border-cyan-accent border-t-transparent animate-spin"
      aria-hidden="true"
    />
    <span className="font-mono text-mono-sm text-light-on-surface-variant dark:text-dark-on-surface-variant">
      {label}
    </span>
  </div>
);

export const ErrorBanner: React.FC<{
  message: string;
  onRetry?: () => void;
  onDismiss?: () => void;
}> = ({ message, onRetry, onDismiss }) => (
  <div
    role="alert"
    className="p-3.5 rounded-sm bg-contradiction-container/40 border border-contradiction text-on-contradiction-container flex flex-wrap items-center justify-between gap-3"
  >
    <div className="flex items-center gap-2 min-w-0">
      <span className="material-symbols-outlined text-[18px] shrink-0" aria-hidden="true">
        error
      </span>
      <span className="font-body text-body-sm">{message}</span>
    </div>
    <div className="flex items-center gap-2 shrink-0">
      {onRetry && (
        <button
          type="button"
          onClick={onRetry}
          className="px-2.5 py-1 rounded-sm border border-contradiction font-label text-label-sm hover:bg-contradiction/20"
        >
          Retry
        </button>
      )}
      {onDismiss && (
        <button
          type="button"
          onClick={onDismiss}
          aria-label="Dismiss error"
          className="p-0.5 hover:opacity-80"
        >
          <span className="material-symbols-outlined text-[16px]" aria-hidden="true">
            close
          </span>
        </button>
      )}
    </div>
  </div>
);

export const EmptyStatePanel: React.FC<{
  icon?: string;
  title: string;
  description: string;
  actionLabel?: string;
  onAction?: () => void;
}> = ({ icon = 'folder_open', title, description, actionLabel, onAction }) => (
  <div className="p-10 rounded-sm border border-light-outline-variant dark:border-dark-outline-variant bg-light-surface-container-low dark:bg-dark-surface-container-low text-center flex flex-col items-center gap-2.5">
    <span
      className="material-symbols-outlined text-[28px] text-light-on-surface-variant dark:text-dark-on-surface-variant"
      aria-hidden="true"
    >
      {icon}
    </span>
    <h3 className="font-title text-title-md text-light-on-surface dark:text-dark-on-surface">
      {title}
    </h3>
    <p className="font-body text-body-sm text-light-on-surface-variant dark:text-dark-on-surface-variant max-w-md">
      {description}
    </p>
    {actionLabel && onAction && (
      <button
        type="button"
        onClick={onAction}
        className="mt-2 px-3.5 py-1.5 rounded-sm bg-light-primary dark:bg-dark-primary text-light-on-primary dark:text-dark-on-primary font-label text-label-md"
      >
        {actionLabel}
      </button>
    )}
  </div>
);

export const PendingAnalysisBadge: React.FC<{ label?: string }> = ({
  label = 'Pending AI Engine',
}) => (
  <span className="inline-flex items-center gap-1.5 px-2 py-0.5 rounded-sm bg-warning-container/60 border border-warning/40 text-on-warning-container font-mono text-mono-sm whitespace-nowrap">
    <span className="w-1.5 h-1.5 rounded-full bg-warning" />
    <span>{label}</span>
  </span>
);

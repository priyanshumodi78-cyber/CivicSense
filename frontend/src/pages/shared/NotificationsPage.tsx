import { useCallback, useEffect, useState } from 'react';
import { Bell, CheckCheck, CheckCircle2 } from 'lucide-react';
import { Link } from 'react-router-dom';

import { notificationsApi } from '@/api/services';
import { EmptyState, LoadingSkeleton } from '@/components/common/UI';
import { useAuth } from '@/context/AuthContext';
import { useToast } from '@/context/ToastContext';
import type { NotificationItem, PortalType } from '@/types/api';
import { formatDateTime } from '@/utils/formatters';

export function NotificationsPage({ portal }: { portal: PortalType }) {
  const { refreshUnreadCount } = useAuth();
  const { showToast } = useToast();
  const [items, setItems] = useState<NotificationItem[]>([]);
  const [unreadOnly, setUnreadOnly] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await notificationsApi.list(unreadOnly);
      setItems(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load notifications.');
    } finally {
      setLoading(false);
    }
  }, [unreadOnly]);

  useEffect(() => {
    void load();
  }, [load]);

  async function handleMarkRead(id: string) {
    try {
      const updated = await notificationsApi.markRead(id);
      setItems((prev) =>
        unreadOnly
          ? prev.filter((item) => item.id !== id)
          : prev.map((item) => (item.id === id ? updated : item)),
      );
      await refreshUnreadCount();
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Could not update notification.', 'error');
    }
  }

  async function handleMarkAllRead() {
    try {
      const res = await notificationsApi.markAllRead();
      showToast(`Marked ${res.updated_count} notification(s) as read.`, 'success');
      await load();
      await refreshUnreadCount();
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Could not mark all as read.', 'error');
    }
  }

  const unreadCount = items.filter((i) => !i.is_read).length;
  const issuePrefix = portal === 'government' ? '/government/complaints' : '/citizen/complaints';

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-navy-900">Notifications</h1>
          <p className="mt-1 text-sm text-slate-600">
            In-app updates for your civic issue activity. No external SMS/email sent.
          </p>
        </div>

        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => setUnreadOnly((prev) => !prev)}
            className={`rounded-lg border px-3 py-2 text-sm font-medium transition ${
              unreadOnly
                ? 'border-brand-600 bg-brand-50 text-brand-700'
                : 'border-slate-300 bg-white text-slate-700 hover:bg-slate-50'
            }`}
          >
            {unreadOnly ? 'Showing unread' : 'Unread only'}
          </button>
          <button
            type="button"
            disabled={unreadCount === 0}
            onClick={() => void handleMarkAllRead()}
            className="inline-flex items-center gap-1.5 rounded-lg bg-navy-900 px-3.5 py-2 text-sm font-medium text-white transition hover:bg-navy-800 disabled:cursor-not-allowed disabled:opacity-40"
          >
            <CheckCheck className="h-4 w-4" />
            Mark all read
          </button>
        </div>
      </div>

      {error && (
        <div className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800">
          {error}
        </div>
      )}

      {loading ? (
        <LoadingSkeleton rows={4} />
      ) : items.length === 0 ? (
        <EmptyState
          icon={<Bell className="h-6 w-6" />}
          title={unreadOnly ? 'All caught up' : 'No notifications yet'}
          description={
            unreadOnly
              ? 'You have no unread notifications right now.'
              : 'Updates about issue routing, assignments, and status transitions will appear here.'
          }
        />
      ) : (
        <div className="divide-y divide-slate-200 overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm">
          {items.map((item) => (
            <div
              key={item.id}
              className={`flex flex-wrap items-start justify-between gap-4 px-5 py-4 transition ${
                item.is_read ? 'bg-white' : 'bg-brand-50/40'
              }`}
            >
              <div className="min-w-0 flex-1 space-y-1">
                <div className="flex items-center gap-2">
                  {!item.is_read && (
                    <span className="inline-block h-2 w-2 rounded-full bg-civic-600" />
                  )}
                  <p className="text-sm font-semibold text-navy-900">{item.title}</p>
                </div>
                <p className="text-sm text-slate-600">{item.message}</p>
                <div className="flex flex-wrap items-center gap-3 pt-1 text-xs text-slate-500">
                  <span>{formatDateTime(item.created_at)}</span>
                  {item.issue_id && (
                    <Link
                      to={`${issuePrefix}/${item.issue_id}`}
                      className="font-medium text-brand-700 hover:underline"
                    >
                      View complaint
                    </Link>
                  )}
                </div>
              </div>

              {!item.is_read && (
                <button
                  type="button"
                  onClick={() => void handleMarkRead(item.id)}
                  className="inline-flex items-center gap-1 rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700 transition hover:bg-slate-50"
                >
                  <CheckCircle2 className="h-3.5 w-3.5" />
                  Mark read
                </button>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

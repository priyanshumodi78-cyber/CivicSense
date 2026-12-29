import { useCallback, useEffect, useState } from 'react';
import { AlertCircle, CheckCircle2, RefreshCw, ShieldAlert, Sparkles } from 'lucide-react';

import { mlApi } from '@/api/ml';
import { categoriesApi } from '@/api/services';
import { useToast } from '@/context/ToastContext';
import type { IssueCategory, IssueSeverity } from '@/types/api';
import type { IssuePrediction, PredictionReviewDecision } from '@/types/ml';
import { formatDateTime, SEVERITY_LABELS } from '@/utils/formatters';

function formatConfidence(value: string | number | null | undefined): string {
  if (value === null || value === undefined) return 'Unavailable';
  const num = Number(value);
  if (Number.isNaN(num)) return 'Unavailable';
  return `${Math.round(num * 100)}% (uncalibrated)`;
}

export function AIPredictionCard({
  issueId,
  mode,
  submittedCategory,
  submittedSeverity,
}: {
  issueId: string;
  mode: 'citizen' | 'government';
  submittedCategory: string | null;
  submittedSeverity: IssueSeverity;
}) {
  const { showToast } = useToast();
  const [prediction, setPrediction] = useState<IssuePrediction | null>(null);
  const [historyCount, setHistoryCount] = useState(0);
  const [loading, setLoading] = useState(true);
  const [running, setRunning] = useState(false);

  // Human review state (government officials only)
  const [categories, setCategories] = useState<IssueCategory[]>([]);
  const [decision, setDecision] = useState<PredictionReviewDecision>('accepted');
  const [reviewedCategoryId, setReviewedCategoryId] = useState<number | ''>('');
  const [reviewedSeverity, setReviewedSeverity] = useState<IssueSeverity | ''>('');
  const [reviewNotes, setReviewNotes] = useState('');
  const [submittingReview, setSubmittingReview] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const data = await mlApi.getPredictions(issueId);
      setPrediction(data.latest);
      setHistoryCount(data.history.length);
    } catch {
      setPrediction(null);
    } finally {
      setLoading(false);
    }
  }, [issueId]);

  useEffect(() => {
    void load();
    if (mode === 'government') {
      void categoriesApi.list().then(setCategories).catch(() => {});
    }
  }, [load, mode]);

  async function handleRunPrediction() {
    setRunning(true);
    try {
      const created = await mlApi.runPrediction(issueId);
      setPrediction(created);
      setHistoryCount((prev) => prev + 1);
      showToast('AI analysis completed.', 'success');
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Unable to run AI prediction.', 'error');
    } finally {
      setRunning(false);
    }
  }

  async function handleSubmitReview() {
    if (!prediction) return;
    if (decision === 'corrected' && reviewedCategoryId === '' && reviewedSeverity === '') {
      showToast('Select a corrected category or severity before saving.', 'error');
      return;
    }
    setSubmittingReview(true);
    try {
      const updated = await mlApi.reviewPrediction(prediction.id, {
        decision,
        reviewed_category_id: reviewedCategoryId === '' ? null : Number(reviewedCategoryId),
        reviewed_severity: reviewedSeverity === '' ? null : reviewedSeverity,
        notes: reviewNotes.trim() || undefined,
      });
      setPrediction(updated);
      setReviewNotes('');
      showToast(`Human review recorded (${decision}).`, 'success');
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Failed to save review.', 'error');
    } finally {
      setSubmittingReview(false);
    }
  }

  const isDevBaseline = prediction?.prediction_mode === 'development_baseline';

  return (
    <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="flex items-center gap-2 text-sm font-semibold tracking-wider text-slate-500 uppercase">
          <Sparkles className="h-4 w-4 text-brand-600" />
          AI Assessment
        </h2>
        <button
          type="button"
          disabled={running}
          onClick={() => void handleRunPrediction()}
          className="inline-flex items-center gap-1 rounded-lg border border-slate-200 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 transition hover:bg-slate-50 disabled:opacity-50"
        >
          <RefreshCw className={`h-3 w-3 ${running ? 'animate-spin' : ''}`} />
          {prediction ? 'Re-run' : 'Analyze'}
        </button>
      </div>

      <div className="mt-3 rounded-xl border border-amber-200 bg-amber-50 px-3 py-2 text-xs font-medium text-amber-900">
        AI-generated suggestion – pending human verification. This never automatically changes
        official complaint status or department assignment.
      </div>

      {loading ? (
        <div className="mt-4 h-20 animate-pulse rounded-xl bg-slate-100" />
      ) : !prediction ? (
        <div className="mt-4 rounded-xl border border-dashed border-slate-200 p-4 text-xs text-slate-500">
          No AI assessment has been recorded yet. Click <strong>Analyze</strong> to run the hybrid
          pipeline.
        </div>
      ) : (
        <div className="mt-4 space-y-4 text-sm">
          {isDevBaseline && (
            <div className="flex items-start gap-2 rounded-xl border border-brand-200 bg-brand-50 px-3 py-2 text-xs text-navy-900">
              <ShieldAlert className="mt-0.5 h-3.5 w-3.5 shrink-0 text-brand-600" />
              <span>
                Running in <strong>development baseline mode</strong> (no trained production
                checkpoint configured yet).
              </span>
            </div>
          )}

          <div className="grid gap-3 sm:grid-cols-2">
            <div className="rounded-xl bg-slate-50 p-3">
              <p className="text-[11px] font-medium text-slate-500 uppercase">Suggested Category</p>
              <p className="mt-0.5 font-semibold text-navy-900">
                {prediction.predicted_category || 'Unavailable'}
              </p>
              {mode === 'government' && (
                <p className="mt-0.5 text-[11px] text-slate-500">
                  Citizen submitted: {submittedCategory || '—'}
                </p>
              )}
            </div>

            <div className="rounded-xl bg-slate-50 p-3">
              <p className="text-[11px] font-medium text-slate-500 uppercase">Suggested Severity</p>
              <p className="mt-0.5 font-semibold text-navy-900">
                {prediction.predicted_severity
                  ? SEVERITY_LABELS[prediction.predicted_severity]
                  : 'Unavailable'}
                {prediction.severity_uncertainty && (
                  <span className="ml-1.5 text-[11px] font-normal text-slate-500">
                    ({prediction.severity_uncertainty} uncertainty)
                  </span>
                )}
              </p>
              {mode === 'government' && (
                <p className="mt-0.5 text-[11px] text-slate-500">
                  Citizen estimate: {SEVERITY_LABELS[submittedSeverity]}
                </p>
              )}
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2 text-xs text-slate-600">
            <span className="rounded-full border border-slate-200 bg-slate-50 px-2.5 py-0.5">
              Status: <strong className="text-navy-900">{prediction.prediction_status}</strong>
            </span>
            <span className="rounded-full border border-slate-200 bg-slate-50 px-2.5 py-0.5">
              Confidence:{' '}
              <strong className="text-navy-900">
                {formatConfidence(prediction.overall_confidence)}
              </strong>
            </span>
            <span className="rounded-full border border-slate-200 bg-slate-50 px-2.5 py-0.5">
              Review: <strong className="text-navy-900">{prediction.review_status}</strong>
            </span>
          </div>

          {prediction.explanation && (
            <p className="rounded-xl border border-slate-100 bg-slate-50/70 p-3 text-xs leading-relaxed text-slate-600">
              {prediction.explanation}
            </p>
          )}

          {mode === 'government' && (
            <>
              <div className="grid gap-3 border-t border-slate-100 pt-3 text-xs sm:grid-cols-2">
                <div className="rounded-xl border border-slate-200 p-3">
                  <p className="font-semibold text-navy-900">Vision Model</p>
                  <p className="mt-1 text-slate-600">
                    {prediction.image_prediction?.category || 'No classification'} (
                    {prediction.image_prediction?.status || 'n/a'})
                  </p>
                  <p className="mt-0.5 font-mono text-[11px] text-slate-400">
                    {prediction.image_prediction?.model_version || '—'}
                  </p>
                </div>
                <div className="rounded-xl border border-slate-200 p-3">
                  <p className="font-semibold text-navy-900">NLP Model</p>
                  <p className="mt-1 text-slate-600">
                    {prediction.text_prediction?.category || 'No classification'} (
                    {prediction.text_prediction?.status || 'n/a'})
                  </p>
                  <p className="mt-0.5 font-mono text-[11px] text-slate-400">
                    {prediction.text_prediction?.model_version || '—'}
                  </p>
                </div>
              </div>

              <div className="space-y-3 border-t border-slate-100 pt-3">
                <p className="text-xs font-semibold tracking-wide text-slate-500 uppercase">
                  Human Verification Decision
                </p>
                <div className="grid gap-2 sm:grid-cols-3">
                  {(['accepted', 'corrected', 'rejected'] as PredictionReviewDecision[]).map(
                    (opt) => (
                      <button
                        key={opt}
                        type="button"
                        onClick={() => setDecision(opt)}
                        className={`rounded-lg border px-2.5 py-1.5 text-xs font-semibold capitalize transition ${
                          decision === opt
                            ? 'border-navy-900 bg-navy-900 text-white'
                            : 'border-slate-300 bg-white text-slate-700 hover:bg-slate-50'
                        }`}
                      >
                        {opt}
                      </button>
                    ),
                  )}
                </div>

                {decision === 'corrected' && (
                  <div className="grid gap-2 sm:grid-cols-2">
                    <select
                      value={reviewedCategoryId}
                      onChange={(e) =>
                        setReviewedCategoryId(e.target.value ? Number(e.target.value) : '')
                      }
                      className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs"
                    >
                      <option value="">Verified category (optional)</option>
                      {categories.map((cat) => (
                        <option key={cat.id} value={cat.id}>
                          {cat.name}
                        </option>
                      ))}
                    </select>
                    <select
                      value={reviewedSeverity}
                      onChange={(e) =>
                        setReviewedSeverity(e.target.value as IssueSeverity | '')
                      }
                      className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs"
                    >
                      <option value="">Verified severity (optional)</option>
                      <option value="low">Low</option>
                      <option value="medium">Medium</option>
                      <option value="high">High</option>
                      <option value="critical">Critical</option>
                    </select>
                  </div>
                )}

                <textarea
                  rows={2}
                  value={reviewNotes}
                  onChange={(e) => setReviewNotes(e.target.value)}
                  placeholder="Optional verification notes…"
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-xs outline-none focus:border-civic-600"
                />
                <button
                  type="button"
                  disabled={submittingReview}
                  onClick={() => void handleSubmitReview()}
                  className="inline-flex items-center gap-1.5 rounded-lg bg-civic-600 px-3.5 py-2 text-xs font-semibold text-white transition hover:bg-civic-700 disabled:opacity-50"
                >
                  <CheckCircle2 className="h-3.5 w-3.5" />
                  {submittingReview ? 'Saving…' : 'Save Human Review'}
                </button>
              </div>

              {prediction.review_logs.length > 0 && (
                <div className="space-y-2 border-t border-slate-100 pt-3">
                  <p className="text-[11px] font-semibold tracking-wide text-slate-500 uppercase">
                    Review Audit Trail
                  </p>
                  {prediction.review_logs.map((log) => (
                    <div key={log.id} className="rounded-lg bg-slate-50 px-3 py-2 text-xs">
                      <span className="font-semibold capitalize text-navy-900">{log.decision}</span>
                      {log.reviewed_category_name && ` · ${log.reviewed_category_name}`}
                      {log.reviewed_severity && ` · ${SEVERITY_LABELS[log.reviewed_severity]}`}
                      {log.notes && <p className="mt-0.5 text-slate-600">{log.notes}</p>}
                      <p className="mt-0.5 text-[10px] text-slate-400">
                        {formatDateTime(log.created_at)}
                      </p>
                    </div>
                  ))}
                </div>
              )}
            </>
          )}

          <p className="flex items-center gap-1 text-[11px] text-slate-400">
            <AlertCircle className="h-3 w-3" />
            Engine {prediction.model_version} · {formatDateTime(prediction.created_at)}
            {historyCount > 1 ? ` · ${historyCount} historical runs` : ''}
          </p>
        </div>
      )}
    </section>
  );
}

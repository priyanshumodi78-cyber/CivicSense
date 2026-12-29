import type { IssueSeverity } from '@/types/api';

export type PredictionReviewDecision = 'accepted' | 'corrected' | 'rejected';

export interface ModalityPrediction {
  status: string;
  mode: string;
  category?: string | null;
  confidence?: number | null;
  model_version?: string;
  matched_terms?: string[];
  urgency_indicators?: string[];
  quality?: {
    format: string;
    width: number;
    height: number;
    mean_brightness: number;
    is_low_light: boolean;
    is_overexposed: boolean;
    is_low_contrast: boolean;
  } | null;
  warnings?: string[];
  error?: string | null;
}

export interface PredictionReviewLog {
  id: string;
  prediction_id: string;
  issue_id: string;
  decision: PredictionReviewDecision;
  reviewed_category_id: number | null;
  reviewed_category_name: string | null;
  reviewed_severity: IssueSeverity | null;
  notes: string | null;
  reviewed_by: string;
  created_at: string;
}

export interface IssuePrediction {
  id: string;
  issue_id: string;
  predicted_category_id: number | null;
  predicted_category: string | null;
  predicted_severity: IssueSeverity | null;
  severity_uncertainty: string | null;
  overall_confidence: string | null;
  model_version: string;
  prediction_mode: 'trained' | 'development_baseline' | 'unavailable';
  prediction_status: 'pending' | 'completed' | 'partial' | 'failed' | 'unavailable';
  explanation: string | null;
  requires_human_review: boolean;
  is_latest: boolean;
  review_status: 'pending' | PredictionReviewDecision;
  reviewed_category_id: number | null;
  reviewed_category: string | null;
  reviewed_severity: IssueSeverity | null;
  reviewed_by: string | null;
  review_notes: string | null;
  reviewed_at: string | null;
  image_prediction: ModalityPrediction | null;
  text_prediction: ModalityPrediction | null;
  error_message: string | null;
  review_logs: PredictionReviewLog[];
  created_at: string;
  updated_at: string;
}

export interface IssuePredictionsListResponse {
  latest: IssuePrediction | null;
  history: IssuePrediction[];
}

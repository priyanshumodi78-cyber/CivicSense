import { apiClient } from '@/api/client';
import type { IssueSeverity } from '@/types/api';
import type {
  IssuePrediction,
  IssuePredictionsListResponse,
  PredictionReviewDecision,
} from '@/types/ml';

export const mlApi = {
  async getPredictions(issueId: string): Promise<IssuePredictionsListResponse> {
    const { data } = await apiClient.get<IssuePredictionsListResponse>(
      `/ml/predictions/${issueId}`,
    );
    return data;
  },

  async runPrediction(issueId: string): Promise<IssuePrediction> {
    const { data } = await apiClient.post<IssuePrediction>(`/ml/predict/${issueId}`);
    return data;
  },

  async reviewPrediction(
    predictionId: string,
    payload: {
      decision: PredictionReviewDecision;
      reviewed_category_id?: number | null;
      reviewed_severity?: IssueSeverity | null;
      notes?: string;
    },
  ): Promise<IssuePrediction> {
    const { data } = await apiClient.post<IssuePrediction>(
      `/ml/predictions/${predictionId}/review`,
      payload,
    );
    return data;
  },
};

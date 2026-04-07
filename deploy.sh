#!/bin/bash
# =============================================================================
# Deploy macro_news_agent_api to Cloud Run
# =============================================================================
# Usage: bash deploy.sh
# Prerequisites: gcloud CLI authenticated with appropriate permissions
# =============================================================================

set -e

PROJECT_ID="tokyo-vigil-490600-m4"
REGION="us-central1"
SERVICE_NAME="macro-news-agent-api"
ALLOWED_EMAIL="test@gmail.com"

echo "=========================================="
echo "Deploying ${SERVICE_NAME} to Cloud Run"
echo "Project:  ${PROJECT_ID}"
echo "Region:   ${REGION}"
echo "=========================================="

# Step 1: Deploy to Cloud Run (builds from source using Dockerfile)
echo ""
echo "[1/3] Building and deploying to Cloud Run..."
gcloud run deploy "${SERVICE_NAME}" \
  --source . \
  --project "${PROJECT_ID}" \
  --region "${REGION}" \
  --no-allow-unauthenticated \
  --set-env-vars="GOOGLE_CLOUD_PROJECT=${PROJECT_ID},GOOGLE_CLOUD_LOCATION=${REGION},ALLOWED_EMAIL=${ALLOWED_EMAIL}" \
  --memory=512Mi \
  --timeout=300 \
  --max-instances=5

# Step 2: Grant the allowed user permission to invoke the service
echo ""
echo "[2/3] Granting Cloud Run Invoker role to ${ALLOWED_EMAIL}..."
gcloud run services add-iam-policy-binding "${SERVICE_NAME}" \
  --project "${PROJECT_ID}" \
  --region "${REGION}" \
  --member="user:${ALLOWED_EMAIL}" \
  --role="roles/run.invoker"

# Step 3: Get the service URL
echo ""
echo "[3/3] Retrieving service URL..."
SERVICE_URL=$(gcloud run services describe "${SERVICE_NAME}" \
  --project "${PROJECT_ID}" \
  --region "${REGION}" \
  --format="value(status.url)")

echo ""
echo "=========================================="
echo "✅ Deployment complete!"
echo ""
echo "Service URL: ${SERVICE_URL}"
echo "Allowed user: ${ALLOWED_EMAIL}"
echo ""
echo "Test with:"
echo "  TOKEN=\$(gcloud auth print-identity-token)"
echo "  curl -H \"Authorization: Bearer \$TOKEN\" \\"
echo "       -H \"Content-Type: application/json\" \\"
echo "       -d '{\"question\": \"What is the current US inflation rate?\"}' \\"
echo "       ${SERVICE_URL}/ask"
echo "=========================================="

# =============================================================================
# Deploy macro_news_agent_api v2.0 to Cloud Run (PowerShell)
# =============================================================================
# Usage: .\deploy.ps1
# Prerequisites: gcloud CLI authenticated with appropriate permissions
#
# This script:
#   1. Optionally provisions AlloyDB (30-day free trial)
#   2. Deploys the multi-agent API to Cloud Run
#   3. Configures IAM for the allowed user
# =============================================================================

$ErrorActionPreference = "Stop"

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

$PROJECT_ID = "tokyo-vigil-490600-m4"
$REGION = "us-central1"
$SERVICE_NAME = "macro-news-agent-api"
$ALLOWED_EMAIL = "test@gmail.com"

# AlloyDB settings (update these after provisioning)
$ALLOYDB_CLUSTER = "macro-cluster"
$ALLOYDB_INSTANCE = "macro-primary"
$ALLOYDB_DB_USER = "macro_agent"
$ALLOYDB_DB_NAME = "macro_intelligence"
$ALLOYDB_DB_PASSWORD = ""  # Set this before running!
$ALLOYDB_INSTANCE_URI = "projects/$PROJECT_ID/locations/$REGION/clusters/$ALLOYDB_CLUSTER/instances/$ALLOYDB_INSTANCE"

# VPC Connector (required for AlloyDB connectivity)
$VPC_CONNECTOR = "macro-vpc-connector"

# ---------------------------------------------------------------------------
# Helper
# ---------------------------------------------------------------------------

function Write-Step($step, $total, $message) {
    Write-Host ""
    Write-Host "[$step/$total] $message" -ForegroundColor Yellow
}

Write-Host "==========================================" -ForegroundColor Cyan
Write-Host "Deploying $SERVICE_NAME v2.0 to Cloud Run" -ForegroundColor Cyan
Write-Host "Project:  $PROJECT_ID" -ForegroundColor Cyan
Write-Host "Region:   $REGION" -ForegroundColor Cyan
Write-Host "==========================================" -ForegroundColor Cyan

# ---------------------------------------------------------------------------
# Step 0 (Optional): Provision AlloyDB
# ---------------------------------------------------------------------------

$provisionDB = Read-Host "Provision AlloyDB cluster? (y/N)"
if ($provisionDB -eq "y") {
    Write-Step 0 6 "Provisioning AlloyDB free trial cluster..."

    # Enable API
    gcloud services enable alloydb.googleapis.com --project $PROJECT_ID

    # Create cluster (30-day free trial)
    gcloud alloydb clusters create $ALLOYDB_CLUSTER `
        --project $PROJECT_ID `
        --region $REGION `
        --password=$ALLOYDB_DB_PASSWORD `
        --subscription-type=TRIAL

    # Create primary instance
    gcloud alloydb instances create $ALLOYDB_INSTANCE `
        --project $PROJECT_ID `
        --region $REGION `
        --cluster=$ALLOYDB_CLUSTER `
        --instance-type=PRIMARY `
        --cpu-count=2

    Write-Host "AlloyDB cluster provisioned!" -ForegroundColor Green
    Write-Host "Remember to:"
    Write-Host "  1. Create the database: CREATE DATABASE $ALLOYDB_DB_NAME;"
    Write-Host "  2. Create the user: CREATE USER $ALLOYDB_DB_USER WITH PASSWORD '...';"
    Write-Host "  3. Run db_init.sql against the database"
}

# ---------------------------------------------------------------------------
# Step 1: Network Configuration (Direct VPC Egress)
# ---------------------------------------------------------------------------

Write-Step 1 5 "Configuring Direct VPC Egress (Skipping legacy VPC Connector)..."
Write-Host "  Using Direct VPC egress to default network." -ForegroundColor Green

# ---------------------------------------------------------------------------
# Step 2: Deploy to Cloud Run
# ---------------------------------------------------------------------------

Write-Step 2 5 "Building and deploying to Cloud Run..."

$envVars = @(
    "GOOGLE_CLOUD_PROJECT=$PROJECT_ID",
    "GOOGLE_CLOUD_LOCATION=$REGION",
    "ALLOWED_EMAIL=$ALLOWED_EMAIL",
    "ALLOYDB_INSTANCE_URI=$ALLOYDB_INSTANCE_URI",
    "ALLOYDB_DB_USER=$ALLOYDB_DB_USER",
    "ALLOYDB_DB_NAME=$ALLOYDB_DB_NAME",
    "ALLOYDB_DB_PASSWORD=$ALLOYDB_DB_PASSWORD"
) -join ","

gcloud run deploy $SERVICE_NAME `
    --source . `
    --project $PROJECT_ID `
    --region $REGION `
    --allow-unauthenticated `
    --set-env-vars="$envVars" `
    --network="default" `
    --subnet="default" `
    --vpc-egress="private-ranges-only" `
    --clear-vpc-connector `
    --memory=1Gi `
    --timeout=300 `
    --max-instances=5

if ($LASTEXITCODE -ne 0) {
    Write-Host "ERROR: Deployment failed!" -ForegroundColor Red
    exit 1
}

# ---------------------------------------------------------------------------
# Step 3: Grant IAM roles
# ---------------------------------------------------------------------------

Write-Step 3 5 "Granting IAM roles..."

# Cloud Run Invoker (Public Access)
gcloud run services add-iam-policy-binding $SERVICE_NAME `
    --project $PROJECT_ID `
    --region $REGION `
    --member="allUsers" `
    --role="roles/run.invoker"

# AlloyDB Client (for the Cloud Run service account)
$SA = gcloud run services describe $SERVICE_NAME `
    --project $PROJECT_ID `
    --region $REGION `
    --format="value(spec.template.spec.serviceAccountName)" 2>$null

if (-not $SA) {
    $SA = "$( (gcloud config get-value project) -replace '-', '' )-compute@developer.gserviceaccount.com"
    $PROJECT_NUMBER = gcloud projects describe $PROJECT_ID --format="value(projectNumber)"
    $SA = "$PROJECT_NUMBER-compute@developer.gserviceaccount.com"
}

Write-Host "  Service account: $SA" -ForegroundColor Gray
gcloud projects add-iam-policy-binding $PROJECT_ID `
    --member="serviceAccount:$SA" `
    --role="roles/alloydb.client"

# ---------------------------------------------------------------------------
# Step 4: Get service URL
# ---------------------------------------------------------------------------

Write-Step 4 5 "Retrieving service URL..."

$SERVICE_URL = gcloud run services describe $SERVICE_NAME `
    --project $PROJECT_ID `
    --region $REGION `
    --format="value(status.url)"

# ---------------------------------------------------------------------------
# Done
# ---------------------------------------------------------------------------

Write-Host ""
Write-Host "==========================================" -ForegroundColor Green
Write-Host "Deployment complete! v2.0" -ForegroundColor Green
Write-Host ""
Write-Host "Service URL: $SERVICE_URL" -ForegroundColor White
Write-Host "Allowed user: $ALLOWED_EMAIL" -ForegroundColor White
Write-Host "Database: AlloyDB ($ALLOYDB_CLUSTER)" -ForegroundColor White
Write-Host ""
Write-Host "Test with:" -ForegroundColor White
Write-Host '  $token = gcloud auth print-identity-token' -ForegroundColor Gray
Write-Host '  $headers = @{ "Authorization" = "Bearer $token"; "Content-Type" = "application/json" }' -ForegroundColor Gray
Write-Host ""
Write-Host "  # Simple ask (backward-compatible)" -ForegroundColor Gray
Write-Host '  Invoke-RestMethod -Uri "$SERVICE_URL/ask" -Method POST -Headers $headers -Body ''{"question": "What is current US inflation?"}''' -ForegroundColor Gray
Write-Host ""
Write-Host "  # Full analysis with Trump behavior" -ForegroundColor Gray
Write-Host '  Invoke-RestMethod -Uri "$SERVICE_URL/analyze" -Method POST -Headers $headers -Body ''{"question": "Latest Trump tariff news and market impact?"}''' -ForegroundColor Gray
Write-Host ""
Write-Host "  # Get stored behavior patterns" -ForegroundColor Gray
Write-Host '  Invoke-RestMethod -Uri "$SERVICE_URL/patterns" -Headers $headers' -ForegroundColor Gray
Write-Host "==========================================" -ForegroundColor Green

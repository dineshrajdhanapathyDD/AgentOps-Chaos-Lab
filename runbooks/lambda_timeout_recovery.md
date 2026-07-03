# Runbook: Lambda Timeout Recovery

## Trigger
- Lambda Duration metric equals configured Timeout value
- API Gateway returns 504 Gateway Timeout
- Step Function execution fails with TaskTimedOut

## Severity
**High** - Service degradation, API unavailability

## Pre-Conditions
- Access to Lambda console or CLI
- IAM permissions for lambda:GetFunction, lambda:UpdateFunctionCode
- Access to deployment pipeline for clean redeploy

## Steps

### 1. Confirm Timeout Condition
```bash
aws cloudwatch get-metric-statistics \
  --namespace AWS/Lambda \
  --metric-name Duration \
  --dimensions Name=FunctionName,Value=chaos-lab-handler \
  --start-time $(date -u -d '15 minutes ago' +%Y-%m-%dT%H:%M:%S) \
  --end-time $(date -u +%Y-%m-%dT%H:%M:%S) \
  --period 60 \
  --statistics Maximum
```
If Maximum Duration == Timeout (e.g., 5000ms), confirmed.

### 2. Check Recent Code Changes
```bash
aws lambda get-function \
  --function-name chaos-lab-handler \
  --query 'Configuration.{Version:Version,Modified:LastModified,CodeSize:CodeSize,Timeout:Timeout}'
```
Note when last modified - correlate with incident start time.

### 3. Review Function Code for Injected Delays
```bash
# Download current code
aws lambda get-function --function-name chaos-lab-handler \
  --query 'Code.Location' --output text | xargs curl -o /tmp/function.zip
unzip -l /tmp/function.zip
# Look for: import time; time.sleep() patterns
unzip -p /tmp/function.zip handler.py | grep -n "sleep\|time\.\|while True"
```

### 4. Remove Injected Delay
If `time.sleep()` or CPU-intensive loop found:
```bash
# Option A: Redeploy from clean source
cd /path/to/chaos-lab-handler
git checkout main -- handler.py
zip function.zip handler.py
aws lambda update-function-code \
  --function-name chaos-lab-handler \
  --zip-file fileb://function.zip
```

```bash
# Option B: Revert to previous version
aws lambda list-versions-by-function --function-name chaos-lab-handler
# Use the last known good version
aws lambda update-alias \
  --function-name chaos-lab-handler \
  --name live \
  --function-version <PREVIOUS_VERSION>
```

### 5. (Alternative) Increase Timeout If Legitimate
```bash
# Only if the workload genuinely needs more time
aws lambda update-function-configuration \
  --function-name chaos-lab-handler \
  --timeout 30
```

### 6. Test Invocation
```bash
aws lambda invoke \
  --function-name chaos-lab-handler \
  --payload '{"test": true}' \
  /tmp/response.json
cat /tmp/response.json
```
Expected: Successful response within normal duration.

### 7. Verify API Gateway
```bash
curl -s -o /dev/null -w "%{http_code} %{time_total}s" \
  https://abc123.execute-api.us-east-1.amazonaws.com/prod/health
```
Expected: 200 with response time < 2s.

## CPU Spike Variant
If the issue is CPU starvation (not sleep injection):
```bash
# Kill background processes on the Lambda execution environment
# Note: Lambda cold starts will get clean environments
# Force cold start by updating an env var:
aws lambda update-function-configuration \
  --function-name chaos-lab-handler \
  --environment "Variables={FORCE_COLD_START=$(date +%s)}"
```

## Post-Recovery
- [ ] Verify Duration metric returns to baseline
- [ ] Confirm 5XX error rate drops to 0%
- [ ] Add code review check for sleep/delay patterns
- [ ] Consider adding Lambda Insights for better monitoring
- [ ] Set up anomaly detection on Duration metric

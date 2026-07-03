# Runbook: IAM Credential / Access Denied Recovery

## Trigger
- CloudTrail shows AccessDeniedException spike
- Bedrock InvokeModel returns 403
- All agent operations failing with credential errors
- STS AssumeRole failures in CloudTrail

## Severity
**Critical** - Complete service outage when AI agents cannot authenticate

## Pre-Conditions
- Access to IAM console (with separate admin credentials)
- CloudTrail read access
- Understanding of chaos-lab IAM architecture

## Steps

### 1. Identify Affected Principal
```bash
aws cloudtrail lookup-events \
  --lookup-attributes AttributeKey=EventName,AttributeValue=InvokeModel \
  --max-results 10 \
  --query 'Events[*].{Time:EventTime,User:Username,Error:CloudTrailEvent}' | \
  jq '.[].Error | fromjson | {errorCode, userIdentity: .userIdentity.arn}'
```

### 2. Check Role Policy
```bash
# List policies attached to the execution role
aws iam list-attached-role-policies \
  --role-name chaos-lab-execution-role

# Get the inline policies
aws iam list-role-policies \
  --role-name chaos-lab-execution-role

# Check specific policy document
aws iam get-role-policy \
  --role-name chaos-lab-execution-role \
  --policy-name ChaosLabAgentPolicy
```

### 3. Verify Bedrock Model Access
```bash
# Check if model access is enabled
aws bedrock list-foundation-models \
  --query 'modelSummaries[?modelId==`anthropic.claude-sonnet-4-20250514`].{id:modelId,status:modelLifecycle.status}'

# Check model access status
aws bedrock get-foundation-model-availability \
  --model-id anthropic.claude-sonnet-4-20250514
```

### 4. Restore IAM Permission
```bash
# Attach the Bedrock access policy
aws iam put-role-policy \
  --role-name chaos-lab-execution-role \
  --policy-name BedrockAccess \
  --policy-document '{
    "Version": "2012-10-17",
    "Statement": [{
      "Effect": "Allow",
      "Action": [
        "bedrock:InvokeModel",
        "bedrock:InvokeModelWithResponseStream"
      ],
      "Resource": "arn:aws:bedrock:us-east-1::foundation-model/*"
    }]
  }'
```

### 5. Force Credential Refresh
```bash
# For ECS tasks - force new deployment to get fresh credentials
aws ecs update-service \
  --cluster chaos-lab \
  --service chaos-lab-agents \
  --force-new-deployment

# For Lambda - update configuration to trigger re-initialization
aws lambda update-function-configuration \
  --function-name chaos-lab-handler \
  --environment "Variables={CRED_REFRESH=$(date +%s)}"
```

### 6. Verify Recovery
```bash
# Test Bedrock access directly
aws bedrock-runtime invoke-model \
  --model-id anthropic.claude-sonnet-4-20250514 \
  --content-type application/json \
  --body '{"anthropic_version":"bedrock-2023-05-31","max_tokens":10,"messages":[{"role":"user","content":"test"}]}' \
  /tmp/bedrock-test.json

cat /tmp/bedrock-test.json | jq .
```

### 7. Monitor for Continued Failures
```bash
# Watch CloudTrail for AccessDenied in real-time
aws cloudtrail lookup-events \
  --lookup-attributes AttributeKey=EventName,AttributeValue=InvokeModel \
  --start-time $(date -u -d '5 minutes ago' +%Y-%m-%dT%H:%M:%S) \
  --query 'Events[*].CloudTrailEvent' | \
  jq '[.[] | fromjson | select(.errorCode != null)] | length'
```
Expected: 0 errors after fix.

## Prevention
- Enable AWS Config rule: `iam-policy-no-statements-with-admin-access`
- Set up IAM Access Analyzer
- Implement policy change notifications via EventBridge
- Use permission boundaries to prevent accidental over-scoping
- Tag and audit all chaos-lab IAM resources

## Post-Recovery
- [ ] Confirm all agents can invoke Bedrock models
- [ ] Verify no other permissions were affected
- [ ] Check CloudTrail for unauthorized policy changes
- [ ] Update incident ticket
- [ ] Review IAM change management process

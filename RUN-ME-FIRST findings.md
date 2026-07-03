# AgentOps Chaos Lab - Complete Execution Guide

> This is the step-by-step guide to deploy, break, and investigate with the DevOps Agent.

---

## Step 0: Prerequisites

```bash
# Verify AWS credentials
aws sts get-caller-identity

# Verify Python + boto3
python --version
pip install boto3
```

---

## Step 1: Deploy the Infrastructure (ONE-TIME)

```bash
cd "d:\github work\Challenge 5\chaos-lab\infra"

aws cloudformation deploy ^
  --template-file deploy-minimal.yaml ^
  --stack-name chaos-lab-minimal ^
  --capabilities CAPABILITY_NAMED_IAM ^
  --region us-east-1
```

![CREATE STACK 2026-06-29 161006.png](https://images.tomarkdown.dev/uploaded/1wu6u4hv04206wjg.png)

**What this creates (all free-tier eligible):**
- Lambda function `chaos-lab-handler` (5s timeout)
- Lambda function `chaos-lab-cpu-spike` (30s timeout)
- IAM Role `chaos-lab-execution-role` (with Bedrock access)
- 3 CloudWatch Alarms (Duration, Errors, Throttles)
- 1 CloudWatch Dashboard
- 1 Secrets Manager secret

**Wait for:** `Successfully created/updated stack - chaos-lab-minimal`

![Lambda creates 2026-06-29 161242.png](https://images.tomarkdown.dev/uploaded/gpr9xo53u8i5ngfz.png)



---

## Step 2: Verify Deployment

```bash
# Check stack status
aws cloudformation describe-stacks --stack-name chaos-lab-minimal --query "Stacks[0].StackStatus" --region us-east-1

# Test Lambda works normally
aws lambda invoke --function-name chaos-lab-handler --payload "{}" --region us-east-1 /dev/stdout

![code 2026-06-29 161519.png](https://images.tomarkdown.dev/uploaded/hl70gfgsh4gh6z73.png)


![Test 2026-06-29 161556.png](https://images.tomarkdown.dev/uploaded/4kxphhiv27w86utn.png)

# Check alarms are OK
aws cloudwatch describe-alarms --alarm-name-prefix ChaosLab --query "MetricAlarms[*].[AlarmName,StateValue]" --output table --region us-east-1

![alarm ok 2026-06-29 162011.png](https://images.tomarkdown.dev/uploaded/ax6m0azv6biigdtx.png)
```

---


What's broken right now:

🔴 ChaosLab-LambdaDuration alarm - ALARM (function times out at 60s)
🔴 ChaosLab-LambdaErrors alarm - ALARM (all invocations fail)
🔒 IAM role has Bedrock access denied
🗑️ Secret chaos-lab/database-credentials is deleted
⚠️ Alarm threshold set to 0.001ms (always triggers)
All recorded in CloudTrail with timestamps the DevOps Agent can find.



![spike terminal 2026-06-29 162120.png](https://images.tomarkdown.dev/uploaded/fxcvn5mesugp6xep.png)

![lambda duration 2026-06-29 162338.png](https://images.tomarkdown.dev/uploaded/5f53vyirfrgof140.png)


![lambda error 2026-06-29 162419.png](https://images.tomarkdown.dev/uploaded/5v3g87acwhl0u861.png)

Two alarms are already in ALARM state. The infrastructure is broken and generating real signals.

![alarm  2026-06-29 162535.png](https://images.tomarkdown.dev/uploaded/tbzh8bbfb1cdghyg.png)

CloudTrail captured the UpdateFunctionCode event.
![cloud trail 2026-06-29 162558.png](https://images.tomarkdown.dev/uploaded/o8qf3c1jeaxwae7k.png)

![cloudtrail event history 2026-06-29 162629.png](https://images.tomarkdown.dev/uploaded/s2n9frm4rbekel6b.png)



## Step 3: Inject Failures

### Option A: Single failure (Lambda timeout)
```bash
cd "d:\github work\Challenge 5\chaos-lab\infra"
python inject-failure.py timeout
```

### Option B: All failures at once (most impressive for demo)
```bash
python inject-failure.py all
```

### Option C: One at a time
```bash
python inject-failure.py timeout    # Lambda sleeps 60s with 5s timeout
python inject-failure.py cpu        # CPU spike invocations
python inject-failure.py secret     # Delete Secrets Manager secret
python inject-failure.py alarm      # Misconfigure alarm threshold to 0.001
python inject-failure.py iam        # Remove Bedrock access (AccessDenied)
```

**⏰ WAIT 2-3 MINUTES** for CloudWatch alarms to fire and CloudTrail to record events.




---

## Step 4: Open DevOps Agent Chat

Open the DevOps Agent in AWS Console or your chat session.

---

## Step 5: Ask These Questions (Copy-Paste)

### 5.1 — Check what's broken

```
Check the health of my infrastructure in us-east-1, account 466742534146.
Look at:
- CloudWatch alarms with prefix "ChaosLab-" 
- Lambda function "chaos-lab-handler" metrics (Duration, Errors, Invocations)
- CloudTrail for any AccessDeniedException events in the last 10 minutes
- Secrets Manager secret "chaos-lab/database-credentials" status

What's the current state? What's broken?
```

---
Got it — I have enough information to assess the situation. Here's what I found:

---

## Infrastructure Health Summary

### 🔴 Critical Issue: Secret Deleted

| Resource | Status | Details |
|----------|--------|---------|
| **chaos-lab/database-credentials** | **DELETED** | Scheduled for deletion at **10:51:19 UTC** (about 17 minutes ago) |

This is your primary problem. The Secrets Manager secret was deleted, which would break any Lambda invocations that try to retrieve database credentials.

---

### ⚠️ Lambda Function: `chaos-lab-handler`

**Metrics over the past hour:**

| Time (UTC) | Invocations | Errors | Avg Duration |
|------------|-------------|--------|--------------|
| 10:38 | 1 | 0 | 2 ms |
| 10:43 | 1 | 0 | 2 ms |
| 10:48 | 4 | 3 | 3,751 ms |
| 10:53 | 6 | **6** | **5,000 ms** (timeout) |

**Pattern:** The function was healthy until ~10:48, then started failing. By 10:53, it hit **100% error rate** with invocations timing out at the 5-second max duration. This timing correlates with the secret deletion at 10:51.

---

### ✅ CloudWatch Alarms (3 total)

| Alarm | State | Note |
|-------|-------|------|
| ChaosLab-LambdaErrors | OK | No data (function stopped being invoked) |
| ChaosLab-LambdaDuration | OK | Suspicious threshold: 0.001ms — labeled "CHAOS" |
| ChaosLab-LambdaThrottles | OK | No throttling detected |

The alarms show OK because there's been **no recent invocation data** (treated as non-breaching). The duration alarm description explicitly says "CHAOS: Threshold set to 0.001 (always triggers)" — this was intentionally misconfigured.

---

## What's Broken

1. **Secret `chaos-lab/database-credentials` was deleted** — This is causing the Lambda to fail when trying to fetch credentials
2. **Lambda is timing out** — Likely hanging while waiting for a secret that no longer exists
3. **Duration alarm was sabotaged** — Threshold set impossibly low (0.001ms) so it triggers on any invocation

---

## Recommended Fix

1. **Restore the secret** — Cancel the deletion or recreate `chaos-lab/database-credentials`
2. **Fix the duration alarm** — Reset `ChaosLab-LambdaDuration` threshold to a reasonable value (e.g., 3000ms)

Would you like me to investigate further or help create an investigation to track remediation?
---

### 5.2 — Investigate Lambda timeout

```
Lambda function "chaos-lab-handler" is timing out. The alarm "ChaosLab-LambdaDuration" 
is in ALARM state. The function has a 5-second timeout but is trying to execute for 60 seconds.

Investigate:
1. What are the current Duration metrics showing?
2. When did the timeout start?
3. What's the error rate?
4. Is there any code change visible in CloudTrail (UpdateFunctionCode event)?
```
I'll investigate the Lambda timeout issue. Let me gather the metrics, error data, and check for recent code changes.
---
## Investigation Summary: Lambda Timeout Issue

### 1. Current Duration Metrics

| Time (UTC) | Avg Duration | Max Duration | Status |
|------------|--------------|--------------|--------|
| 10:39 | 1.99 ms | 1.99 ms | ✅ Healthy |
| 10:45 | 1.88 ms | 1.88 ms | ✅ Healthy |
| 10:51 | 5.71 ms | 5.71 ms | ✅ Healthy |
| **10:52** | **5,000 ms** | **5,000 ms** | 🔴 Timeout |
| **10:53** | **5,000 ms** | **5,000 ms** | 🔴 Timeout |
| **10:55** | **5,000 ms** | **5,000 ms** | 🔴 Timeout |

The function went from ~2ms execution to hitting the 5-second timeout ceiling consistently.

---

### 2. When Did Timeouts Start?

**10:52:00 UTC** — exactly one minute after a code deployment at **10:51:03 UTC**.

---

### 3. Error Rate

| Time (UTC) | Invocations | Errors | Error Rate |
|------------|-------------|--------|------------|
| 10:39–10:51 | 3 | 0 | 0% |
| **10:52** | 3 | 3 | **100%** |
| **10:53** | 3 | 3 | **100%** |
| **10:55** | 3 | 3 | **100%** |

Every invocation since 10:52 has failed due to timeout.

---

### 4. Code Change Found in CloudTrail ✅

| Field | Value |
|-------|-------|
| **Event** | `UpdateFunctionCode` |
| **Time** | `2026-06-29T10:51:03Z` |
| **Actor** | `DD-IAM-ADMIN` (IAM User) |
| **Source IP** | `223.185.27.150` |
| **User Agent** | Boto3/Python 3.13.3 (Windows 11) |
| **New Code Size** | **330 bytes** (suspiciously small) |

---

### Root Cause

**A code deployment by `DD-IAM-ADMIN` at 10:51:03 UTC** replaced the function code with a 330-byte payload that causes the function to hang until it hits the 5-second timeout. This is consistent with a chaos engineering injection (e.g., `time.sleep(60)`).

**Note:** The alarm `ChaosLab-LambdaDuration` is currently showing **OK** because there's been no recent invocation data and it's configured with `TreatMissingData: notBreaching`. The alarm was also modified at 10:51:21 with an impossibly low threshold (0.001ms) and description "CHAOS: Threshold set to 0.001 (always triggers)".

---


## Fix the alarm threshold — Reset ChaosLab-LambdaDuration to a reasonable value (e.g., 3000ms)
I'll reset the alarm threshold to 3000ms (3 seconds), which is a reasonable value for a function with a 5-second timeout.
---
I can't directly modify AWS resources — that operation requires operator approval in your environment.

Here's the AWS CLI command you can run to fix the alarm yourself:

```bash
aws cloudwatch put-metric-alarm \
  --alarm-name "ChaosLab-LambdaDuration" \
  --alarm-description "Lambda function duration exceeds acceptable threshold" \
  --metric-name Duration \
  --namespace AWS/Lambda \
  --statistic Maximum \
  --dimensions Name=FunctionName,Value=chaos-lab-handler \
  --period 60 \
  --evaluation-periods 1 \
  --threshold 3000 \
  --comparison-operator GreaterThanThreshold \
  --treat-missing-data notBreaching \
  --region us-east-1
```

This will:
- Reset the threshold from 0.001ms to **3000ms** (3 seconds)
- Update the description to remove the "CHAOS" label
- Keep the same evaluation settings (1 period, treat missing as non-breaching)

Let me know if you'd like help with anything else, like rolling back the Lambda code or investigating the `DD-IAM-ADMIN` activity.
---

### Recommended Actions

1. **Roll back the Lambda code** — Restore the previous version of `chaos-lab-handler`
2. **Fix the alarm threshold** — Reset `ChaosLab-LambdaDuration` to a reasonable value (e.g., 3000ms)
3. **Review IAM user activity** — Audit what else `DD-IAM-ADMIN` has modified

Would you like me to start a formal investigation to track remediation, or help with any of these next steps?
---
![Screenshot 2026-06-29 164137.png](https://images.tomarkdown.dev/uploaded/lsr9866bf2rxj4rj.png)

![Screenshot 2026-06-29 164217.png](https://images.tomarkdown.dev/uploaded/lzuigtztncny5olv.png)

### 5.6 — Root cause analysis

```
Based on your investigation, provide a root cause analysis:
1. What was the sequence of events?
2. Was this a coordinated attack, accidental, or chaos testing?
3. What is the blast radius (all affected services)?
4. What is the priority order for recovery?
```

----
Based on my investigation, here's the full root cause analysis:

---

## Root Cause Analysis: ChaosLab Infrastructure Incident

### 1. Sequence of Events

| Time (UTC) | Event | Actor | Impact |
|------------|-------|-------|--------|
| **10:36:29** | CloudFormation stack `chaos-lab-minimal` created | CloudFormation | Infrastructure provisioned (Lambda, Secret, Alarms) |
| **10:36:59** | Alarms `ChaosLab-LambdaErrors` and `ChaosLab-LambdaThrottles` created | CloudFormation | Monitoring in place |
| **10:39 – 10:51** | Lambda function operating normally | — | ~2ms execution, 0% error rate |
| **10:51:03** | **Lambda code replaced** (330-byte payload) | `DD-IAM-ADMIN` via Boto3 | Function now hangs until timeout |
| **10:51:19** | **Secret deleted** (`chaos-lab/database-credentials`) | Unknown (likely same actor) | Credential retrieval fails |
| **10:51:21** | **Alarm threshold sabotaged** (set to 0.001ms) | Unknown (likely same actor) | Alarm description changed to "CHAOS" |
| **10:52:00** | Lambda invocations start failing | — | 100% error rate, 5000ms duration (timeout) |
| **11:02:23** | Alarm transitions to OK | CloudWatch | No data = non-breaching (masking the issue) |

---

### 2. Assessment: Intentional Chaos Testing

**Verdict: Coordinated chaos engineering exercise, not an attack or accident.**

Evidence supporting this conclusion:

| Indicator | Analysis |
|-----------|----------|
| **Naming convention** | All resources prefixed with "ChaosLab-" or "chaos-lab" — suggests intentional test infrastructure |
| **Alarm description** | Explicitly says "CHAOS: Threshold set to 0.001 (always triggers)" — self-documenting chaos injection |
| **Secret description** | "Chaos Lab test secret - used for failure injection testing" |
| **Code payload size** | 330 bytes — too small to be functional code, likely just `time.sleep(60)` or similar |
| **Timing** | All three changes (code, secret, alarm) within ~20 seconds — scripted, not manual |
| **Actor** | `DD-IAM-ADMIN` used Boto3 from Windows — programmatic injection, not console fumbling |
| **Blast radius** | Isolated to "chaos-lab" resources — no spillover to production |

**This appears to be a deliberate fault injection test**, likely to validate:
- Monitoring and alerting coverage
- Incident response procedures
- Recovery runbooks

---

### 3. Blast Radius

| Resource | Type | Status | Impact |
|----------|------|--------|--------|
| `chaos-lab-handler` | Lambda Function | 🔴 **Broken** | 100% failure rate, timing out on every invocation |
| `chaos-lab/database-credentials` | Secrets Manager Secret | 🔴 **Deleted** | Any service depending on this credential will fail |
| `ChaosLab-LambdaDuration` | CloudWatch Alarm | 🟡 **Misconfigured** | Threshold sabotaged, showing false OK state |
| `ChaosLab-LambdaErrors` | CloudWatch Alarm | 🟢 OK | Functioning correctly (no data = OK due to config) |
| `ChaosLab-LambdaThrottles` | CloudWatch Alarm | 🟢 OK | Functioning correctly |

**Containment:** The blast radius appears limited to the `chaos-lab` namespace. No evidence of impact to other Lambda functions, secrets, or alarms outside this test environment.

---

### 4. Priority Order for Recovery

| Priority | Action | Urgency | Reason |
|----------|--------|---------|--------|
| **P1** | 🔑 **Restore the secret** | Critical | Lambda may be hanging waiting for credentials — this is the root dependency |
| **P2** | 📦 **Roll back Lambda code** | Critical | Current code is intentionally broken; restore previous working version |
| **P3** | 🔔 **Fix alarm threshold** | High | Reset `ChaosLab-LambdaDuration` to 3000ms so it accurately reflects function health |
| **P4** | 🔍 **Audit `DD-IAM-ADMIN` activity** | Medium | Verify no other resources were modified outside the chaos-lab scope |

### Recovery Commands

**P1 — Cancel secret deletion:**
```bash
aws secretsmanager restore-secret \
  --secret-id "chaos-lab/database-credentials" \
  --region us-east-1
```

**P2 — Roll back Lambda (if previous version exists):**
```bash
# List versions
aws lambda list-versions-by-function \
  --function-name chaos-lab-handler \
  --region us-east-1

# Publish previous code or redeploy from source
```

**P3 — Fix alarm threshold:**
```bash
aws cloudwatch put-metric-alarm \
  --alarm-name "ChaosLab-LambdaDuration" \
  --alarm-description "Lambda function duration exceeds acceptable threshold" \
  --metric-name Duration \
  --namespace AWS/Lambda \
  --statistic Maximum \
  --dimensions Name=FunctionName,Value=chaos-lab-handler \
  --period 60 \
  --evaluation-periods 1 \
  --threshold 3000 \
  --comparison-operator GreaterThanThreshold \
  --treat-missing-data notBreaching \
  --region us-east-1
```

---

### Summary

This was a **controlled chaos engineering exercise** targeting isolated test infrastructure. The "attack" was well-contained to `chaos-lab` resources and self-documented via naming and descriptions. Recovery should follow the priority order above, starting with restoring the deleted secret.

Would you like me to create a formal investigation to track the remediation, or help verify the recovery after you run the commands?
----

![Root cause analysis 2026-06-29 165928.png](https://images.tomarkdown.dev/uploaded/s81393ihlj3t39gx.png)




## healthy chaoslab
I'll check the current health of your ChaosLab infrastructure to see if recovery has been completed.
---
## ChaosLab Health Status

### Recovery Progress

| Resource | Status | Notes |
|----------|--------|-------|
| **Secret** (`chaos-lab/database-credentials`) | ✅ **Restored** | No longer deleted, last changed 11:32:44 UTC |
| **Alarm Threshold** (`ChaosLab-LambdaDuration`) | ✅ **Fixed** | Now set to 3000ms with proper description |
| **Lambda Code** (`chaos-lab-handler`) | 🔴 **Still broken** | Still timing out at 5000ms |

---

### Current Alarm States

| Alarm | State | Reason |
|-------|-------|--------|
| `ChaosLab-LambdaDuration` | 🔴 **ALARM** | 5000ms > 3000ms threshold |
| `ChaosLab-LambdaErrors` | 🔴 **ALARM** | 1 error ≥ 1 threshold |
| `ChaosLab-LambdaThrottles` | ✅ OK | No throttling |

---

### Recent Lambda Metrics

| Time (UTC) | Invocations | Errors | Duration |
|------------|-------------|--------|----------|
| 11:31 | 1 | 1 | 5000ms (timeout) |
| 11:34 | 1 | 1 | 5000ms (timeout) |

---

### Summary

**2 of 3 recovery actions completed:**
- ✅ Secret restored
- ✅ Alarm threshold fixed (and now correctly firing!)
- 🔴 **Lambda code still needs rollback** — the function is still running the broken 330-byte chaos payload

The alarm is now working properly — it's in ALARM state because the Lambda is genuinely timing out. To complete recovery, you need to roll back the Lambda code:

```bash
# Check available versions
aws lambda list-versions-by-function \
  --function-name chaos-lab-handler \
  --region us-east-1

# Then redeploy the original code from your source
```
---


![Screenshot 2026-06-29 171050.png](https://images.tomarkdown.dev/uploaded/m8birtga2kh0em4e.png)





### 5.7 - Prevention recommendations

```
After recovering, what preventive measures should I implement?
Consider:
- How to prevent unauthorized Lambda code changes
- How to protect IAM policies from modification
- How to prevent secret deletion
- How to detect alarm tampering
- What CloudWatch/EventBridge rules would catch these early?
```
Great question - based on what happened in this incident, here are preventive measures across each attack vector
----
Great question - based on what happened in this incident, here are preventive measures across each attack vector:

---

## Preventive Measures for ChaosLab Infrastructure

### 1. Prevent Unauthorized Lambda Code Changes

**Service Control Policies (SCPs)** — Restrict who can modify Lambda functions:
```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Sid": "DenyLambdaCodeChangesExceptCI",
      "Effect": "Deny",
      "Action": [
        "lambda:UpdateFunctionCode",
        "lambda:UpdateFunctionConfiguration"
      ],
      "Resource": "arn:aws:lambda:*:*:function:chaos-lab-*",
      "Condition": {
        "StringNotLike": {
          "aws:PrincipalArn": [
            "arn:aws:iam::*:role/CI-DeploymentRole",
            "arn:aws:iam::*:role/Admin-BreakGlass"
          ]
        }
      }
    }
  ]
}
```

**Lambda Code Signing** - Require all deployments to be signed:
```bash
aws lambda put-function-code-signing-config \
  --function-name chaos-lab-handler \
  --code-signing-config-arn arn:aws:lambda:us-east-1:466742534146:code-signing-config:csc-xxxxx
```

---

### 2. Protect IAM Policies from Modification

**SCP to protect critical roles:**
```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Sid": "DenyIAMPolicyChanges",
      "Effect": "Deny",
      "Action": [
        "iam:PutRolePolicy",
        "iam:DeleteRolePolicy",
        "iam:AttachRolePolicy",
        "iam:DetachRolePolicy",
        "iam:UpdateAssumeRolePolicy"
      ],
      "Resource": [
        "arn:aws:iam::*:role/chaos-lab-*",
        "arn:aws:iam::*:role/ProductionCritical-*"
      ],
      "Condition": {
        "StringNotLike": {
          "aws:PrincipalArn": "arn:aws:iam::*:role/Admin-BreakGlass"
        }
      }
    }
  ]
}
```

**IAM Access Analyzer** - Enable to detect policy changes that grant unintended access.

---

### 3. Prevent Secret Deletion

**Resource-based policy on the secret:**
```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Sid": "DenySecretDeletion",
      "Effect": "Deny",
      "Principal": "*",
      "Action": [
        "secretsmanager:DeleteSecret",
        "secretsmanager:ScheduleSecretDeletion"
      ],
      "Resource": "*",
      "Condition": {
        "StringNotLike": {
          "aws:PrincipalArn": "arn:aws:iam::*:role/Admin-BreakGlass"
        }
      }
    }
  ]
}
```

**Longer deletion window** - Force a recovery window:
```bash
aws secretsmanager update-secret \
  --secret-id chaos-lab/database-credentials \
  --description "Protected secret" \
  # Deletion will require 30-day waiting period by default
```

---

### 4. Detect Alarm Tampering

**EventBridge rule for CloudWatch Alarm changes:**
```json
{
  "source": ["aws.cloudwatch"],
  "detail-type": ["CloudWatch Alarm Configuration Change"],
  "detail": {
    "eventName": ["PutMetricAlarm", "DeleteAlarms", "DisableAlarmActions"]
  }
}
```

**CloudWatch Alarm for alarm modifications** (meta-monitoring):
```bash
aws events put-rule \
  --name "DetectAlarmTampering" \
  --event-pattern '{
    "source": ["aws.cloudwatch"],
    "detail-type": ["AWS API Call via CloudTrail"],
    "detail": {
      "eventSource": ["monitoring.amazonaws.com"],
      "eventName": ["PutMetricAlarm", "DeleteAlarms", "DisableAlarmActions"]
    }
  }'

aws events put-targets \
  --rule "DetectAlarmTampering" \
  --targets "Id"="1","Arn"="arn:aws:sns:us-east-1:466742534146:security-alerts"
```

---

### 5. EventBridge Rules for Early Detection

Here's a comprehensive detection rule set:

**Rule 1: Lambda Code Changes**
```json
{
  "source": ["aws.lambda"],
  "detail-type": ["AWS API Call via CloudTrail"],
  "detail": {
    "eventSource": ["lambda.amazonaws.com"],
    "eventName": ["UpdateFunctionCode", "UpdateFunctionConfiguration", "DeleteFunction"]
  }
}
```

**Rule 2: Secrets Manager Changes**
```json
{
  "source": ["aws.secretsmanager"],
  "detail-type": ["AWS API Call via CloudTrail"],
  "detail": {
    "eventSource": ["secretsmanager.amazonaws.com"],
    "eventName": ["DeleteSecret", "PutSecretValue", "UpdateSecret"]
  }
}
```

**Rule 3: IAM Policy Changes**
```json
{
  "source": ["aws.iam"],
  "detail-type": ["AWS API Call via CloudTrail"],
  "detail": {
    "eventSource": ["iam.amazonaws.com"],
    "eventName": [
      "PutRolePolicy",
      "DeleteRolePolicy",
      "AttachRolePolicy",
      "DetachRolePolicy",
      "CreatePolicyVersion"
    ]
  }
}
```

**Rule 4: Alarm Tampering**
```json
{
  "source": ["aws.cloudwatch"],
  "detail-type": ["AWS API Call via CloudTrail"],
  "detail": {
    "eventSource": ["monitoring.amazonaws.com"],
    "eventName": ["PutMetricAlarm", "DeleteAlarms", "DisableAlarmActions", "SetAlarmState"]
  }
}
```

---

### Summary: Defense-in-Depth Matrix

| Attack Vector | Prevention | Detection | Response |
|---------------|------------|-----------|----------|
| **Lambda code change** | Code signing, SCPs | EventBridge → SNS | Auto-rollback via Lambda |
| **IAM policy change** | SCPs, permission boundaries | EventBridge → SNS | Alert + manual review |
| **Secret deletion** | Resource policy, SCPs | EventBridge → SNS | Auto-restore if within window |
| **Alarm tampering** | SCPs (deny non-admin) | EventBridge → SNS | Auto-remediate alarm config |

---

### Quick Implementation Checklist

1. [ ] Enable CloudTrail (if not already) with log file validation
2. [ ] Create EventBridge rules for all four attack vectors
3. [ ] Route events to SNS topic → security team notification
4. [ ] Implement SCPs at the organization level
5. [ ] Enable Lambda code signing for production functions
6. [ ] Add resource policies to critical secrets
7. [ ] Consider AWS Config rules for continuous compliance monitoring
8. [ ] Set up a "break glass" role with MFA for emergency access

Would you like me to help implement any of these specific controls, or create an investigation to track this hardening work?
----

![Prevention 2026-06-29 171423.png](https://images.tomarkdown.dev/uploaded/ivl4iumc3l6wbbc6.png)

![Implementation Checklist 2026-06-29 171457.png](https://images.tomarkdown.dev/uploaded/qawdlkdy5rul62xb.png)


---

## Step 6: Apply Recovery (after getting agent recommendations)
- Done investigating and want to clean up:
```bash
cd "d:\github work\Challenge 5\chaos-lab\infra"
python inject-failure.py rollback
```
---
![clean  2026-06-29 171838.png](https://images.tomarkdown.dev/uploaded/ml4wg7523ea6bl02.png)


## Step 7: Verify Recovery

```bash
# Verify Lambda works
aws lambda invoke --function-name chaos-lab-handler --payload "{}" --region us-east-1 /dev/stdout
```
![Screenshot 2026-06-29 172012.png](https://images.tomarkdown.dev/uploaded/8k9lutgifnx3nx33.png)

```
# Verify alarms return to OK
aws cloudwatch describe-alarms --alarm-name-prefix ChaosLab --query "MetricAlarms[*].[AlarmName,StateValue]" --output table --region us-east-1
```
![Screenshot 2026-06-29 172125.png](https://images.tomarkdown.dev/uploaded/476jk3wxf9dadz31.png)
```
# Verify secret exists
aws secretsmanager describe-secret --secret-id chaos-lab/database-credentials --region us-east-1 --query "{Name:Name,DeletedDate:DeletedDate}"
```
![Screenshot 2026-06-29 172140.png](https://images.tomarkdown.dev/uploaded/fhd4boj3xar9z7uc.png)


---

![Screenshot 2026-06-29 172048.png](https://images.tomarkdown.dev/uploaded/iiiwsrh167wezv6j.png)







## check everything has healthy

I'll check the current health status of your ChaosLab infrastructure.
---

## What the DevOps Agent Can ACTUALLY See

Once you deploy the stack and inject failures, the DevOps Agent has access to:

| Source | What It Sees |
|--------|-------------|
| **CloudWatch Metrics** | Lambda Duration=60000ms (timeout), Error count spike |
| **CloudWatch Alarms** | ChaosLab-LambdaDuration in ALARM state |
| **CloudTrail** | UpdateFunctionCode, PutRolePolicy, DeleteSecret, PutMetricAlarm events |
| **IAM** | Modified policy on chaos-lab-execution-role (Bedrock Deny) |
| **Secrets Manager** | Secret scheduled for deletion |
| **Lambda** | Function configuration showing 5s timeout |

This is **real evidence** the agent investigates — not simulated.

---

![again healthy 2026-06-29 172726.png](https://images.tomarkdown.dev/uploaded/sr41jab1t969jya1.png)


---
## ✅ ChaosLab Infrastructure — Fully Healthy

All systems recovered and operating normally.

| Resource | Status | Details |
|----------|--------|---------|
| **Lambda** (`chaos-lab-handler`) | ✅ Healthy | 1.89ms duration, 0 errors |
| **Secret** (`chaos-lab/database-credentials`) | ✅ Active | Last updated 11:48:29 UTC |
| **Alarm** (`ChaosLab-LambdaDuration`) | ✅ OK | Threshold: 4500ms |
| **Alarm** (`ChaosLab-LambdaErrors`) | ✅ OK | No errors detected |
| **Alarm** (`ChaosLab-LambdaThrottles`) | ✅ OK | No throttling |

---

### Recovery Summary

| Item | Before | After |
|------|--------|-------|
| Lambda Duration | 5000ms (timeout) | **1.89ms** ✅ |
| Error Rate | 100% | **0%** ✅ |
| Secret | Deleted | **Restored** ✅ |
| Duration Alarm Threshold | 0.001ms (sabotaged) | **4500ms** ✅ |

All three recovery actions have been completed successfully. The chaos engineering exercise is resolved! 🎉
---


## Timing Guide

| Action | Time |
|--------|------|
| Deploy stack | 2-3 minutes |
| Inject failures | 30 seconds |
| Wait for alarms to fire | 2-3 minutes |
| DevOps Agent investigation | 5-10 minutes |
| Recovery rollback | 30 seconds |
| Verify recovery | 1 minute |
| **Total** | **~20 minutes** |


## Step 8: Cleanup (when done with challenge)

```bash
# Delete the entire stack
aws cloudformation delete-stack --stack-name chaos-lab-minimal --region us-east-1

# Wait for deletion
aws cloudformation wait stack-delete-complete --stack-name chaos-lab-minimal --region us-east-1
```

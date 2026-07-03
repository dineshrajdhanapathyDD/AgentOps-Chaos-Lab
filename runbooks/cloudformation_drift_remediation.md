# Runbook: CloudFormation Drift Remediation

## Trigger
- CloudFormation drift detection shows DRIFTED status
- Manual resource changes detected outside IaC
- Stack update failures due to resource conflicts

## Severity
**Medium** - Deployment risk, potential security gaps

## Steps

### 1. Detect Drift
```bash
# Initiate drift detection
DETECTION_ID=$(aws cloudformation detect-stack-drift \
  --stack-name chaos-lab-infra \
  --query 'StackDriftDetectionId' --output text)

# Wait for detection to complete
aws cloudformation describe-stack-drift-detection-status \
  --stack-drift-detection-id $DETECTION_ID

# Get drifted resources
aws cloudformation describe-stack-resource-drifts \
  --stack-name chaos-lab-infra \
  --stack-resource-drift-status-filters MODIFIED DELETED \
  --query 'StackResourceDrifts[*].{Resource:LogicalResourceId,Type:ResourceType,Status:StackResourceDriftStatus}'
```

### 2. Review Each Drifted Resource
```bash
aws cloudformation describe-stack-resource-drifts \
  --stack-name chaos-lab-infra \
  --query 'StackResourceDrifts[*].{Resource:LogicalResourceId,Expected:ExpectedProperties,Actual:ActualProperties}'
```

### 3. Decide: Revert or Import
- **Revert**: If drift was unauthorized, restore to template state
- **Import**: If drift was intentional, update template to match

### 4. Revert Drift (Recommended for Security Resources)
```bash
# For security group drift - remove unauthorized rules
aws ec2 revoke-security-group-ingress \
  --group-id sg-0abc123def456 \
  --protocol tcp \
  --port 22 \
  --cidr 0.0.0.0/0

# Force stack update to reconcile
aws cloudformation update-stack \
  --stack-name chaos-lab-infra \
  --use-previous-template \
  --capabilities CAPABILITY_IAM
```

### 5. Verify Clean State
```bash
# Re-run drift detection
aws cloudformation detect-stack-drift --stack-name chaos-lab-infra
# Should return: StackDriftStatus: IN_SYNC
```

## Prevention
- Enable AWS Config rule: `cloudformation-stack-drift-detection-check`
- Schedule drift detection every 6 hours via EventBridge
- Use SCPs to prevent manual changes to IaC-managed resources
- Implement GitOps workflow for all infrastructure changes

## Post-Recovery
- [ ] Confirm stack is IN_SYNC
- [ ] Verify security posture (no open ports, correct IAM)
- [ ] Update change management documentation
- [ ] Brief team on proper change procedures

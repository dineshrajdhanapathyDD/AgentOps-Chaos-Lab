# Runbook: MCP Server Recovery

## Trigger
- MCP server health check fails for > 30 seconds
- ConnectionRefusedError count > 10 in 1 minute
- ECS service running count = 0

## Severity
**Critical** - Blocks all agent tool operations

## Pre-Conditions
- Access to AWS ECS console or CLI
- IAM permissions for ecs:UpdateService, ecs:DescribeServices
- Knowledge of last known good image tag

## Steps

### 1. Verify MCP Server Status
```bash
aws ecs describe-services \
  --cluster chaos-lab \
  --services chaos-lab-mcp-server \
  --query 'services[0].{status:status,running:runningCount,desired:desiredCount,events:events[0:3]}'
```
Expected: running=0, check events for error details.

### 2. Check Task Definition
```bash
aws ecs describe-task-definition \
  --task-definition chaos-lab-mcp-server \
  --query 'taskDefinition.containerDefinitions[0].image'
```
Verify image tag exists in ECR.

### 3. Verify Image in ECR
```bash
aws ecr describe-images \
  --repository-name chaos-lab \
  --query 'imageDetails[*].imageTags' \
  --output table
```
If the current tag is missing, use the latest valid tag.

### 4. Update Task Definition (if needed)
```bash
# Get current task def and update image
aws ecs describe-task-definition --task-definition chaos-lab-mcp-server > /tmp/taskdef.json
# Edit image tag to known good version (e.g., v1.2.3)
aws ecs register-task-definition --cli-input-json file:///tmp/taskdef-fixed.json
```

### 5. Force New Deployment
```bash
aws ecs update-service \
  --cluster chaos-lab \
  --service chaos-lab-mcp-server \
  --force-new-deployment
```

### 6. Wait for Healthy State
```bash
aws ecs wait services-stable \
  --cluster chaos-lab \
  --services chaos-lab-mcp-server
```
Timeout: 120 seconds.

### 7. Verify Health Check
```bash
curl -s http://mcp-server.chaos-lab.local:8080/health | jq .
```
Expected: `{"status": "healthy", "tools": 8, "version": "1.0.0"}`

### 8. Verify Agent Connectivity
```bash
# Test a tool call through the MCP protocol
echo '{"method":"tools/list","id":1}' | python -m mcp_servers.chaos_lab_server
```

## Rollback
If recovery fails:
1. Revert to previous task definition revision
2. Scale service to 0, then back to desired count
3. Check CloudWatch logs: `/aws/ecs/chaos-lab-mcp-server`

## Post-Recovery
- [ ] Verify all CloudWatch alarms return to OK
- [ ] Confirm agent investigation pipeline works end-to-end
- [ ] Update incident ticket with resolution
- [ ] Schedule post-incident review if duration > 15 minutes

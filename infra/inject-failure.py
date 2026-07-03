"""
Live Failure Injection Script
==============================
Run this AFTER deploying deploy-minimal.yaml to inject real failures
that the DevOps Agent can investigate.

Usage:
    python inject-failure.py timeout     # Inject Lambda timeout
    python inject-failure.py cpu         # Inject CPU spike  
    python inject-failure.py secret      # Delete a secret
    python inject-failure.py alarm       # Misconfigure alarm
    python inject-failure.py iam         # Remove Bedrock permission
    python inject-failure.py all         # Inject all failures
    python inject-failure.py rollback    # Undo all injections
"""

import sys
import json
import time
import boto3

REGION = "us-east-1"
FUNCTION_NAME = "chaos-lab-handler"
CPU_FUNCTION = "chaos-lab-cpu-spike"
ROLE_NAME = "chaos-lab-execution-role"
SECRET_NAME = "chaos-lab/database-credentials"
STACK_NAME = "chaos-lab-minimal"


def inject_lambda_timeout():
    """Inject time.sleep(60) into Lambda with 5s timeout."""
    print("🔥 Injecting Lambda timeout...")
    
    client = boto3.client("lambda", region_name=REGION)
    
    broken_code = '''
import json
import time

def lambda_handler(event, context):
    """CHAOS: Injected sleep to cause timeout."""
    # INJECTED BY CHAOS ENGINE - This will timeout (60s sleep, 5s timeout)
    time.sleep(60)
    return {
        'statusCode': 200,
        'body': json.dumps({'status': 'this will never return'})
    }
'''
    
    import zipfile
    import io
    
    zip_buffer = io.BytesIO()
    with zipfile.ZipFile(zip_buffer, 'w', zipfile.ZIP_DEFLATED) as zf:
        zf.writestr('index.py', broken_code)
    zip_buffer.seek(0)
    
    client.update_function_code(
        FunctionName=FUNCTION_NAME,
        ZipFile=zip_buffer.read(),
    )
    
    print(f"  ✅ Updated {FUNCTION_NAME} with time.sleep(60)")
    print(f"  ⏰ Function timeout is 5s — it WILL timeout")
    
    # Invoke it to generate the error metrics
    print("  📡 Invoking function to trigger timeout alarm...")
    try:
        client.invoke(
            FunctionName=FUNCTION_NAME,
            InvocationType="Event",  # async, won't block
            Payload=json.dumps({"test": "chaos-injection"}),
        )
    except Exception as e:
        print(f"  (Expected) Invocation note: {e}")
    
    print("  🚨 CloudWatch alarm should fire within 1-2 minutes")


def inject_cpu_spike():
    """Invoke CPU spike function multiple times."""
    print("🔥 Injecting CPU spike...")
    
    client = boto3.client("lambda", region_name=REGION)
    
    for i in range(5):
        print(f"  Invoking CPU spike function ({i+1}/5)...")
        client.invoke(
            FunctionName=CPU_FUNCTION,
            InvocationType="Event",
            Payload=json.dumps({"duration": 25}),
        )
        time.sleep(1)
    
    print("  ✅ 5 CPU spike invocations queued")
    print("  📊 Check CloudWatch for Duration/CPU metrics")


def inject_delete_secret():
    """Delete the test secret from Secrets Manager."""
    print("🔥 Deleting secret from Secrets Manager...")
    
    client = boto3.client("secretsmanager", region_name=REGION)
    
    try:
        client.delete_secret(
            SecretId=SECRET_NAME,
            RecoveryWindowInDays=7,  # Can recover within 7 days
        )
        print(f"  ✅ Deleted secret: {SECRET_NAME}")
        print("  ℹ️  Recoverable within 7 days via restore-secret")
    except client.exceptions.ResourceNotFoundException:
        print(f"  ⚠️  Secret already deleted: {SECRET_NAME}")
    except Exception as e:
        print(f"  ❌ Error: {e}")


def inject_misconfigure_alarm():
    """Set alarm threshold to absurd value (always triggers)."""
    print("🔥 Misconfiguring CloudWatch alarm...")
    
    client = boto3.client("cloudwatch", region_name=REGION)
    
    client.put_metric_alarm(
        AlarmName="ChaosLab-LambdaDuration",
        MetricName="Duration",
        Namespace="AWS/Lambda",
        Dimensions=[{"Name": "FunctionName", "Value": FUNCTION_NAME}],
        Statistic="Maximum",
        Period=60,
        EvaluationPeriods=1,
        Threshold=0.001,  # Anything above 0.001ms triggers — always in ALARM
        ComparisonOperator="GreaterThanThreshold",
        AlarmDescription="CHAOS: Threshold set to 0.001 (always triggers)",
        TreatMissingData="notBreaching",
    )
    
    print("  ✅ Alarm threshold set to 0.001ms (will always be in ALARM)")
    print("  🚨 Any Lambda invocation will trigger this alarm now")


def inject_remove_bedrock_permission():
    """Remove bedrock:InvokeModel from the execution role."""
    print("🔥 Removing Bedrock permission from execution role...")
    
    client = boto3.client("iam", region_name=REGION)
    
    # Get current policy, remove bedrock permissions
    try:
        # Put a restricted policy that excludes Bedrock
        restricted_policy = {
            "Version": "2012-10-17",
            "Statement": [
                {
                    "Effect": "Allow",
                    "Action": [
                        "cloudwatch:PutMetricData",
                        "cloudwatch:GetMetricData",
                        "logs:CreateLogGroup",
                        "logs:CreateLogStream",
                        "logs:PutLogEvents",
                    ],
                    "Resource": "*",
                },
                {
                    "Effect": "Deny",
                    "Action": [
                        "bedrock:InvokeModel",
                        "bedrock:InvokeModelWithResponseStream",
                    ],
                    "Resource": "*",
                },
            ],
        }
        
        client.put_role_policy(
            RoleName=ROLE_NAME,
            PolicyName="ChaosLabAgentPolicy",
            PolicyDocument=json.dumps(restricted_policy),
        )
        
        print(f"  ✅ Removed bedrock:InvokeModel from {ROLE_NAME}")
        print("  🚨 All Bedrock calls will now return AccessDeniedException")
        print("  📋 This will show in CloudTrail within 5 minutes")
    except Exception as e:
        print(f"  ❌ Error: {e}")


def rollback_all():
    """Undo all injections."""
    print("🔄 Rolling back all injections...")
    
    # 1. Fix Lambda code
    print("\n  Restoring Lambda function code...")
    lam = boto3.client("lambda", region_name=REGION)
    
    clean_code = '''
import json

def lambda_handler(event, context):
    """Chaos Lab Handler - Normal operation (restored)."""
    return {
        'statusCode': 200,
        'body': json.dumps({
            'status': 'healthy',
            'service': 'chaos-lab-handler',
            'version': '1.0.0-restored'
        })
    }
'''
    import zipfile
    import io
    
    zip_buffer = io.BytesIO()
    with zipfile.ZipFile(zip_buffer, 'w', zipfile.ZIP_DEFLATED) as zf:
        zf.writestr('index.py', clean_code)
    zip_buffer.seek(0)
    
    lam.update_function_code(FunctionName=FUNCTION_NAME, ZipFile=zip_buffer.read())
    print("  ✅ Lambda code restored")
    
    # 2. Fix alarm threshold
    print("  Restoring alarm threshold...")
    cw = boto3.client("cloudwatch", region_name=REGION)
    cw.put_metric_alarm(
        AlarmName="ChaosLab-LambdaDuration",
        MetricName="Duration",
        Namespace="AWS/Lambda",
        Dimensions=[{"Name": "FunctionName", "Value": FUNCTION_NAME}],
        Statistic="Maximum",
        Period=60,
        EvaluationPeriods=1,
        Threshold=4500,
        ComparisonOperator="GreaterThanThreshold",
        TreatMissingData="notBreaching",
    )
    print("  ✅ Alarm threshold restored to 4500ms")
    
    # 3. Restore IAM policy
    print("  Restoring IAM policy...")
    iam = boto3.client("iam", region_name=REGION)
    full_policy = {
        "Version": "2012-10-17",
        "Statement": [
            {
                "Effect": "Allow",
                "Action": [
                    "bedrock:InvokeModel",
                    "bedrock:InvokeModelWithResponseStream",
                ],
                "Resource": "*",
            },
            {
                "Effect": "Allow",
                "Action": [
                    "cloudwatch:PutMetricData",
                    "cloudwatch:GetMetricData",
                    "cloudwatch:DescribeAlarms",
                    "logs:CreateLogGroup",
                    "logs:CreateLogStream",
                    "logs:PutLogEvents",
                ],
                "Resource": "*",
            },
        ],
    }
    iam.put_role_policy(
        RoleName=ROLE_NAME,
        PolicyName="ChaosLabAgentPolicy",
        PolicyDocument=json.dumps(full_policy),
    )
    print("  ✅ IAM policy restored (Bedrock access re-enabled)")
    
    # 4. Restore secret
    print("  Restoring secret...")
    sm = boto3.client("secretsmanager", region_name=REGION)
    try:
        sm.restore_secret(SecretId=SECRET_NAME)
        print("  ✅ Secret restored")
    except Exception as e:
        print(f"  ⚠️  Secret restore: {e}")
    
    print("\n✅ All rollbacks complete!")


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(0)
    
    action = sys.argv[1].lower()
    
    actions = {
        "timeout": inject_lambda_timeout,
        "cpu": inject_cpu_spike,
        "secret": inject_delete_secret,
        "alarm": inject_misconfigure_alarm,
        "iam": inject_remove_bedrock_permission,
        "rollback": rollback_all,
    }
    
    if action == "all":
        print("=" * 60)
        print("🔥 CHAOS LAB — INJECTING ALL FAILURES")
        print("=" * 60)
        inject_lambda_timeout()
        print()
        inject_cpu_spike()
        print()
        inject_delete_secret()
        print()
        inject_misconfigure_alarm()
        print()
        inject_remove_bedrock_permission()
        print()
        print("=" * 60)
        print("💥 ALL FAILURES INJECTED")
        print("   Wait 2-3 minutes for CloudWatch alarms to fire")
        print("   Then ask the DevOps Agent to investigate!")
        print("=" * 60)
    elif action in actions:
        actions[action]()
    else:
        print(f"Unknown action: {action}")
        print(__doc__)
        sys.exit(1)


if __name__ == "__main__":
    main()

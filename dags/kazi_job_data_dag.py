from airflow import DAG
from airflow.operators.python import PythonOperator
from datetime import datetime, timedelta
import boto3
import os
import time

# Configuration comes from the Airflow worker's environment (see .env.example).
REGION = os.environ.get("AWS_REGION", "us-east-1")
SCRAPER_COMMAND = os.environ.get("SCRAPER_COMMAND", "bash /home/ubuntu/run_scrapper.sh")

def run_scraper_via_ssm(**kwargs):
    INSTANCE_ID = os.environ["SCRAPER_EC2_INSTANCE_ID"]  # read at run time so the DAG still parses without it
    ssm = boto3.client('ssm', region_name=REGION)

    # Send command
    response = ssm.send_command(
        InstanceIds=[INSTANCE_ID],
        DocumentName='AWS-RunShellScript',
        Parameters={'commands': [SCRAPER_COMMAND]},
    )

    command_id = response['Command']['CommandId']

    # Poll for result
    for _ in range(10):  # Max 10 tries (about 50 seconds)
        time.sleep(5)
        output = ssm.get_command_invocation(
            CommandId=command_id,
            InstanceId=INSTANCE_ID
        )
        status = output['Status']
        if status in ['Success', 'Failed', 'Cancelled', 'TimedOut']:
            break

    # Debug output
    print("SSM Status:", status)
    print("StdOut:", output.get('StandardOutputContent', ''))
    print("StdErr:", output.get('StandardErrorContent', ''))

    # Handle failure
    if status != 'Success':
        raise Exception(f"SSM command failed: {output.get('StandardErrorContent', 'No error info')}")

# DAG definition
default_args = {
    'owner': 'airflow',
    'depends_on_past': False,
    'retries': 2,
    'retry_delay': timedelta(minutes=5),
}

with DAG(
    'kazi_job_scraper',
    default_args=default_args,
    description='Trigger scraper on EC2 via SSM',
    schedule_interval='@hourly',
    start_date=datetime(2024, 1, 1),
    catchup=False,
    tags=['kazi', 'scraper']
) as dag:

    trigger_scraper = PythonOperator(
        task_id='trigger_scraper_via_ssm',
        python_callable=run_scraper_via_ssm,
    )

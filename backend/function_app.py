"""Azure Functions entry point (Flex Consumption, Python v2 model; ADR-0002).

All imports come before `app = ...`: the module-level name `app` shadows the `app` package afterwards.
Queue names are binding expressions resolved from the SCAN_QUEUE_NAME / WEBHOOK_QUEUE_NAME app settings, the same
settings the API uses to enqueue (infra/main.bicep, local.settings.sample.json).
"""

from __future__ import annotations

import azure.functions as func

from app.main import create_app
from app.timers import run_monthly_overage, run_outbox_dispatch, run_platform_rollup, run_retention_sweep
from app.worker import handle_scan_job, handle_webhook_job

app = func.AsgiFunctionApp(app=create_app(), http_auth_level=func.AuthLevel.ANONYMOUS)


@app.queue_trigger(arg_name="msg", queue_name="%SCAN_QUEUE_NAME%", connection="AzureWebJobsStorage")
def process_scan(msg: func.QueueMessage) -> None:
    handle_scan_job(msg.get_json(), dequeue_count=msg.dequeue_count or 1)


@app.queue_trigger(arg_name="msg", queue_name="%WEBHOOK_QUEUE_NAME%", connection="AzureWebJobsStorage")
def deliver_webhook(msg: func.QueueMessage) -> None:
    handle_webhook_job(msg.get_json(), dequeue_count=msg.dequeue_count or 1)


@app.timer_trigger(arg_name="timer", schedule="0 0 3 1 * *", run_on_startup=False)
def monthly_overage(timer: func.TimerRequest) -> None:
    run_monthly_overage()


@app.timer_trigger(arg_name="timer", schedule="0 30 2 * * *", run_on_startup=False)
def retention_sweep(timer: func.TimerRequest) -> None:
    run_retention_sweep()


@app.timer_trigger(arg_name="timer", schedule="0 15 1 * * *", run_on_startup=False)
def platform_rollup(timer: func.TimerRequest) -> None:
    run_platform_rollup()


@app.timer_trigger(arg_name="timer", schedule="0 * * * * *", run_on_startup=False)
def outbox_dispatch(timer: func.TimerRequest) -> None:
    run_outbox_dispatch()

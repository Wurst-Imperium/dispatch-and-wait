import json
import os
import requests
import util
from pydantic import BaseModel
from typing import Literal

CheckStatus = Literal[
	"completed",
	"expected",
	"failure",
	"in_progress",
	"pending",
	"queued",
	"requested",
	"startup_failure",
	"waiting",
]


CheckConclusion = Literal[
	"action_required",
	"cancelled",
	"failure",
	"neutral",
	"skipped",
	"stale",
	"success",
	"timed_out",
]


class WorkflowRunStep(BaseModel):
	name: str
	status: CheckStatus
	conclusion: CheckConclusion | None = None

	def is_failed(self) -> bool:
		return self.conclusion and self.conclusion not in ["success", "neutral", "skipped"]


class WorkflowRunJob(BaseModel):
	name: str
	status: CheckStatus
	conclusion: CheckConclusion | None = None
	steps: list[WorkflowRunStep]

	def is_failed(self) -> bool:
		return self.conclusion and self.conclusion not in ["success", "neutral", "skipped"]


class WorkflowRun(BaseModel):
	id: int
	status: CheckStatus
	conclusion: CheckConclusion | None = None
	html_url: str

	def is_started(self) -> bool:
		return self.is_finished() or self.status not in [
			"pending",
			"queued",
			"requested",
			"waiting",
		]

	def is_finished(self) -> bool:
		return self.conclusion is not None

	def is_successful(self) -> bool:
		return self.conclusion in ["success", "neutral", "skipped"]


class DispatchResult(BaseModel):
	workflow_run_id: int
	html_url: str


headers = {
	"Authorization": f"Bearer {os.getenv("GITHUB_TOKEN")}",
	"X-GitHub-Api-Version": "2022-11-28",
}


def dispatch_workflow(
	owner: str, repo: str, workflow: str, ref: str, inputs: dict
) -> DispatchResult | None:
	try:
		url = f"https://api.github.com/repos/{owner}/{repo}/actions/workflows/{workflow}/dispatches"
		payload = {"ref": ref, "inputs": inputs, "return_run_details": True}
		response = requests.post(url, headers=headers, json=payload, timeout=30)
		response.raise_for_status()
		result = DispatchResult.model_validate(response.json())
		util.log(
			f"Successfully dispatched workflow:\n"
			f"  Ref: {owner}/{repo}@{ref}\n"
			f"  File: {workflow}\n"
			f"  Inputs: {json.dumps(inputs)}\n"
			f"  Run ID: {result.workflow_run_id}\n"
			f"  Run URL: {result.html_url}\n"
			f"  Status: {response.status_code}\n"
			f"  Response: {response.text}"
		)
		return result
	except Exception as e:
		util.gh_error(
			f"Failed to dispatch workflow:\n"
			f"  Ref: {owner}/{repo}@{ref}\n"
			f"  File: {workflow}\n"
			f"  Inputs: {json.dumps(inputs)}\n"
			f"  Status: {_get_status_code(e)}\n"
			f"  Response: {_get_response_text(e)}"
		)
		util.gh_traceback()
		return None


def get_workflow_run(owner: str, repo: str, run_id: int) -> WorkflowRun | None:
	try:
		url = f"https://api.github.com/repos/{owner}/{repo}/actions/runs/{run_id}"
		response = requests.get(url, headers=headers, timeout=30)
		response.raise_for_status()
		return WorkflowRun.model_validate(response.json())
	except Exception as e:
		util.gh_error(
			f"Failed to get workflow run:\n"
			f"  Repo: {owner}/{repo}\n"
			f"  Run ID: {run_id}\n"
			f"  Status: {_get_status_code(e)}\n"
			f"  Response: {_get_response_text(e)}"
		)
		util.gh_traceback()
		return None


def list_workflow_run_jobs(owner: str, repo: str, run_id: int) -> list[WorkflowRunJob]:
	try:
		url = f"https://api.github.com/repos/{owner}/{repo}/actions/runs/{run_id}/jobs"
		response = requests.get(url, headers=headers, timeout=30)
		response.raise_for_status()
		return [WorkflowRunJob.model_validate(job) for job in response.json().get("jobs", [])]
	except Exception as e:
		util.gh_error(
			f"Failed to list workflow run jobs:\n"
			f"  Repo: {owner}/{repo}\n"
			f"  Run ID: {run_id}\n"
			f"  Status: {_get_status_code(e)}\n"
			f"  Response: {_get_response_text(e)}"
		)
		util.gh_traceback()
		return []


def _get_status_code(e: Exception) -> str:
	try:
		return e.response.status_code
	except Exception:
		return "Unknown"


def _get_response_text(e: Exception) -> str:
	try:
		return e.response.text
	except Exception:
		return "Unknown"

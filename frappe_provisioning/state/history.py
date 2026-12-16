"""Optional durable, value-free execution history contract."""

import re
from abc import ABC, abstractmethod
from datetime import UTC, datetime, timedelta
from uuid import uuid4

from frappe_provisioning.engine.json_values import dumps, loads
from frappe_provisioning.engine.resource import ProvisioningError

OPERATIONS = {"apply", "adopt", "recover"}
STATUSES = {"running", "completed", "failed", "interrupted"}
OUTCOMES = {"pending", "committed", "rolled_back_open_transaction", "state_committed", "unknown"}
KINDS = {
	"started",
	"batch_apply",
	"batch_completed",
	"execution_completed",
	"execution_failed",
	"transaction_settled",
	"interrupted",
	"state_finalization_failed",
}
SUMMARY_FIELDS = (
	"run_id",
	"operation",
	"status",
	"actor",
	"consumers",
	"started_at",
	"completed_at",
	"transaction_outcome",
	"schema_attempted",
	"last_sequence",
)


def utc_now(moment=None):
	moment = moment or datetime.now(UTC)
	return moment.isoformat(timespec="microseconds").replace("+00:00", "Z")


def retention_cutoff(days):
	"""Return the started_at bound for runs older than `days` whole days."""
	if type(days) is not int or days < 1:
		raise ProvisioningError("history retention must be a whole number of days, at least 1")
	return utc_now(datetime.now(UTC) - timedelta(days=days))


def check_cutoff(before):
	if not isinstance(before, str) or not re.fullmatch(
		r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{6}Z", before
	):
		raise ProvisioningError("history prune bound must be a UTC timestamp")
	return before


def prune_result(before, runs, events, applied):
	return {
		"format_version": 1,
		"operation": "history_prune",
		"before": before,
		"runs": runs,
		"events": events,
		"applied": applied,
	}


def check_run_id(run_id):
	if not isinstance(run_id, str) or not re.fullmatch(r"[0-9a-f]{32}", run_id):
		raise ProvisioningError("invalid history run ID")
	return run_id


def check_page(limit, after=0):
	if type(limit) is not int or not 1 <= limit <= 200 or type(after) is not int or after < 0:
		raise ProvisioningError("history limits must be 1..200 and event cursor must be non-negative")


def copy_wire(value):
	return loads(dumps(value))


def check_report(report):
	if not isinstance(report, dict) or report.get("values_included") is not False:
		raise ProvisioningError("history reports must exclude values")
	stack = [report]
	while stack:
		item = stack.pop()
		if isinstance(item, dict):
			if set(item) & {"before", "after", "spec", "sql", "traceback", "message"}:
				raise ProvisioningError("history reports cannot contain values or native diagnostics")
			stack.extend(item.values())
		elif isinstance(item, list):
			stack.extend(item)
	return copy_wire(report)


def check_event(kind, data, updates):
	if (
		kind not in KINDS
		or not isinstance(data, dict)
		or set(data)
		- {"report", "references", "transaction_outcome", "schema_commits_possible", "error_type"}
	):
		raise ProvisioningError("unsupported history event")
	if "report" in data:
		check_report(data["report"])
	if "error_type" in data and (
		not isinstance(data["error_type"], str)
		or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_.]*", data["error_type"])
	):
		raise ProvisioningError("history accepts exception types, never exception messages")
	if set(updates) - {"status", "transaction_outcome", "schema_attempted", "completed_at", "result"}:
		raise ProvisioningError("immutable history header cannot be changed")
	if "status" in updates and updates["status"] not in STATUSES:
		raise ProvisioningError("invalid history status")
	if "transaction_outcome" in updates and updates["transaction_outcome"] not in OUTCOMES:
		raise ProvisioningError("invalid history transaction outcome")
	if updates.get("result") is not None:
		check_report(updates["result"])
	return copy_wire(data), copy_wire(updates)


def check_start(record):
	if not isinstance(record, dict) or set(record) != {*SUMMARY_FIELDS, "format_version", "result"}:
		raise ProvisioningError("invalid history header")
	check_run_id(record["run_id"])
	if (
		type(record["format_version"]) is not int
		or record["format_version"] != 1
		or record["operation"] not in OPERATIONS
		or record["status"] != "running"
		or record["transaction_outcome"] != "pending"
		or type(record["last_sequence"]) is not int
		or record["last_sequence"] != 1
		or record["result"] is not None
	):
		raise ProvisioningError("invalid initial history state")
	if (
		not isinstance(record["actor"], str)
		or not record["actor"]
		or type(record["schema_attempted"]) is not bool
		or record["schema_attempted"]
		or record["completed_at"] is not None
	):
		raise ProvisioningError("invalid initial history metadata")
	if not isinstance(record["consumers"], list) or any(
		not isinstance(app, str) or not app for app in record["consumers"]
	):
		raise ProvisioningError("history consumers must be explicit names")
	return copy_wire(record)


def new_record(operation, consumers, actor, *, run_id=None):
	return check_start(
		{
			"format_version": 1,
			"run_id": run_id or uuid4().hex,
			"operation": operation,
			"status": "running",
			"actor": actor,
			"consumers": sorted(set(consumers)),
			"started_at": utc_now(),
			"completed_at": None,
			"transaction_outcome": "pending",
			"schema_attempted": False,
			"last_sequence": 1,
			"result": None,
		}
	)


def summary(record):
	return {field: record[field] for field in SUMMARY_FIELDS}


class HistoryStore(ABC):
	"""Optional StateStore capability; each write is durable independently of resource rollback."""

	@abstractmethod
	def start_run(self, record):
		"""Atomically persist the initial header and started event."""

	@abstractmethod
	def append_event(self, run_id, kind, data, *, updates=None):
		"""Atomically append a sequential event and update mutable header fields."""

	@abstractmethod
	def pending_runs(self, *, limit=200):
		"""Read pending transaction outcomes without changing them."""

	@abstractmethod
	def list_runs(self, *, consumer=None, limit=50, before=None):
		"""Return a versioned summary page and opaque next_cursor."""

	@abstractmethod
	def get_run(self, run_id, *, limit=100, after=0):
		"""Return a versioned run detail and an event page; reads never recover runs."""

	def prune_runs(self, *, before, dry_run=True):
		"""Count or delete settled runs started before `before`; pending runs are always kept.

		Optional so existing history backends stay compatible; unsupported backends refuse explicitly."""
		raise ProvisioningError("history backend does not support pruning")

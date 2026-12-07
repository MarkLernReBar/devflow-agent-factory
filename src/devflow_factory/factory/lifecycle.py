"""Factory lifecycle: intake -> contract -> sign-off -> implement -> verify -> done."""

from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timezone
from typing import Any

from devflow_factory.factory.io_util import FactoryIOError, dump_json, load_data
from devflow_factory.factory.pack import FactoryPack
from devflow_factory.factory.schema import LIFECYCLE_STAGES

__all__ = ["LIFECYCLE_STAGES", "FactoryEngine"]


def utc_now() -> str:
    return (
        datetime.now(timezone.utc)
        .replace(microsecond=0)
        .isoformat()
        .replace("+00:00", "Z")
    )


def empty_state() -> dict[str, Any]:
    return {
        "schema_version": 1,
        "queue": [],
        "active_contract": None,
        "phase": "intake",
        "updated_at": utc_now(),
    }


class FactoryEngine:
    """Owns pack state writes for the deterministic factory lifecycle."""

    def __init__(self, pack: FactoryPack) -> None:
        self.pack = pack

    # --- persistence -----------------------------------------------------

    def load_state(self) -> dict[str, Any]:
        path = self.pack.path("state")
        if not path.is_file():
            return empty_state()
        data = load_data(path)
        if not isinstance(data, dict):
            raise FactoryIOError(f"{path} must be a mapping")
        return data

    def save_state(self, state: dict[str, Any]) -> None:
        state = dict(state)
        state["updated_at"] = utc_now()
        dump_json(self.pack.path("state"), state)

    def load_contract(self) -> dict[str, Any] | None:
        path = self.pack.path("contract")
        if not path.is_file():
            return None
        data = load_data(path)
        if data is None:
            return None
        if not isinstance(data, dict):
            raise FactoryIOError(f"{path} must be a mapping")
        return data

    def save_contract(self, contract: dict[str, Any]) -> None:
        dump_json(self.pack.path("contract"), contract)

    # --- lifecycle verbs -------------------------------------------------

    def next_action(self) -> dict[str, Any]:
        state = self.load_state()
        contract = self.load_contract()
        phase = self._derive_phase(state, contract)
        state["phase"] = phase
        self.save_state(state)

        if phase == "intake":
            queue = state.get("queue") or []
            if queue:
                item = queue[0]
                return {
                    "phase": phase,
                    "action": "contract-new",
                    "summary": (
                        "Create contract for queued item: "
                        f"{item.get('title') or item.get('id')}"
                    ),
                    "queue_item": item,
                    "agent": item.get("agent") or "coordinator-agent",
                    "hint": "devflow-factory factory contract-new --title ... --surfaces ...",
                }
            return {
                "phase": phase,
                "action": "intake",
                "summary": "No active contract or queue; enqueue work or create a contract",
                "agent": "coordinator-agent",
                "hint": "devflow-factory factory queue enqueue --title '...' --surface <key>",
            }

        assert contract is not None
        if phase == "sign-off":
            pending = [
                s
                for s in contract.get("surface_signoffs") or []
                if s.get("status") in (None, "", "pending")
            ]
            first = pending[0] if pending else {}
            return {
                "phase": phase,
                "action": "record-signoff",
                "summary": f"Collect sign-off for surface `{first.get('surface')}`",
                "agent": first.get("agent") or "coordinator-agent",
                "pending": pending,
                "hint": (
                    "devflow-factory factory record-signoff "
                    "--surface <key> --status approved --notes '...'"
                ),
            }

        if phase == "implement":
            return {
                "phase": phase,
                "action": "implement",
                "summary": f"Implement contract: {contract.get('task')}",
                "agent": contract.get("owner") or "coordinator-agent",
                "contract": {
                    "task": contract.get("task"),
                    "surfaces": contract.get("surfaces"),
                },
                "hint": (
                    "Implement against owned surfaces, then run "
                    "devflow-factory factory validate"
                ),
            }

        if phase == "verify":
            return {
                "phase": phase,
                "action": "validate",
                "summary": "Validate sign-offs and required checks",
                "agent": "coordinator-agent",
                "hint": "devflow-factory factory validate",
            }

        if phase == "done":
            return {
                "phase": phase,
                "action": "done",
                "summary": "Contract complete; mark done and advance queue",
                "agent": "coordinator-agent",
                "hint": "devflow-factory factory done",
            }

        return {
            "phase": "contract",
            "action": "record-signoff",
            "summary": f"Contract ready: {contract.get('task')}. Begin sign-offs.",
            "agent": contract.get("owner") or "coordinator-agent",
            "hint": "devflow-factory factory record-signoff --surface <key> --status approved",
        }

    def contract_new(
        self,
        *,
        title: str,
        surfaces: list[str],
        owner: str = "coordinator-agent",
        risk: str = "low",
        notes: str = "",
        queue_item_id: str | None = None,
    ) -> dict[str, Any]:
        unknown = [s for s in surfaces if s not in self.pack.surfaces]
        if unknown:
            raise FactoryIOError(f"unknown surfaces: {unknown}")
        if not surfaces:
            raise FactoryIOError("at least one surface is required")

        signoffs = []
        for key in surfaces:
            surface = self.pack.surfaces[key]
            signoffs.append(
                {
                    "surface": key,
                    "agent": surface.owner,
                    "role": "direct",
                    "status": "pending",
                    "notes": "",
                    "signed_at": None,
                }
            )

        now = utc_now()
        contract: dict[str, Any] = {
            "task": title,
            "owner": owner,
            "surfaces": list(surfaces),
            "impacted_surfaces": [],
            "risk": risk,
            "notes": notes,
            "factory_status": "active",
            "queue_item_id": queue_item_id,
            "required_checks": ["surface-boundary", "surface-signoffs"],
            "flow": {
                "wip_limit": int(self.pack.manifest.flow.get("wip_limit") or 1),
                "started_at": now,
                "stage_timestamps": {"contract_created_at": now},
            },
            "surface_signoffs": signoffs,
        }
        self.save_contract(contract)

        state = self.load_state()
        queue = list(state.get("queue") or [])
        if queue_item_id:
            queue = [q for q in queue if q.get("id") != queue_item_id]
        elif queue and queue[0].get("title") == title:
            queue = queue[1:]
        state["queue"] = queue
        state["active_contract"] = {
            "task": title,
            "factory_status": "active",
            "surfaces": list(surfaces),
        }
        state["phase"] = "sign-off"
        self.save_state(state)
        return contract

    def record_signoff(
        self,
        *,
        surface: str,
        status: str,
        notes: str = "",
        agent: str | None = None,
    ) -> dict[str, Any]:
        status_norm = status.strip().lower()
        if status_norm not in {"approved", "waived", "rejected", "pending"}:
            raise FactoryIOError("status must be approved|waived|rejected|pending")
        contract = self.load_contract()
        if contract is None:
            raise FactoryIOError("no active contract")
        found = False
        for entry in contract.get("surface_signoffs") or []:
            if entry.get("surface") == surface:
                entry["status"] = status_norm
                entry["notes"] = notes
                entry["signed_at"] = utc_now() if status_norm != "pending" else None
                if agent:
                    entry["agent"] = agent
                found = True
                break
        if not found:
            raise FactoryIOError(f"surface {surface} not in contract sign-offs")

        flow = contract.setdefault("flow", {})
        stamps = flow.setdefault("stage_timestamps", {})
        stamps["last_signoff_at"] = utc_now()
        if status_norm == "rejected":
            contract["factory_status"] = "blocked"
        self.save_contract(contract)

        state = self.load_state()
        state["phase"] = self._derive_phase(state, contract)
        state["active_contract"] = {
            "task": contract.get("task"),
            "factory_status": contract.get("factory_status"),
            "surfaces": contract.get("surfaces"),
        }
        self.save_state(state)
        return contract

    def validate(self) -> dict[str, Any]:
        contract = self.load_contract()
        if contract is None:
            raise FactoryIOError("no active contract to validate")
        errors: list[str] = []
        for entry in contract.get("surface_signoffs") or []:
            status = entry.get("status")
            if status not in {"approved", "waived"}:
                errors.append(
                    f"surface {entry.get('surface')} sign-off is {status or 'missing'}"
                )
            if status in {"approved", "waived"} and not (entry.get("notes") or "").strip():
                errors.append(
                    f"surface {entry.get('surface')} sign-off needs notes/evidence"
                )

        unknown = [
            s for s in contract.get("surfaces") or [] if s not in self.pack.surfaces
        ]
        if unknown:
            errors.append(f"unknown surfaces in contract: {unknown}")

        ok = not errors
        flow = contract.setdefault("flow", {})
        stamps = flow.setdefault("stage_timestamps", {})
        stamps["last_validated_at"] = utc_now()
        flow["last_validation_status"] = "passed" if ok else "failed"
        if ok and contract.get("factory_status") != "done":
            contract["factory_status"] = "verified"
        self.save_contract(contract)

        state = self.load_state()
        state["phase"] = self._derive_phase(state, contract)
        self.save_state(state)
        return {"ok": ok, "errors": errors, "phase": state["phase"]}

    def done(self) -> dict[str, Any]:
        result = self.validate()
        if not result["ok"]:
            raise FactoryIOError("cannot mark done: " + "; ".join(result["errors"]))
        contract = self.load_contract()
        assert contract is not None
        now = utc_now()
        contract["factory_status"] = "done"
        flow = contract.setdefault("flow", {})
        flow["completed_at"] = now
        stamps = flow.setdefault("stage_timestamps", {})
        stamps["completed_at"] = now
        self.save_contract(contract)

        state = self.load_state()
        state["active_contract"] = deepcopy(contract)
        state["phase"] = "intake"
        history = state.setdefault("history", [])
        history.insert(0, {"task": contract.get("task"), "completed_at": now})
        state["history"] = history[:20]
        self.save_state(state)
        return {"ok": True, "task": contract.get("task"), "next": self.next_action()}

    def sync(self) -> dict[str, Any]:
        state = self.load_state()
        contract = self.load_contract()
        state["phase"] = self._derive_phase(state, contract)
        if contract:
            state["active_contract"] = {
                "task": contract.get("task"),
                "factory_status": contract.get("factory_status"),
                "surfaces": contract.get("surfaces"),
            }
        self.save_state(state)
        return state

    # --- queue -----------------------------------------------------------

    def queue_list(self) -> list[dict[str, Any]]:
        return list(self.load_state().get("queue") or [])

    def queue_enqueue(
        self,
        *,
        title: str,
        surface: str,
        agent: str | None = None,
        front: bool = False,
        item_id: str | None = None,
    ) -> dict[str, Any]:
        if surface not in self.pack.surfaces:
            raise FactoryIOError(f"unknown surface: {surface}")
        state = self.load_state()
        queue = list(state.get("queue") or [])
        item = {
            "id": item_id
            or f"q-{len(queue) + 1}-{int(datetime.now(timezone.utc).timestamp())}",
            "title": title,
            "surface": surface,
            "agent": agent or self.pack.surfaces[surface].owner,
            "enqueued_at": utc_now(),
        }
        if front:
            queue.insert(0, item)
        else:
            queue.append(item)
        state["queue"] = queue
        self.save_state(state)
        return item

    def queue_bump(self, item_id: str) -> dict[str, Any]:
        state = self.load_state()
        queue = list(state.get("queue") or [])
        match = None
        remaining = []
        for item in queue:
            if item.get("id") == item_id and match is None:
                match = item
            else:
                remaining.append(item)
        if match is None:
            raise FactoryIOError(f"queue item not found: {item_id}")
        state["queue"] = [match, *remaining]
        self.save_state(state)
        return match

    # --- internals -------------------------------------------------------

    def _derive_phase(
        self, state: dict[str, Any], contract: dict[str, Any] | None
    ) -> str:
        if contract is None or contract.get("factory_status") == "done":
            return "intake"
        status = contract.get("factory_status")
        if status == "blocked":
            return "sign-off"
        if status == "verified":
            return "done"
        signoffs = contract.get("surface_signoffs") or []
        if not signoffs:
            return "contract"
        if any(s.get("status") in (None, "", "pending") for s in signoffs):
            return "sign-off"
        if any(s.get("status") == "rejected" for s in signoffs):
            return "sign-off"
        validation = (contract.get("flow") or {}).get("last_validation_status")
        if validation == "passed":
            return "done"
        if validation == "failed":
            return "verify"
        if state.get("phase") == "verify":
            return "verify"
        return "implement"

"""Portable factory lifecycle: intake to done on a temporary pack."""

from __future__ import annotations

from pathlib import Path

from devflow_factory.factory import FactoryEngine, init_pack, load_pack


def test_lifecycle_queue_to_done(tmp_path: Path) -> None:
    pack_root = tmp_path / "demo_pack"
    init_pack(pack_root, name="demo_pack", project=False)
    pack = load_pack(pack_root)
    engine = FactoryEngine(pack)

    nxt = engine.next_action()
    assert nxt["phase"] == "intake"
    assert nxt["action"] in {"intake", "contract-new"}

    item = engine.queue_enqueue(title="Ship checklist", surface="app_core", front=True)
    nxt = engine.next_action()
    assert nxt["action"] == "contract-new"
    assert nxt["queue_item"]["id"] == item["id"]

    contract = engine.contract_new(
        title="Ship checklist",
        surfaces=["app_core", "docs"],
        queue_item_id=item["id"],
    )
    assert contract["factory_status"] == "active"
    assert len(contract["surface_signoffs"]) == 2

    nxt = engine.next_action()
    assert nxt["phase"] == "sign-off"

    for surface in ("app_core", "docs"):
        engine.record_signoff(
            surface=surface,
            status="approved",
            notes=f"ok for {surface}",
        )

    nxt = engine.next_action()
    assert nxt["phase"] == "implement"

    validated = engine.validate()
    assert validated["ok"] is True
    assert validated["phase"] == "done"

    done = engine.done()
    assert done["ok"] is True
    assert done["task"] == "Ship checklist"
    assert engine.next_action()["phase"] == "intake"

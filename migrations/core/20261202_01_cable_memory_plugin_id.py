"""Carry the released memory plugin's settings and ledger state to cable."""
from __future__ import annotations

import sqlite3
from contextlib import closing

from yoyo import step

from agent.migrations.context import current_migration_context
from agent.migrations.successors import rename_row
from agent.plugin_composition.config_input import config_refs, load_config, save_config

__depends__ = {"20261111_01_patch_follows_preset"}

_NEW_OWNER = "plugin:cable@release"


def upgrade(connection: sqlite3.Connection) -> None:
    workspace = current_migration_context().workspace
    old_data = workspace / "plugin-data" / "akasha-release"
    new_data = workspace / "plugin-data" / "cable-release"
    if old_data.exists():
        config, _ = load_config(old_data)
        if (old_data / "config.input.json").is_file():
            if config_refs(config):
                raise ValueError("cable memory configuration has owner-bound credential references")
            if (new_data / "config.input.json").exists():
                current, _ = load_config(new_data)
                if current != config:
                    raise ValueError("cable memory already has different settings")
            else:
                save_config(new_data, config)

    database = workspace / "sessions.db"
    if database.exists():
        with closing(sqlite3.connect(database)) as ledger, ledger:
            ledger.execute("BEGIN IMMEDIATE")
            if ledger.execute("SELECT 1 FROM sqlite_master WHERE name='owner_records'").fetchone():
                for old_owner in ("plugin:akasha@release", "plugin:akasha"):
                    records = ledger.execute(
                        """SELECT owner, key, version, value FROM owner_records
                           WHERE owner = ? OR substr(owner, 1, ?) = ?""",
                        (old_owner, len(old_owner) + 1, old_owner + ":"),
                    ).fetchall()
                    for owner, key, version, value in records:
                        new_owner = _NEW_OWNER + owner[len(old_owner):]
                        ledger.execute(
                            "INSERT OR IGNORE INTO owner_records (owner, key, version, value) VALUES (?, ?, ?, ?)",
                            (new_owner, key, version, value),
                        )
                        current = ledger.execute(
                            "SELECT version, value FROM owner_records WHERE owner = ? AND key = ?",
                            (new_owner, key),
                        ).fetchone()
                        if current != (version, value):
                            raise ValueError("cable memory already has conflicting ledger records")
                        ledger.execute("DELETE FROM owner_records WHERE owner = ? AND key = ?", (owner, key))


    rename_row("akasha", "cable", "cable-memory-plugin-id")


steps = [step(upgrade, None)]

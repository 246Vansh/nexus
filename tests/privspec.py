"""Privilege oracle: spec loader, stage derivation, catalog snapshot, diff, effective cross-check.

No pytest imports. Task 2 plan s4.1-s4.4. Step 2 stubs: every function raises NotImplementedError.
"""
from pathlib import Path
from typing import NamedTuple

import g2db

SPEC_PATH: Path = g2db.ROOT / "spec" / "privileges.yaml"
LOCK_PATH: Path = g2db.ROOT / "spec" / "privileges.final.sha256"
PUBLIC = "PUBLIC"


class AclEntry(NamedTuple):
    kind: str            # database | schema | table | column | function | type | default_acl
    object: str
    column: str | None
    grantee: str         # role name or PUBLIC
    privilege: str
    grantable: bool
    grantor: str


class CatalogObject(NamedTuple):
    kind: str            # schema | table | function | type
    name: str
    owner: str
    oid: int
    columns: tuple[str, ...] = ()
    security_definer: bool | None = None


class Mismatch(NamedTuple):
    grantee: str
    kind: str            # schema | table | column | function | type
    object: str
    column: str | None
    privilege: str
    effective: bool
    expected: bool


def load_privilege_spec(path: Path = SPEC_PATH) -> dict:
    raise NotImplementedError


def stage_of_migration(spec: dict, migration_id: str) -> str:
    raise NotImplementedError


def applied_stage(conn, spec: dict | None = None) -> str:
    raise NotImplementedError


def expected_acl(spec: dict, stage: str, *, ignore_since: bool = False) -> frozenset[AclEntry]:
    raise NotImplementedError


def actual_acl(conn) -> frozenset[AclEntry]:
    raise NotImplementedError


def diff(expected, actual) -> tuple[frozenset[AclEntry], frozenset[AclEntry]]:
    raise NotImplementedError


def catalog_objects(conn) -> list[CatalogObject]:
    raise NotImplementedError


def catalog_owners(conn) -> dict[tuple[str, str], str]:
    raise NotImplementedError


def effective_from_catalog(objects, has_priv, expected, grantees):
    raise NotImplementedError


def effective_mismatches(conn, spec: dict, stage: str, *, grantees=None, objects=None):
    raise NotImplementedError


def spec_objects(spec: dict, stage: str, kind: str) -> dict[str, dict]:
    raise NotImplementedError


def ownership_mismatches(conn, spec: dict, stage: str) -> list[tuple[str, str | None, str | None]]:
    raise NotImplementedError


def final_lock_digest(spec: dict) -> str:
    raise NotImplementedError

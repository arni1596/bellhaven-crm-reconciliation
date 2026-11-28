"""Shared records. Matching and writes depend on these shapes, not on the UI."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field


@dataclass
class Facility:
    slug: str
    url: str
    name: str
    street: str
    city: str
    state: str
    zip: str
    care_offerings: tuple[str, ...] = ()
    phone: str = ""
    administrator: str = ""
    in_directory: bool = True

    def to_dict(self) -> dict:
        data = asdict(self)
        data["care_offerings"] = list(self.care_offerings)
        return data

    @classmethod
    def from_dict(cls, data: dict) -> "Facility":
        offerings = data.get("care_offerings") or []
        return cls(
            slug=data["slug"],
            url=data.get("url") or "",
            name=data["name"],
            street=data.get("street") or data.get("address") or "",
            city=data.get("city") or "",
            state=data.get("state") or "",
            zip=data.get("zip") or "",
            care_offerings=tuple(offerings),
            phone=data.get("phone") or "",
            administrator=data.get("administrator") or "",
            in_directory=bool(data.get("in_directory", True)),
        )


@dataclass
class Proposal:
    key: str
    category: str
    confidence: str
    executable: bool
    title: str
    facility: dict | None
    accounts: list[dict]
    evidence: list[str]
    discrepancy: str
    proposed_change: str
    reason: str
    risk: str
    action: dict
    basis: dict
    field_changes: list[dict] = field(default_factory=list)
    fingerprint: str = ""

    def to_dict(self) -> dict:
        return asdict(self)

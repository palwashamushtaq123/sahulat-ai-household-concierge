import csv
import json
from pathlib import Path
from typing import Any

from config import MAX_SESSION_SPEND_PKR
from storage import SahulatStorage

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"


class SahulatTools:
    """Domain tools for providers, availability, bookings, wallet, and policy FAQ."""

    def __init__(self, storage: SahulatStorage) -> None:
        self.storage = storage
        self.services = self._load_services()
        self.providers = self._load_providers()
        self.availability = self._load_availability()
        self.policy_text = self._load_policies()

    def _load_services(self) -> list[dict[str, Any]]:
        path = DATA_DIR / "services.csv"
        if not path.exists():
            return []
        rows = []
        with open(path, mode="r", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                rows.append({
                    "service_id": r.get("service_id", "").strip(),
                    "category": r.get("category", "").strip(),
                    "service_name": r.get("service_name", "").strip(),
                    "min_price_pkr": int(float(r.get("min_price_pkr", 0) or 0)),
                    "max_price_pkr": int(float(r.get("max_price_pkr", 0) or 0)),
                })
        return rows

    def _load_providers(self) -> list[dict[str, Any]]:
        json_path = DATA_DIR / "providers.json"
        service_map = {s["service_id"]: s for s in self.services}

        if json_path.exists():
            with open(json_path, mode="r", encoding="utf-8") as f:
                data = json.load(f)
            providers = []
            for item in data:
                sid = str(item.get("service_id", "")).strip()
                svc = service_map.get(sid, {})
                areas_raw = str(item.get("areas_served", ""))
                areas = [a.strip() for a in areas_raw.split(";") if a.strip()]
                min_p = item.get("min_price_pkr", svc.get("min_price_pkr", 1500))
                max_p = item.get("max_price_pkr", svc.get("max_price_pkr", 4500))
                providers.append({
                    "provider_id": str(item.get("provider_id", "")).strip(),
                    "provider_name": str(item.get("provider_name", "")).strip(),
                    "service_id": sid,
                    "service_name": str(item.get("service_name") or svc.get("service_name") or sid).strip(),
                    "category": str(item.get("category") or svc.get("category") or "General").strip(),
                    "areas_served": areas,
                    "rating_avg": float(item.get("rating_avg", 4.0) or 4.0),
                    "years_experience": int(float(item.get("years_experience", 1) or 1)),
                    "verified": bool(item.get("verified", True)),
                    "min_price_pkr": int(float(min_p or 1500)),
                    "max_price_pkr": int(float(max_p or 4500)),
                })
            return providers

        csv_path = DATA_DIR / "providers.csv"
        providers = []
        if csv_path.exists():
            with open(csv_path, mode="r", encoding="utf-8") as f:
                for r in csv.DictReader(f):
                    sid = r.get("service_id", "").strip()
                    svc = service_map.get(sid, {})
                    areas = [a.strip() for a in r.get("areas_served", "").split(";") if a.strip()]
                    providers.append({
                        "provider_id": r.get("provider_id", "").strip(),
                        "provider_name": r.get("provider_name", "").strip(),
                        "service_id": sid,
                        "service_name": svc.get("service_name", sid),
                        "category": r.get("category", svc.get("category", "General")).strip(),
                        "areas_served": areas,
                        "rating_avg": float(r.get("rating_avg", 4.0) or 4.0),
                        "years_experience": int(float(r.get("years_experience", 1) or 1)),
                        "verified": str(r.get("verified", "True")).lower() in ("true", "1", "yes"),
                        "min_price_pkr": int(svc.get("min_price_pkr", 1500)),
                        "max_price_pkr": int(svc.get("max_price_pkr", 4500)),
                    })
        return providers

    def _load_availability(self) -> list[dict[str, str]]:
        path = DATA_DIR / "provider_availability.csv"
        if not path.exists():
            return []
        slots = []
        with open(path, mode="r", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                pid = r.get("provider_id", "").strip()
                dt = r.get("date", "").strip()
                sl = r.get("slot", "").strip()
                if pid and dt and sl:
                    slots.append({"provider_id": pid, "date": dt, "slot": sl})
        return slots

    def _load_policies(self) -> str:
        path = DATA_DIR / "sahulat_policies_faq.md"
        if not path.exists():
            return "Policy file not found."
        return path.read_text(encoding="utf-8")

    def search_providers(
        self,
        category: str | None = None,
        service_query: str | None = None,
        area: str | None = None,
        verified_only: bool = False,
        limit: int = 5,
    ) -> list[dict[str, Any]]:
        """Search matching providers by category, service name, and area."""
        matches = []
        cat_l = category.strip().lower() if category else ""
        svc_l = service_query.strip().lower() if service_query else ""
        area_l = area.strip().lower() if area else ""

        for p in self.providers:
            if cat_l and cat_l not in p["category"].lower():
                continue
            if svc_l and svc_l not in p["service_name"].lower() and svc_l not in p["service_id"].lower():
                continue
            if area_l and not any(area_l in a.lower() for a in p["areas_served"]):
                continue
            if verified_only and not p["verified"]:
                continue
            matches.append(p)

        # Fallback if area filter is too strict, still return best service/category matches
        if not matches and (cat_l or svc_l):
            for p in self.providers:
                if cat_l and cat_l not in p["category"].lower():
                    continue
                if svc_l and svc_l not in p["service_name"].lower():
                    continue
                matches.append(p)

        matches.sort(key=lambda x: (x["verified"], x["rating_avg"], x["years_experience"]), reverse=True)
        return matches[:limit]

    def check_availability(
        self,
        provider_id: str,
        preferred_date: str | None = None,
        preferred_slot: str | None = None,
    ) -> dict[str, Any]:
        """Check open slots for a given provider_id."""
        pid = provider_id.strip().upper()
        slots = [s for s in self.availability if s["provider_id"].upper() == pid]

        if preferred_date:
            exact_date = [s for s in slots if s["date"] == preferred_date.strip()]
            if exact_date:
                slots = exact_date

        if preferred_slot:
            exact_slot = [s for s in slots if preferred_slot.strip() in s["slot"]]
            if exact_slot:
                return {
                    "provider_id": pid,
                    "available": True,
                    "matched_slots": exact_slot[:6],
                    "all_slots": slots[:8],
                }

        return {
            "provider_id": pid,
            "available": len(slots) > 0,
            "matched_slots": slots[:6],
            "all_slots": slots[:8],
        }

    def check_spend_guardrail(self, session_id: str, amount_pkr: int) -> dict[str, Any]:
        """Verify whether adding amount_pkr stays within the per-session spend cap."""
        mem = self.storage.get_or_create_memory(session_id)
        current_spend = int(mem.get("session_spend_pkr", 0))
        projected = current_spend + int(amount_pkr)
        if projected > MAX_SESSION_SPEND_PKR:
            remaining = max(0, MAX_SESSION_SPEND_PKR - current_spend)
            return {
                "allowed": False,
                "current_spend_pkr": current_spend,
                "remaining_cap_pkr": remaining,
                "cap_pkr": MAX_SESSION_SPEND_PKR,
                "reason": (
                    f"Spend limit exceeded: requested PKR {amount_pkr:,} would bring session spend "
                    f"to PKR {projected:,}, above the PKR {MAX_SESSION_SPEND_PKR:,} limit "
                    f"(PKR {remaining:,} remaining)."
                ),
            }
        return {
            "allowed": True,
            "current_spend_pkr": current_spend,
            "projected_spend_pkr": projected,
            "remaining_cap_pkr": MAX_SESSION_SPEND_PKR - projected,
            "cap_pkr": MAX_SESSION_SPEND_PKR,
        }

    def create_booking_tool(
        self,
        session_id: str,
        customer_id: str,
        provider: dict[str, Any],
        area: str,
        scheduled_for: str,
        slot: str,
        quoted_price_pkr: int,
        user_confirmed: bool,
    ) -> dict[str, Any]:
        """Create a booking only after explicit user confirmation and spend guardrail check."""
        if not user_confirmed:
            return {
                "ok": False,
                "blocked_by": "explicit_confirmation_required",
                "error": "Explicit user confirmation is required before creating a booking.",
            }

        guard = self.check_spend_guardrail(session_id, int(quoted_price_pkr))
        if not guard["allowed"]:
            return {
                "ok": False,
                "blocked_by": "spend_limit_guardrail",
                "error": guard["reason"],
            }

        record = self.storage.create_booking(
            customer_id=customer_id,
            provider_id=provider["provider_id"],
            provider_name=provider["provider_name"],
            service_id=provider["service_id"],
            service_name=provider["service_name"],
            area=area,
            scheduled_for=scheduled_for,
            slot=slot,
            quoted_price_pkr=int(quoted_price_pkr),
            channel="AI Concierge",
        )
        self.storage.update_memory(session_id=session_id, area=area, add_spend_pkr=int(quoted_price_pkr))
        return {"ok": True, "booking": record}

    def cancel_booking_tool(self, booking_id: str, user_confirmed: bool) -> dict[str, Any]:
        """Cancel a booking after explicit user confirmation."""
        if not user_confirmed:
            return {
                "ok": False,
                "blocked_by": "explicit_confirmation_required",
                "error": "Explicit user confirmation is required before cancelling a booking.",
            }
        return self.storage.cancel_booking(booking_id)

    def simulated_wallet_charge_tool(
        self,
        session_id: str,
        amount_pkr: int,
        purpose: str,
        method: str = "Sahulat Wallet",
        user_confirmed: bool = False,
    ) -> dict[str, Any]:
        """Simulate a wallet/payment charge under spend cap and confirmation guardrails."""
        if amount_pkr <= 0:
            return {"ok": False, "error": "Charge amount must be greater than PKR 0."}

        if not user_confirmed:
            return {
                "ok": False,
                "blocked_by": "explicit_confirmation_required",
                "error": f"Please confirm simulated charge of PKR {amount_pkr:,} ({method}) for: {purpose}.",
            }

        guard = self.check_spend_guardrail(session_id, int(amount_pkr))
        if not guard["allowed"]:
            return {
                "ok": False,
                "blocked_by": "spend_limit_guardrail",
                "error": guard["reason"],
            }

        updated_mem = self.storage.update_memory(session_id=session_id, add_spend_pkr=int(amount_pkr))
        return {
            "ok": True,
            "charged_pkr": int(amount_pkr),
            "method": method,
            "purpose": purpose,
            "session_spend_pkr": updated_mem["session_spend_pkr"],
            "remaining_cap_pkr": MAX_SESSION_SPEND_PKR - int(updated_mem["session_spend_pkr"]),
        }

    def get_policies_faq(self, topic_query: str = "") -> str:
        """Retrieve relevant policy sections from data/sahulat_policies_faq.md."""
        text = self.policy_text
        if not topic_query.strip():
            return text

        sections = text.split("\n## ")
        q_words = [w.lower() for w in topic_query.split() if len(w) > 2]
        matched = []
        for sec in sections:
            sec_l = sec.lower()
            if any(w in sec_l for w in q_words):
                matched.append(sec if sec.startswith("#") else "## " + sec)

        return "\n\n".join(matched) if matched else text
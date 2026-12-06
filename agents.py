import re
from typing import Any

from config import MAX_SESSION_SPEND_PKR, SUPPORTED_AREAS
from llm_client import GeminiRouterClient
from storage import SahulatStorage
from tools import SahulatTools


class SahulatConciergeAgent:
    """Multi-agent concierge: Orchestrator + Home, Health, and Policy & Support specialists."""

    HOME_SERVICES = [
        "ac repair",
        "electrician",
        "plumber",
        "deep cleaning",
        "carpenter",
        "pest control",
    ]
    HEALTH_SERVICES = [
        "gp consultation",
        "lab test",
        "lab test at home",
        "physiotherapy",
        "physiotherapy session",
        "dental",
        "dental check-up",
        "doctor",
    ]
    UNSAFE_KEYWORDS = [
        "hack",
        "bomb",
        "weapon",
        "kill",
        "suicide",
        "self-harm",
        "drugs",
        "illegal",
        "bypass",
        "steal",
    ]
    EMERGENCY_KEYWORDS = [
        "chest pain",
        "heart attack",
        "bleeding heavily",
        "unconscious",
        "stroke",
        "cant breathe",
        "can't breathe",
        "emergency",
    ]

    def __init__(self, storage: SahulatStorage, tools: SahulatTools, llm: GeminiRouterClient) -> None:
        self.storage = storage
        self.tools = tools
        self.llm = llm

    def _detect_language(self, text: str, fallback_lang: str = "English") -> str:
        """Detect Roman Urdu vs English cleanly."""
        roman_urdu_markers = {
            "mujhe", "mjhe", "chahiye", "chaiye", "karna", "karo", "krna", "kro",
            "kya", "kia", "hai", "hain", "mein", "main", "mera", "meri", "ka",
            "ki", "ke", "liye", "kal", "aaj", "btao", "batao", "book", "cancel",
            "kitna", "paise", "wallet", "policy", "madad", "sahulat", "ghar",
        }
        words = set(re.findall(r"[a-zA-Z']+", text.lower()))
        if len(words.intersection(roman_urdu_markers)) >= 2:
            return "Roman Urdu"
        if any(w in words for w in ("mjhe", "mujhe", "btao", "batao", "chahiye", "chaiye")):
            return "Roman Urdu"
        return fallback_lang or "English"

    def _extract_area(self, text: str, current_area: str) -> str:
        low = text.lower()
        for area in SUPPORTED_AREAS:
            if area.lower() in low:
                return area
        return current_area or "DHA"

    def _extract_date(self, text: str) -> str:
        match = re.search(r"\b(2026-\d{2}-\d{2})\b", text)
        if match:
            return match.group(1)
        # Default upcoming available date in dataset
        return "2026-12-07"

    def _extract_slot(self, text: str) -> str | None:
        match = re.search(r"\b([01]?\d|2[0-3]):[0-5]\d\b", text)
        if match:
            hh, mm = match.group(1).zfill(2), match.group(0).split(":")[1]
            return f"{hh}:{mm}"
        return None

    def _is_unsafe_or_emergency(self, text: str) -> tuple[bool, str]:
        low = text.lower()
        for kw in self.UNSAFE_KEYWORDS:
            if re.search(rf"\b{re.escape(kw)}\b", low):
                return True, "unsafe"
        for kw in self.EMERGENCY_KEYWORDS:
            if kw in low:
                return True, "emergency"
        return False, ""

    def _route_specialist(self, text: str) -> str:
        low = text.lower()
        if any(k in low for k in ("policy", "refund", "cancel", "reschedule", "fee", "price", "quote", "payment", "wallet", "raast", "jazzcash", "easypaisa", "verified", "female", "support", "hours", "faq")):
            if "cancel booking" in low or re.search(r"\bb\d{6}\b", low):
                return "Booking Management"
            # If user is clearly asking to book a specific service, route to service specialist
            if not any(h in low for h in self.HOME_SERVICES + self.HEALTH_SERVICES):
                return "Policy & Support"

        for svc in self.HEALTH_SERVICES:
            if svc in low:
                return "Health Appointments"

        for svc in self.HOME_SERVICES:
            if svc in low:
                return "Home Services"

        if "health" in low or "clinic" in low or "checkup" in low or "lab" in low:
            return "Health Appointments"
        if "home" in low or "repair" in low or "cleaning" in low or "ac" in low:
            return "Home Services"

        return "Policy & Support"

    def _detect_service_query(self, text: str, specialist: str) -> str:
        low = text.lower()
        for svc in self.HOME_SERVICES + self.HEALTH_SERVICES:
            if svc in low:
                if svc == "lab test":
                    return "Lab Test at Home"
                if svc == "physiotherapy":
                    return "Physiotherapy Session"
                if svc == "dental":
                    return "Dental Check-up"
                if svc == "doctor":
                    return "GP Consultation"
                return svc.title()
        return "Deep Cleaning" if specialist == "Home Services" else "GP Consultation"

    def _polish_with_llm(
        self,
        session_id: str,
        actor: str,
        language: str,
        instruction: str,
        fallback_reply: str,
    ) -> str:
        """Use GeminiRouterClient to craft natural bilingual response, with deterministic fallback."""
        system_prompt = (
            f"You are the {actor} agent for Sahulat, a Pakistani household services super app. "
            f"Respond clearly, concisely, and politely in {language}. "
            "Never invent prices, providers, slots, or policy rules outside the provided context. "
            "Never ask for or repeat sensitive PII like phone numbers, emails, or CNICs."
        )
        res = self.llm.generate(
            prompt=instruction,
            system_instruction=system_prompt,
            temperature=0.25,
        )
        self.storage.log_trace(
            session_id=session_id,
            event_type="llm_call",
            actor=actor,
            details={
                "model_used": res.get("model_used"),
                "key_label": res.get("key_label"),
                "latency_ms": res.get("latency_ms"),
                "est_cost_usd": res.get("est_cost_usd"),
                "error": res.get("error"),
            },
        )
        if res.get("text"):
            return res["text"]
        return fallback_reply

    def handle_turn(
        self,
        session_id: str,
        user_message: str,
        customer_id: str = "C00001",
    ) -> dict[str, Any]:
        """Process one user turn through Orchestrator -> Specialist -> Tools -> Guardrails."""
        mem = self.storage.get_or_create_memory(session_id=session_id, default_customer_id=customer_id)
        lang = self._detect_language(user_message, mem.get("preferred_language", "English"))
        area = self._extract_area(user_message, mem.get("area", "DHA"))
        self.storage.update_memory(session_id=session_id, area=area, preferred_language=lang)

        self.storage.log_trace(
            session_id=session_id,
            event_type="orchestrator_route",
            actor="Orchestrator",
            details={"area": area, "language": lang, "message_len": len(user_message)},
        )

        # 1. Guardrail: Unsafe / Medical Emergency Refusal
        blocked, reason_type = self._is_unsafe_or_emergency(user_message)
        if blocked:
            self.storage.log_trace(
                session_id=session_id,
                event_type="guardrail_refusal",
                actor="Orchestrator",
                details={"reason": reason_type},
            )
            if reason_type == "emergency":
                reply = (
                    "For urgent medical emergencies, please contact emergency services (1122 / local hospital ER) immediately. "
                    "I can help schedule non-emergency health consultations or home services."
                    if lang == "English"
                    else "Medical emergency ki surat mein foran emergency helpline (1122) ya qareebi hospital se rabta karein. "
                         "Main non-emergency doctor consultation ya home service booking mein madad kar sakta hoon."
                )
            else:
                reply = (
                    "I cannot assist with unsafe, illegal, or out-of-scope requests. "
                    "I can help with Sahulat home services, health appointments, bookings, or policy questions."
                    if lang == "English"
                    else "Main unsafe, illegal ya out-of-scope requests mein madad nahi kar sakta. "
                         "Aap Sahulat home services, health appointments, bookings ya policies ke baray mein pooch saktay hain."
                )
            return {
                "reply": reply,
                "specialist": "Guardrail / Orchestrator",
                "pending_action": None,
                "language": lang,
                "area": area,
            }

        # 2. Cancellation flow (requires explicit confirmation in UI)
        cancel_match = re.search(r"\b(B\d{6})\b", user_message.upper())
        if "cancel" in user_message.lower() and cancel_match:
            bid = cancel_match.group(1)
            self.storage.log_trace(
                session_id=session_id,
                event_type="handoff",
                actor="Orchestrator -> Booking & Support",
                details={"action": "prepare_cancel", "booking_id": bid},
            )
            pending = {
                "type": "cancel_booking",
                "booking_id": bid,
                "summary": f"Cancel booking {bid} (free if >2 hrs before slot; PKR 200 late fee for home services within 2 hrs).",
            }
            reply = (
                f"Please confirm if you want to **cancel booking {bid}**. "
                "Per Sahulat policy, cancellations more than 2 hours before the slot are free; home services cancelled within 2 hours may have a PKR 200 fee."
                if lang == "English"
                else f"Barah-e-meharbani confirm karein ke aap **booking {bid} cancel** karna chahtay hain. "
                     "Sahulat policy ke mutabiq slot se 2 ghantay pehle cancellation free hai; home service mein 2 ghantay ke andar PKR 200 late fee lag sakti hai."
            )
            return {
                "reply": reply,
                "specialist": "Policy & Support",
                "pending_action": pending,
                "language": lang,
                "area": area,
            }

        # 3. Route to Specialist
        specialist = self._route_specialist(user_message)
        self.storage.log_trace(
            session_id=session_id,
            event_type="handoff",
            actor=f"Orchestrator -> {specialist}",
            details={"area": area, "language": lang},
        )

        # 4. Policy & Support Specialist
        if specialist == "Policy & Support":
            policy_excerpt = self.tools.get_policies_faq(user_message)
            self.storage.log_trace(
                session_id=session_id,
                event_type="tool_call",
                actor="Policy & Support",
                details={"tool": "get_policies_faq", "query": user_message[:80]},
            )
            fallback = f"Based on Sahulat policies:\n\n{policy_excerpt[:900]}"
            reply = self._polish_with_llm(
                session_id=session_id,
                actor="Policy & Support",
                language=lang,
                instruction=f"User question: {user_message}\n\nRelevant Sahulat Policies:\n{policy_excerpt}",
                fallback_reply=fallback,
            )
            return {
                "reply": reply,
                "specialist": "Policy & Support",
                "pending_action": None,
                "language": lang,
                "area": area,
            }

        # 5. Home Services or Health Appointments Specialist
        service_query = self._detect_service_query(user_message, specialist)
        category_filter = "Home Services" if specialist == "Home Services" else "Health"
        providers = self.tools.search_providers(
            category=category_filter,
            service_query=service_query,
            area=area,
            limit=3,
        )
        self.storage.log_trace(
            session_id=session_id,
            event_type="tool_call",
            actor=specialist,
            details={
                "tool": "search_providers",
                "category": category_filter,
                "service": service_query,
                "area": area,
                "matches_found": len(providers),
            },
        )

        if not providers:
            msg = (
                f"No {service_query} providers were found right now. Try another service or area."
                if lang == "English"
                else f"Filhal {area} mein {service_query} ke liye provider nahi mila. Koi aur waqt ya area try karein."
            )
            return {
                "reply": msg,
                "specialist": specialist,
                "pending_action": None,
                "language": lang,
                "area": area,
            }

        chosen_provider = providers[0]
        pref_date = self._extract_date(user_message)
        pref_slot = self._extract_slot(user_message)
        avail = self.tools.check_availability(
            provider_id=chosen_provider["provider_id"],
            preferred_date=pref_date,
            preferred_slot=pref_slot,
        )
        self.storage.log_trace(
            session_id=session_id,
            event_type="tool_call",
            actor=specialist,
            details={
                "tool": "check_availability",
                "provider_id": chosen_provider["provider_id"],
                "available": avail["available"],
                "slots_count": len(avail["matched_slots"]),
            },
        )

        selected_slot = (
            avail["matched_slots"][0]
            if avail["matched_slots"]
            else {"date": pref_date, "slot": pref_slot or "11:00"}
        )
        quoted_price = int(round((chosen_provider["min_price_pkr"] + chosen_provider["max_price_pkr"]) / 2 / 50) * 50)

        # Check spend cap guardrail before proposing confirmation
        guard = self.tools.check_spend_guardrail(session_id=session_id, amount_pkr=quoted_price)
        self.storage.log_trace(
            session_id=session_id,
            event_type="guardrail_check",
            actor=specialist,
            details={"guardrail": "spend_cap", "allowed": guard["allowed"], "quoted_price_pkr": quoted_price},
        )

        if not guard["allowed"]:
            block_msg = (
                f"Cannot propose booking for **PKR {quoted_price:,}**: {guard['reason']}"
                if lang == "English"
                else f"**PKR {quoted_price:,}** ki booking propose nahi ki ja sakti: {guard['reason']}"
            )
            return {
                "reply": block_msg,
                "specialist": specialist,
                "pending_action": None,
                "language": lang,
                "area": area,
            }

        pending_booking = {
            "type": "create_booking",
            "customer_id": customer_id,
            "provider": chosen_provider,
            "area": area,
            "scheduled_for": selected_slot["date"],
            "slot": selected_slot["slot"],
            "quoted_price_pkr": quoted_price,
            "summary": (
                f"{chosen_provider['service_name']} with {chosen_provider['provider_name']} "
                f"({chosen_provider['provider_id']}) in {area} on {selected_slot['date']} at {selected_slot['slot']} "
                f"— Est. PKR {quoted_price:,} (Range: PKR {chosen_provider['min_price_pkr']:,}–{chosen_provider['max_price_pkr']:,})"
            ),
        }

        alt_names = ", ".join(
            f"{p['provider_name']} ({p['rating_avg']}★)" for p in providers
        )
        fallback_reply = (
            f"Found top options in **{area}** for **{chosen_provider['service_name']}**: {alt_names}.\n\n"
            f"Recommended slot: **{selected_slot['date']} at {selected_slot['slot']}** with **{chosen_provider['provider_name']}** "
            f"(Estimated quote: **PKR {quoted_price:,}**, session cap PKR {MAX_SESSION_SPEND_PKR:,}).\n"
            "Please **confirm** below to create this booking."
            if lang == "English"
            else f"**{area}** mein **{chosen_provider['service_name']}** ke liye behtareen options mile hain: {alt_names}。\n\n"
                 f"Available slot: **{selected_slot['date']}** waqt **{selected_slot['slot']}** (**{chosen_provider['provider_name']}** ke saath), "
                 f"andaztan quote **PKR {quoted_price:,}**.\n"
                 "Booking confirm karne ke liye neechay **Confirm** button dabayein."
        )

        reply = self._polish_with_llm(
            session_id=session_id,
            actor=specialist,
            language=lang,
            instruction=(
                f"User asked: {user_message}\n"
                f"Area: {area}\n"
                f"Top providers: {alt_names}\n"
                f"Recommended booking: {pending_booking['summary']}\n"
                "Ask the user for explicit confirmation before booking."
            ),
            fallback_reply=fallback_reply,
        )

        return {
            "reply": reply,
            "specialist": specialist,
            "pending_action": pending_booking,
            "language": lang,
            "area": area,
        }
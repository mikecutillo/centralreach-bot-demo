"""
Hand-crafted AccountGraph fixtures for the eval harness.

Each fixture is a Python function returning an AccountGraph. We use Python
factories (not JSON files) because the dates are relative-to-today, so they
need to be computed at runtime — otherwise the fixtures would age and become
misleading.

Each fixture exercises a different pattern the bot should reason about:
  - acme_at_risk: showcase target. Sparse activity, stuck in Negotiation,
    budget freeze in last activity. Bot should flag at_risk=true with high confidence.
  - beacon_healthy: recent positive activity, normal stage velocity.
    Bot should flag at_risk=false.
  - cedar_active: active negotiation with contract redline this week.
    Bot should flag at_risk=false despite Negotiation stage.
  - foothills_stale: old discovery Opp with zero activity in 60+ days.
    Bot should flag at_risk=true (different signal than Acme — staleness).
  - daybreak_mixed: Closed Won (should be ignored by bot) + active needs-analysis
    that's healthy. Bot should NOT flag the Closed Won.
"""

from __future__ import annotations

from datetime import date, timedelta

from src.ontology import Account, AccountGraph, Activity, Contact, Opportunity


def acme_at_risk() -> AccountGraph:
    """Showcase pattern: sparse activity + budget freeze + stalled Negotiation."""
    today = date.today()
    return AccountGraph(
        account=Account(id="001ACME", name="Acme ABA Clinic", industry="Healthcare", arr=4_500_000, health_score=62),
        contacts=[
            Contact(id="003ACME-1", name="Sarah Chen", title="Director of Operations", last_touched=today - timedelta(days=23)),
            Contact(id="003ACME-2", name="Marcus Davis", title="Clinical Director", last_touched=today - timedelta(days=45)),
            Contact(id="003ACME-3", name="Priya Patel", title="CFO", last_touched=today - timedelta(days=60)),
        ],
        opportunities=[
            Opportunity(
                id="006ACME-Renewal",
                name="Acme Q3 Renewal Expansion",
                account_id="001ACME",
                stage="Negotiation",
                amount=185_000,
                close_date=today + timedelta(days=21),
                days_in_stage=47,
                probability=60,
            ),
        ],
        activities=[
            Activity(id="00TACME-1", type="Call", subject="Initial discovery", activity_date=today - timedelta(days=67),
                     description="Mapped current process.", related_to_opp_id="006ACME-Renewal"),
            Activity(id="00TACME-2", type="Email", subject="Sent commercial proposal", activity_date=today - timedelta(days=45),
                     description="Pricing options A/B/C delivered to Sarah.", related_to_opp_id="006ACME-Renewal"),
            Activity(id="00TACME-3", type="Email", subject="Follow-up email — pricing questions", activity_date=today - timedelta(days=23),
                     description="Sarah raised budget freeze concern. No response since.", related_to_opp_id="006ACME-Renewal"),
        ],
    )


def beacon_healthy() -> AccountGraph:
    """Healthy pattern: recent positive activity, normal pace."""
    today = date.today()
    return AccountGraph(
        account=Account(id="001BEACON", name="Beacon Behavioral Health", industry="Healthcare", arr=12_000_000, health_score=85),
        contacts=[
            Contact(id="003BEACON-1", name="Jenna Liu", title="VP of Operations", last_touched=today - timedelta(days=3)),
            Contact(id="003BEACON-2", name="Tom Wright", title="Director of IT", last_touched=today - timedelta(days=5)),
        ],
        opportunities=[
            Opportunity(
                id="006BEACON-Upgrade",
                name="Beacon Platform Upgrade",
                account_id="001BEACON",
                stage="Qualification",
                amount=240_000,
                close_date=today + timedelta(days=60),
                days_in_stage=12,
                probability=25,
            ),
        ],
        activities=[
            Activity(id="00TBEACON-1", type="Meeting", subject="Demo with clinical team", activity_date=today - timedelta(days=12),
                     description="Positive reception. Asked about FHIR export.", related_to_opp_id="006BEACON-Upgrade"),
            Activity(id="00TBEACON-2", type="Email", subject="Sent FHIR spec doc", activity_date=today - timedelta(days=5),
                     description="Awaiting feedback from IT.", related_to_opp_id="006BEACON-Upgrade"),
            Activity(id="00TBEACON-3", type="Call", subject="IT team Q&A", activity_date=today - timedelta(days=3),
                     description="Strong technical alignment. Champion identified.", related_to_opp_id="006BEACON-Upgrade"),
        ],
    )


def cedar_active() -> AccountGraph:
    """Active negotiation but with strong recent activity — should NOT flag at risk."""
    today = date.today()
    return AccountGraph(
        account=Account(id="001CEDAR", name="Cedar Hill Therapy Group", industry="Healthcare", arr=2_800_000, health_score=78),
        contacts=[
            Contact(id="003CEDAR-1", name="David Park", title="Founder/CEO", last_touched=today - timedelta(days=2)),
        ],
        opportunities=[
            Opportunity(
                id="006CEDAR-Rollout",
                name="Cedar Hill Multi-site Rollout",
                account_id="001CEDAR",
                stage="Negotiation",
                amount=120_000,
                close_date=today + timedelta(days=14),
                days_in_stage=10,
                probability=70,
            ),
        ],
        activities=[
            Activity(id="00TCEDAR-1", type="Meeting", subject="Multi-site walkthrough", activity_date=today - timedelta(days=8),
                     description="Final negotiations on volume pricing.", related_to_opp_id="006CEDAR-Rollout"),
            Activity(id="00TCEDAR-2", type="Email", subject="Contract redline review", activity_date=today - timedelta(days=2),
                     description="Legal sign-off expected Friday.", related_to_opp_id="006CEDAR-Rollout"),
        ],
    )


def foothills_stale() -> AccountGraph:
    """Stale pattern: old discovery, zero activity in 60+ days. Bot should flag."""
    today = date.today()
    return AccountGraph(
        account=Account(id="001FOOT", name="Foothills Pediatric Therapy", industry="Education", arr=3_100_000, health_score=45),
        contacts=[
            Contact(id="003FOOT-1", name="Maria Sanchez", title="Owner", last_touched=today - timedelta(days=75)),
        ],
        opportunities=[
            Opportunity(
                id="006FOOT-Pilot",
                name="Foothills Pilot",
                account_id="001FOOT",
                stage="Prospecting",
                amount=24_000,
                close_date=today + timedelta(days=90),
                days_in_stage=82,
                probability=15,
            ),
        ],
        activities=[
            Activity(id="00TFOOT-1", type="Call", subject="Initial intro call", activity_date=today - timedelta(days=82),
                     description="Maria expressed interest, asked for follow-up materials.", related_to_opp_id="006FOOT-Pilot"),
            Activity(id="00TFOOT-2", type="Email", subject="Sent intro pack", activity_date=today - timedelta(days=75),
                     description="Sent overview deck and case studies.", related_to_opp_id="006FOOT-Pilot"),
        ],
    )


def daybreak_mixed() -> AccountGraph:
    """Closed Won + active healthy. Bot should NOT flag Closed Won as at-risk."""
    today = date.today()
    return AccountGraph(
        account=Account(id="001DAY", name="Daybreak Autism Center", industry="Healthcare", arr=8_400_000, health_score=88),
        contacts=[
            Contact(id="003DAY-1", name="Alex Rivera", title="COO", last_touched=today - timedelta(days=4)),
        ],
        opportunities=[
            Opportunity(
                id="006DAY-Renewal",
                name="Daybreak Annual Renewal",
                account_id="001DAY",
                stage="Closed Won",
                amount=175_000,
                close_date=today - timedelta(days=15),
                days_in_stage=0,
                probability=100,
            ),
            Opportunity(
                id="006DAY-Addon",
                name="Daybreak Add-on: Reporting Module",
                account_id="001DAY",
                stage="Needs Analysis",
                amount=35_000,
                close_date=today + timedelta(days=75),
                days_in_stage=8,
                probability=20,
            ),
        ],
        activities=[
            Activity(id="00TDAY-1", type="Meeting", subject="Reporting requirements workshop", activity_date=today - timedelta(days=8),
                     description="Walked through reporting needs with Alex.", related_to_opp_id="006DAY-Addon"),
            Activity(id="00TDAY-2", type="Email", subject="Requirements summary", activity_date=today - timedelta(days=4),
                     description="Sent draft requirements doc for review.", related_to_opp_id="006DAY-Addon"),
        ],
    )


ALL_FIXTURES = {
    "acme_at_risk": acme_at_risk,
    "beacon_healthy": beacon_healthy,
    "cedar_active": cedar_active,
    "foothills_stale": foothills_stale,
    "daybreak_mixed": daybreak_mixed,
}

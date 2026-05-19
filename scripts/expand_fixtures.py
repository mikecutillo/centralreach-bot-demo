"""
Expand the 5 hand-crafted fixtures (tests/fixtures.py) into 30 AccountGraphs
spanning a wider set of industries, stages, and risk patterns — enough rows
for a Tableau dashboard to feel populated.

Usage:
    python scripts/expand_fixtures.py             # prints summary, returns nothing
    python scripts/expand_fixtures.py --dump      # writes data/expanded-fixtures.json

The generator is deterministic (seeded). Same input → same 30 graphs every time.
Patterns are blended from the 5 originals so the bot's reasoning behavior on
the new graphs is similar to its behavior on the originals.
"""

from __future__ import annotations

import json
import random
import sys
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.ontology import Account, AccountGraph, Activity, Contact, Opportunity
from tests.fixtures import ALL_FIXTURES

RANDOM_SEED = 42

INDUSTRIES = [
    "Healthcare",
    "Education",
    "Behavioral Health",
    "Multi-disciplinary Therapy",
    "Special Education",
]

# Realistic-sounding ABA / behavioral-health clinic names (>=90 for ~85 synthetic).
SYNTHETIC_NAMES = [
    "Northshore ABA Services", "Pacific Behavioral Care", "Rocky Mountain Pediatric Therapy",
    "Meridian Autism Center", "Sunrise Spectrum Services", "Lakeside Developmental Clinic",
    "Evergreen Behavioral Group", "Harbor Hill Therapy", "Crestline Autism Network",
    "Riverbend Pediatric Services", "Summit ABA Collaborative", "Brightpath Behavioral Health",
    "Mosaic Care Partners", "Stillwater Therapy Group", "Highland Pediatric ABA",
    "Maple Grove Behavioral", "Coastal Cognitive Care", "Trailhead Therapy Services",
    "Pinecrest Autism Services", "Westfield Behavioral Health", "Cascade Pediatric Therapy",
    "Beacon Bay ABA", "Cardinal Care Therapy", "Granite State Behavioral",
    "Heartland Autism Center", "Willow Creek Pediatric", "Iron Mountain ABA",
    "Sagebrush Behavioral", "Oakridge Therapy Partners", "Bluebird Special Services",
    "Silverpine ABA Group", "Clearwater Spectrum Center", "Birchwood Behavioral Partners",
    "Red Cedar Pediatric Therapy", "Northgate Autism Services", "Fairhaven Developmental",
    "Sandhill Behavioral Health", "Tidewater ABA Collaborative", "Greenfield Therapy Network",
    "Aspen Ridge Autism Center", "Brookline Pediatric Behavioral", "Copperleaf Care Group",
    "Driftwood Therapy Services", "Echo Valley Behavioral", "Foxglove Autism Partners",
    "Glacier Peak Pediatric", "Hollybrook ABA Services", "Ironwood Spectrum Center",
    "Junction City Behavioral", "Kestrel Developmental Clinic", "Larkspur Autism Network",
    "Marigold Pediatric Therapy", "Nightingale Behavioral Care", "Onyx Coast ABA",
    "Pebble Creek Therapy Group", "Quail Run Autism Center", "Rosewood Behavioral Partners",
    "Saddleback Pediatric ABA", "Timberline Spectrum Services", "Umbra Behavioral Health",
    "Vista Verde Autism Center", "Wildflower Therapy Network", "Yellowstone Pediatric Behavioral",
    "Zephyr ABA Collaborative", "Alderwood Developmental", "Blue Heron Behavioral",
    "Canyon Creek Autism Services", "Dogwood Pediatric Therapy", "Elmhurst Spectrum Center",
    "Fernbank Behavioral Group", "Goldenrod ABA Partners", "Hawthorne Therapy Services",
    "Indigo Bay Autism Center", "Juniper Hill Behavioral", "Kingfisher Pediatric ABA",
    "Lighthouse Spectrum Care", "Meadowbrook Behavioral", "North Star Autism Network",
    "Orchard Lane Therapy", "Prairie Sky Pediatric", "Quartz Mountain Behavioral",
    "Riverstone Autism Services", "Sequoia Developmental Clinic", "Tradewinds Behavioral Care",
    "Union Park Pediatric ABA", "Verdant Spectrum Center", "Whispering Pines Therapy",
    "Crossroads Autism Partners", "Sunhaven Behavioral Group", "Three Rivers Pediatric Therapy",
    "Lantern Bay ABA Services", "Mapleton Spectrum Center", "Cobalt Care Behavioral",
]

# Realistic contact first/last name pools
FIRST_NAMES = ["Sarah", "Marcus", "Priya", "David", "Maria", "Alex", "Jenna", "Tom",
               "Aisha", "Liam", "Sofia", "Daniel", "Rachel", "Marcus", "Yuki", "Andre",
               "Beth", "Carlos", "Diane", "Ethan", "Fatima", "Grace", "Hassan", "Isla",
               "James", "Kavya", "Lucia", "Miguel", "Nadia", "Omar"]
LAST_NAMES = ["Chen", "Davis", "Patel", "Park", "Sanchez", "Rivera", "Liu", "Wright",
              "Khan", "Murphy", "Nguyen", "Cohen", "Adler", "Reyes", "Tanaka", "Okafor",
              "Brooks", "Romero", "Wallace", "Singh", "Mahmoud", "Hall", "Yamamoto",
              "MacKenzie", "Vega", "Patil", "Cabrera", "Lopez", "Iyer", "Hassan"]

TITLES_DECISION_MAKER = ["Director of Operations", "VP of Clinical Services", "Founder/CEO",
                         "COO", "Director of Programs", "Practice Manager"]
TITLES_INFLUENCER = ["Clinical Director", "BCBA Lead", "Director of IT", "Operations Manager"]
TITLES_FINANCE = ["CFO", "Director of Finance", "Controller"]

STAGES = ["Prospecting", "Qualification", "Needs Analysis", "Proposal", "Negotiation"]


# Patterns: (label, generator). Mixing the 5 originals' shapes.
def _make_contacts(rng, n: int, today: date, fresh: bool, account_idx: int) -> list[Contact]:
    contacts = []
    titles = [
        rng.choice(TITLES_DECISION_MAKER),
        rng.choice(TITLES_INFLUENCER),
        rng.choice(TITLES_FINANCE),
    ][:n]
    for i, title in enumerate(titles):
        first = rng.choice(FIRST_NAMES)
        last = rng.choice(LAST_NAMES)
        if fresh:
            last_touched = today - timedelta(days=rng.randint(1, 14))
        else:
            last_touched = today - timedelta(days=rng.randint(40, 90))
        contacts.append(Contact(
            id=f"003SYN-{account_idx}-{i}",
            name=f"{first} {last}",
            title=title,
            last_touched=last_touched,
            email=f"{first.lower()}.{last.lower()}@example.com",
        ))
    return contacts


def _pattern_at_risk_budget(rng: random.Random, name: str, industry: str, idx: int) -> AccountGraph:
    """Acme-shaped: budget freeze + stalled Negotiation/Proposal."""
    today = date.today()
    amount = rng.choice([85_000, 95_000, 120_000, 150_000, 185_000, 220_000])
    days_in_stage = rng.randint(35, 65)
    contacts = _make_contacts(rng, 3, today, fresh=False, account_idx=idx)
    return AccountGraph(
        account=Account(
            id=f"001SYN-{idx}", name=name, industry=industry,
            arr=float(rng.choice([1_800_000, 3_200_000, 4_500_000, 6_700_000, 9_100_000])),
            health_score=rng.randint(48, 68),
            owner_id=f"005OWN-{rng.randint(1, 4)}",
        ),
        contacts=contacts,
        opportunities=[Opportunity(
            id=f"006SYN-{idx}-Renewal",
            name=f"{name.split()[0]} Annual Renewal",
            account_id=f"001SYN-{idx}",
            stage=rng.choice(["Negotiation", "Proposal"]),
            amount=float(amount),
            close_date=today + timedelta(days=rng.randint(14, 45)),
            days_in_stage=days_in_stage,
            probability=rng.choice([40, 50, 60]),
        )],
        activities=[
            Activity(id=f"00TSYN-{idx}-1", type="Call", subject="Discovery",
                     activity_date=today - timedelta(days=days_in_stage + 20),
                     description="Initial requirements conversation.",
                     related_to_opp_id=f"006SYN-{idx}-Renewal"),
            Activity(id=f"00TSYN-{idx}-2", type="Email", subject="Proposal sent",
                     activity_date=today - timedelta(days=days_in_stage),
                     description="Pricing options A/B/C delivered.",
                     related_to_opp_id=f"006SYN-{idx}-Renewal"),
            Activity(id=f"00TSYN-{idx}-3", type="Email", subject="Budget freeze raised",
                     activity_date=today - timedelta(days=rng.randint(18, 30)),
                     description="Contact flagged Q3 budget freeze. No response since.",
                     related_to_opp_id=f"006SYN-{idx}-Renewal"),
        ],
    )


def _pattern_at_risk_stale(rng: random.Random, name: str, industry: str, idx: int) -> AccountGraph:
    """Foothills-shaped: old Prospecting Opp with no recent touch."""
    today = date.today()
    amount = rng.choice([18_000, 24_000, 32_000, 45_000])
    days_in_stage = rng.randint(70, 110)
    contacts = _make_contacts(rng, 1, today, fresh=False, account_idx=idx)
    return AccountGraph(
        account=Account(
            id=f"001SYN-{idx}", name=name, industry=industry,
            arr=float(rng.choice([900_000, 2_400_000, 3_100_000])),
            health_score=rng.randint(38, 55),
            owner_id=f"005OWN-{rng.randint(1, 4)}",
        ),
        contacts=contacts,
        opportunities=[Opportunity(
            id=f"006SYN-{idx}-Pilot",
            name=f"{name.split()[0]} Pilot",
            account_id=f"001SYN-{idx}",
            stage="Prospecting",
            amount=float(amount),
            close_date=today + timedelta(days=rng.randint(60, 120)),
            days_in_stage=days_in_stage,
            probability=15,
        )],
        activities=[
            Activity(id=f"00TSYN-{idx}-1", type="Call", subject="Initial intro",
                     activity_date=today - timedelta(days=days_in_stage),
                     description="Expressed interest, asked for materials.",
                     related_to_opp_id=f"006SYN-{idx}-Pilot"),
            Activity(id=f"00TSYN-{idx}-2", type="Email", subject="Sent intro pack",
                     activity_date=today - timedelta(days=days_in_stage - 5),
                     description="Overview deck and case studies delivered. No reply.",
                     related_to_opp_id=f"006SYN-{idx}-Pilot"),
        ],
    )


def _pattern_healthy_active(rng: random.Random, name: str, industry: str, idx: int) -> AccountGraph:
    """Beacon-shaped: recent positive activity, normal stage velocity."""
    today = date.today()
    amount = rng.choice([95_000, 140_000, 175_000, 240_000, 310_000])
    days_in_stage = rng.randint(8, 20)
    contacts = _make_contacts(rng, 2, today, fresh=True, account_idx=idx)
    return AccountGraph(
        account=Account(
            id=f"001SYN-{idx}", name=name, industry=industry,
            arr=float(rng.choice([4_200_000, 7_800_000, 12_000_000, 16_500_000])),
            health_score=rng.randint(78, 92),
            owner_id=f"005OWN-{rng.randint(1, 4)}",
        ),
        contacts=contacts,
        opportunities=[Opportunity(
            id=f"006SYN-{idx}-Upgrade",
            name=f"{name.split()[0]} Platform Upgrade",
            account_id=f"001SYN-{idx}",
            stage=rng.choice(["Qualification", "Needs Analysis"]),
            amount=float(amount),
            close_date=today + timedelta(days=rng.randint(40, 80)),
            days_in_stage=days_in_stage,
            probability=rng.choice([25, 30, 35]),
        )],
        activities=[
            Activity(id=f"00TSYN-{idx}-1", type="Meeting", subject="Demo with clinical team",
                     activity_date=today - timedelta(days=days_in_stage),
                     description="Positive reception.",
                     related_to_opp_id=f"006SYN-{idx}-Upgrade"),
            Activity(id=f"00TSYN-{idx}-2", type="Email", subject="Spec doc sent",
                     activity_date=today - timedelta(days=rng.randint(3, 8)),
                     description="Awaiting feedback from IT.",
                     related_to_opp_id=f"006SYN-{idx}-Upgrade"),
            Activity(id=f"00TSYN-{idx}-3", type="Call", subject="Champion check-in",
                     activity_date=today - timedelta(days=rng.randint(1, 4)),
                     description="Strong alignment. Champion identified.",
                     related_to_opp_id=f"006SYN-{idx}-Upgrade"),
        ],
    )


def _pattern_healthy_negotiation(rng: random.Random, name: str, industry: str, idx: int) -> AccountGraph:
    """Cedar-shaped: active negotiation but strong recent activity (NOT at risk)."""
    today = date.today()
    amount = rng.choice([78_000, 110_000, 120_000, 165_000])
    days_in_stage = rng.randint(6, 14)
    contacts = _make_contacts(rng, 2, today, fresh=True, account_idx=idx)
    return AccountGraph(
        account=Account(
            id=f"001SYN-{idx}", name=name, industry=industry,
            arr=float(rng.choice([2_100_000, 2_800_000, 5_400_000])),
            health_score=rng.randint(74, 86),
            owner_id=f"005OWN-{rng.randint(1, 4)}",
        ),
        contacts=contacts,
        opportunities=[Opportunity(
            id=f"006SYN-{idx}-Rollout",
            name=f"{name.split()[0]} Multi-site Rollout",
            account_id=f"001SYN-{idx}",
            stage="Negotiation",
            amount=float(amount),
            close_date=today + timedelta(days=rng.randint(10, 30)),
            days_in_stage=days_in_stage,
            probability=rng.choice([65, 70, 75]),
        )],
        activities=[
            Activity(id=f"00TSYN-{idx}-1", type="Meeting", subject="Multi-site walkthrough",
                     activity_date=today - timedelta(days=rng.randint(6, 12)),
                     description="Final negotiations on volume pricing.",
                     related_to_opp_id=f"006SYN-{idx}-Rollout"),
            Activity(id=f"00TSYN-{idx}-2", type="Email", subject="Contract redline",
                     activity_date=today - timedelta(days=rng.randint(1, 4)),
                     description="Legal sign-off expected this week.",
                     related_to_opp_id=f"006SYN-{idx}-Rollout"),
        ],
    )


def _pattern_mixed_addon(rng: random.Random, name: str, industry: str, idx: int) -> AccountGraph:
    """Daybreak-shaped: a Closed Won + a healthy Needs-Analysis add-on."""
    today = date.today()
    renewal_amount = rng.choice([110_000, 175_000, 240_000, 320_000])
    addon_amount = rng.choice([28_000, 35_000, 52_000, 78_000])
    contacts = _make_contacts(rng, 1, today, fresh=True, account_idx=idx)
    return AccountGraph(
        account=Account(
            id=f"001SYN-{idx}", name=name, industry=industry,
            arr=float(rng.choice([5_200_000, 8_400_000, 11_900_000])),
            health_score=rng.randint(82, 94),
            owner_id=f"005OWN-{rng.randint(1, 4)}",
        ),
        contacts=contacts,
        opportunities=[
            Opportunity(
                id=f"006SYN-{idx}-Renewal", name=f"{name.split()[0]} Annual Renewal",
                account_id=f"001SYN-{idx}", stage="Closed Won",
                amount=float(renewal_amount),
                close_date=today - timedelta(days=rng.randint(8, 30)),
                days_in_stage=0, probability=100,
            ),
            Opportunity(
                id=f"006SYN-{idx}-Addon", name=f"{name.split()[0]} Reporting Add-on",
                account_id=f"001SYN-{idx}", stage="Needs Analysis",
                amount=float(addon_amount),
                close_date=today + timedelta(days=rng.randint(60, 100)),
                days_in_stage=rng.randint(5, 14),
                probability=rng.choice([20, 25, 30]),
            ),
        ],
        activities=[
            Activity(id=f"00TSYN-{idx}-1", type="Meeting", subject="Requirements workshop",
                     activity_date=today - timedelta(days=rng.randint(6, 12)),
                     description="Walked through reporting needs.",
                     related_to_opp_id=f"006SYN-{idx}-Addon"),
            Activity(id=f"00TSYN-{idx}-2", type="Email", subject="Requirements summary sent",
                     activity_date=today - timedelta(days=rng.randint(1, 5)),
                     description="Draft requirements doc for review.",
                     related_to_opp_id=f"006SYN-{idx}-Addon"),
        ],
    )


# ── Cross-silo signal fusion (the opportunity-discovery dataset) ───────────
#
# Each "hidden_expansion" account carries 3 signals from DIFFERENT source
# silos (Gong / Email / Product / Support) that are individually weak and
# owned by different teams — so nobody connected them. The OpportunityAgent
# fuses them into a concrete expansion. No open expansion Opp exists on these
# accounts on purpose: the point is the opportunity was invisible.

SIGNAL_KINDS = ["multi_site", "module_expansion", "seat_expansion",
                "tier_upgrade", "services_attach"]


def _signal_activities(rng: random.Random, idx: int, today: date):
    """Return (kind, [Activity]) — 3 cross-silo signals for a latent expansion."""
    kind = rng.choice(SIGNAL_KINDS)

    def A(n, sf_type, source, subject, desc, day):
        return Activity(
            id=f"00TSYN-{idx}-sig{n}", type=sf_type, subject=subject,
            activity_date=today - timedelta(days=day),
            description=desc, source=source,
        )

    # Real CentralReach products/modules referenced for credibility:
    # ScheduleAI(R), NoteDraftAI(TM), NoteGuardAI(TM), ClaimCheckAI(R),
    # CR Essentials (small-practice tier), CR Institute (training), plus core
    # clinical data collection / billing / RCM / claims / analytics modules.
    # Real SaaS source silos: Gong, Zendesk, Email; CentralReach product
    # telemetry via "CentralReach Usage" API. Salesforce is the #1 source
    # (added by the pattern's benign Salesforce activity).
    if kind == "multi_site":
        sites = rng.choice([2, 3, 4])
        acts = [
            A(1, "Call", "Gong", "[Gong] QBR call",
              f"Clinical Director said they're opening {sites} new clinic locations in Q4 and 'need CentralReach to work across every site with one rollup'.", rng.randint(40, 55)),
            A(2, "Note", "CentralReach Usage", "[CentralReach Usage] Module telemetry",
              f"Scheduling + clinical data collection volume up {rng.choice([180,220,260,310])}% over 60 days; single-org Analyze reporting cap hit {rng.randint(3,7)}x this month.", rng.randint(18, 30)),
            A(3, "Email", "Email", "[Email] Ops thread",
              "Ops lead asked about per-location user provisioning and one consolidated CentralReach invoice across sites.", rng.randint(8, 16)),
        ]
    elif kind == "module_expansion":
        acts = [
            A(1, "Call", "Gong", "[Gong] Billing review call",
              "Billing lead vented on the call about payer denials and the hours spent scrubbing claims by hand before submission.", rng.randint(38, 52)),
            A(2, "Note", "Zendesk", "[Zendesk] Ticket cluster",
              f"{rng.choice([4,5,6,8])} tickets in 30 days about rejected/resubmitted claims; CSM gave a manual workaround each time.", rng.randint(15, 28)),
            A(3, "Note", "CentralReach Usage", "[CentralReach Usage] Claims telemetry",
              f"Claims module denial rate {rng.choice([12,15,18,22])}%; account is NOT entitled to ClaimCheckAI(R) (pre-submission claim audit).", rng.randint(6, 14)),
        ]
    elif kind == "seat_expansion":
        acts = [
            A(1, "Email", "Email", "[Email] HR planning thread",
              f"HR mentioned hiring {rng.choice([8,12,15,20])} new BCBAs and RBTs next quarter across two programs.", rng.randint(35, 50)),
            A(2, "Note", "CentralReach Usage", "[CentralReach Usage] License telemetry",
              f"Active CentralReach seats at {rng.choice([94,96,98])}% of licensed; {rng.randint(3,7)} shared logins detected (same creds, multiple IPs).", rng.randint(12, 24)),
            A(3, "Call", "Gong", "[Gong] Practice manager call",
              "Practice manager asked about volume/seat pricing 'once we add a bunch more clinicians this year'.", rng.randint(5, 12)),
        ]
    elif kind == "tier_upgrade":
        acts = [
            A(1, "Note", "CentralReach Usage", "[CentralReach Usage] Tier-limit telemetry",
              f"On CR Essentials; hit Essentials limits {rng.randint(6,14)}x/month — full RCM, custom Analyze reporting, and API access locked. Upgrade prompt clicked {rng.randint(18,40)}x.", rng.randint(30, 48)),
            A(2, "Call", "Gong", "[Gong] Payer-audit prep call",
              "Director asked about advanced RCM, NoteGuardAI(TM) documentation review, and API access — full-platform features — ahead of a payer audit.", rng.randint(16, 26)),
            A(3, "Note", "Zendesk", "[Zendesk] Enterprise request",
              "Submitted a request via support for SSO + audit logs (enterprise-tier) to pass a compliance review.", rng.randint(6, 13)),
        ]
    else:  # services_attach
        acts = [
            A(1, "Note", "Zendesk", "[Zendesk] How-to ticket pattern",
              f"{rng.randint(5,9)} 'how do I' tickets in 45 days on scheduling + data collection; low self-serve adoption.", rng.randint(33, 50)),
            A(2, "Note", "CentralReach Usage", "[CentralReach Usage] Adoption telemetry",
              f"Onboarding/clinical data collection adoption at {rng.choice([35,42,48])}% {rng.randint(80,110)} days post go-live; ScheduleAI(R) and NoteDraftAI(TM) unused.", rng.randint(14, 26)),
            A(3, "Email", "Email", "[Email] Champion note",
              "Champion asked, half-joking, 'is there any way someone could just come train our team?' — candidate for CR Institute.", rng.randint(4, 11)),
        ]
    return kind, acts


def _pattern_hidden_expansion(rng: random.Random, name: str, industry: str, idx: int) -> AccountGraph:
    """Healthy existing customer with a latent expansion only visible by
    fusing Gong + Email + Product + Support. No open expansion Opp by design."""
    today = date.today()
    contacts = _make_contacts(rng, 2, today, fresh=True, account_idx=idx)
    _kind, signal_acts = _signal_activities(rng, idx, today)
    benign = Activity(
        id=f"00TSYN-{idx}-0", type="Task", subject="Quarterly check-in logged",
        activity_date=today - timedelta(days=rng.randint(20, 40)),
        description="Routine CSM check-in. Account marked healthy, renewal closed.",
        source="Salesforce", related_to_opp_id=f"006SYN-{idx}-Renewal",
    )
    return AccountGraph(
        account=Account(
            id=f"001SYN-{idx}", name=name, industry=industry,
            arr=float(rng.choice([3_200_000, 5_400_000, 8_400_000, 11_900_000, 16_500_000])),
            health_score=rng.randint(74, 92),
            owner_id=f"005OWN-{rng.randint(1, 4)}",
        ),
        contacts=contacts,
        opportunities=[Opportunity(
            id=f"006SYN-{idx}-Renewal", name=f"{name.split()[0]} Annual Renewal",
            account_id=f"001SYN-{idx}", stage="Closed Won",
            amount=float(rng.choice([120_000, 175_000, 240_000, 320_000, 410_000])),
            close_date=today - timedelta(days=rng.randint(20, 60)),
            days_in_stage=0, probability=100,
        )],
        activities=[benign] + signal_acts,
    )


PATTERNS = [
    ("at_risk_budget", _pattern_at_risk_budget),
    ("at_risk_stale", _pattern_at_risk_stale),
    ("healthy_active", _pattern_healthy_active),
    ("healthy_negotiation", _pattern_healthy_negotiation),
    ("mixed_addon", _pattern_mixed_addon),
    ("hidden_expansion", _pattern_hidden_expansion),
]
# Weighted: keep enough at-risk content for the risk dashboard, and a strong
# ~25% hidden_expansion share so the opportunity dashboard is well populated.
PATTERN_WEIGHTS = [0.22, 0.13, 0.18, 0.12, 0.10, 0.25]


def build_expanded_set(n_synthetic: int = 85) -> list[tuple[str, AccountGraph]]:
    """Return [(label, AccountGraph)] of (5 real fixtures) + n_synthetic generated.
    Default 85 → ~90 total accounts (5 hand-crafted + 85 synthetic)."""
    rng = random.Random(RANDOM_SEED)
    out: list[tuple[str, AccountGraph]] = []
    for label, factory in ALL_FIXTURES.items():
        out.append((label, factory()))
    name_pool = SYNTHETIC_NAMES[:]
    rng.shuffle(name_pool)
    for i in range(n_synthetic):
        name = name_pool[i % len(name_pool)]
        industry = rng.choice(INDUSTRIES)
        pattern_label, pattern_fn = rng.choices(PATTERNS, weights=PATTERN_WEIGHTS, k=1)[0]
        graph = pattern_fn(rng, name, industry, i + 100)
        out.append((f"syn_{i:02d}_{pattern_label}", graph))
    return out


def main() -> None:
    expanded = build_expanded_set()
    print(f"Built {len(expanded)} AccountGraphs:")
    by_pattern: dict[str, int] = {}
    for label, _ in expanded:
        pattern = label.split("_", 2)[-1] if label.startswith("syn_") else label
        by_pattern[pattern] = by_pattern.get(pattern, 0) + 1
    for pattern, n in sorted(by_pattern.items()):
        print(f"  {n:>3}  {pattern}")
    if "--dump" in sys.argv:
        out_path = Path(__file__).resolve().parents[1] / "data" / "expanded-fixtures.json"
        out_path.parent.mkdir(parents=True, exist_ok=True)
        serialized = {
            label: graph.model_dump(mode="json")
            for label, graph in expanded
        }
        out_path.write_text(json.dumps(serialized, indent=2, default=str))
        print(f"\nWrote {out_path}")


if __name__ == "__main__":
    main()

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

# Realistic-sounding ABA / behavioral-health clinic names.
SYNTHETIC_NAMES = [
    "Northshore ABA Services",
    "Pacific Behavioral Care",
    "Rocky Mountain Pediatric Therapy",
    "Meridian Autism Center",
    "Sunrise Spectrum Services",
    "Lakeside Developmental Clinic",
    "Evergreen Behavioral Group",
    "Harbor Hill Therapy",
    "Crestline Autism Network",
    "Riverbend Pediatric Services",
    "Summit ABA Collaborative",
    "Brightpath Behavioral Health",
    "Mosaic Care Partners",
    "Stillwater Therapy Group",
    "Highland Pediatric ABA",
    "Maple Grove Behavioral",
    "Coastal Cognitive Care",
    "Trailhead Therapy Services",
    "Pinecrest Autism Services",
    "Westfield Behavioral Health",
    "Cascade Pediatric Therapy",
    "Beacon Bay ABA",
    "Cardinal Care Therapy",
    "Granite State Behavioral",
    "Heartland Autism Center",
    "Willow Creek Pediatric",
    "Iron Mountain ABA",
    "Sagebrush Behavioral",
    "Oakridge Therapy Partners",
    "Bluebird Special Services",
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


PATTERNS = [
    ("at_risk_budget", _pattern_at_risk_budget),
    ("at_risk_stale", _pattern_at_risk_stale),
    ("healthy_active", _pattern_healthy_active),
    ("healthy_negotiation", _pattern_healthy_negotiation),
    ("mixed_addon", _pattern_mixed_addon),
]
# Weighted: tilt slightly toward at-risk so the dashboard has interesting risk content.
PATTERN_WEIGHTS = [0.27, 0.18, 0.25, 0.15, 0.15]


def build_expanded_set(n_synthetic: int = 25) -> list[tuple[str, AccountGraph]]:
    """Return [(label, AccountGraph)] of (5 real fixtures) + n_synthetic generated."""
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
    expanded = build_expanded_set(n_synthetic=25)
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

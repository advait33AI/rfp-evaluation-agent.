"""The evaluation harness.

This is what turns "it works" into a number.

Two modes, because they need different things:

  Offline (no API key). Measures the deterministic half of the system:
  can the retriever find the section that addresses each criterion, and does
  the verifier separate genuine quotes from fabricated ones. Both are
  measurable against ground truth without any model involved.

  Full (needs a key). Measures the agent end to end: gap detection precision
  and recall against known planted gaps, citation fabrication rate, and an
  ablation showing what the verification loop actually buys.

The ablation is the important one. It runs the same proposals twice, once with
verification and the rescore loop disabled and once with them on, so the claim
"verification cut fabricated citations from X to Y" is measured rather than
asserted.

Ground truth comes from core/generate.py, which records exactly which criteria
each synthetic proposal addresses and which it is silent on. That is only
possible because the documents are constructed.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from core.documents import Proposal, load_proposal, normalise
from core.rubric import Criterion, CriterionScore
from core.rubrics import get_template
from core.scoring import score_criterion
from core.verify import VERIFY_THRESHOLD, verify_quote

DATASETS = {
    "software": {
        "ground_truth": "data/ground_truth.json",
        "folder": "data/proposals",
        "rubric": "Software / digital platform",
    },
    "research": {
        "ground_truth": "data/ground_truth_research.json",
        "folder": "data/proposals_research",
        "rubric": "Research / evaluation (M&E)",
    },
}


# ============================================================ metrics
@dataclass
class ConfusionCounts:
    """Counts for a binary decision, with the usual derived rates."""

    tp: int = 0
    fp: int = 0
    tn: int = 0
    fn: int = 0

    @property
    def precision(self) -> float:
        denom = self.tp + self.fp
        return self.tp / denom if denom else 0.0

    @property
    def recall(self) -> float:
        denom = self.tp + self.fn
        return self.tp / denom if denom else 0.0

    @property
    def f1(self) -> float:
        p, r = self.precision, self.recall
        return 2 * p * r / (p + r) if (p + r) else 0.0

    @property
    def accuracy(self) -> float:
        total = self.tp + self.fp + self.tn + self.fn
        return (self.tp + self.tn) / total if total else 0.0

    def as_dict(self) -> dict:
        return {
            "tp": self.tp, "fp": self.fp, "tn": self.tn, "fn": self.fn,
            "precision": round(self.precision, 3),
            "recall": round(self.recall, 3),
            "f1": round(self.f1, 3),
            "accuracy": round(self.accuracy, 3),
        }


@dataclass
class EvalResult:
    """Everything one evaluation run produced."""

    dataset: str
    mode: str
    gap_detection: ConfusionCounts = field(default_factory=ConfusionCounts)
    citations_total: int = 0
    citations_unverified: int = 0
    rescores: int = 0
    requeries: int = 0
    per_case: list[dict] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)

    @property
    def fabrication_rate(self) -> float:
        if not self.citations_total:
            return 0.0
        return self.citations_unverified / self.citations_total

    def summary(self) -> dict:
        return {
            "dataset": self.dataset,
            "mode": self.mode,
            "gap_detection": self.gap_detection.as_dict(),
            "citations": self.citations_total,
            "unverified_citations": self.citations_unverified,
            "fabrication_rate": round(self.fabrication_rate, 4),
            "rescores_triggered": self.rescores,
            "requeries_triggered": self.requeries,
        }


# ============================================ offline: retrieval quality
def evaluate_retrieval(dataset: str = "software", base: str | Path = ".") -> dict:
    """Can the retriever find evidence for criteria the vendor did address?

    No model involved. For each criterion a proposal genuinely addresses, run
    the search the agent would run and check whether anything comes back. A
    miss here means the agent would conclude "not addressed" about content that
    is sitting in the document, which is the most damaging error this system
    can make: it penalises a vendor for something they actually wrote.
    """
    from core.documents import keyword_search

    cfg = DATASETS[dataset]
    base = Path(base)
    truth = json.loads((base / cfg["ground_truth"]).read_text())
    rubric = {c.id: c for c in get_template(cfg["rubric"])}

    found = missed = 0
    misses = []

    for vendor, t in truth.items():
        prop = load_proposal(base / Path(t["file"]).name
                             if not (base / t["file"]).exists()
                             else base / t["file"], vendor)
        # Only substantive sections are expected to be retrievable. A vague
        # section by definition contains none of the vocabulary a real answer
        # would use, so failing to retrieve it is correct behaviour.
        for cid in t.get("substantive", t.get("addressed", [])):
            crit = rubric.get(cid)
            if crit is None:
                continue
            hits = keyword_search(prop, crit.evidence_hints or [crit.name],
                                  limit=6)
            if hits:
                found += 1
            else:
                missed += 1
                misses.append({"vendor": vendor, "criterion": cid,
                               "name": crit.name})

    total = found + missed
    return {
        "dataset": dataset,
        "addressed_criteria": total,
        "retrieved": found,
        "missed": missed,
        "recall": round(found / total, 3) if total else 0.0,
        "misses": misses,
    }


# ========================================= offline: verifier calibration
def evaluate_verifier(dataset: str = "software", base: str | Path = ".",
                      samples_per_doc: int = 15, seed: int = 7) -> dict:
    """Separate genuine quotes from fabricated ones, and report the margin.

    Three quote types are tested: real text from the document, real text from a
    different vendor's document, and plausible inventions. The margin between
    the worst genuine score and the best fabricated score is what matters: a
    wide margin means the threshold is not doing delicate work.
    """
    import random

    cfg = DATASETS[dataset]
    base = Path(base)
    folder = base / cfg["folder"]
    pdfs = sorted(folder.glob("*.pdf"))
    props = [load_proposal(p, p.stem.replace("_", " ").title()) for p in pdfs]
    if len(props) < 2:
        return {"error": "need at least two documents"}

    rng = random.Random(seed)
    genuine, cross, fabricated = [], [], []

    for prop in props:
        text = normalise(prop.full_text)
        for _ in range(samples_per_doc):
            i = rng.randint(0, max(0, len(text) - 200))
            q = text[i:i + 160]
            if len(q) >= 25:
                genuine.append(verify_quote(prop, q).score)

    for prop in props:
        others = [p for p in props if p.vendor != prop.vendor]
        other = rng.choice(others)
        text = normalise(other.full_text)
        for _ in range(samples_per_doc):
            i = rng.randint(0, max(0, len(text) - 200))
            q = text[i:i + 160]
            if len(q) >= 25:
                cross.append(verify_quote(prop, q).score)

    fakes = [
        "We guarantee 99.99 percent uptime backed by financial penalties and "
        "an on-site engineer for the first six months.",
        "Our proprietary engine reconciles every legacy record automatically "
        "with no manual intervention required at any stage.",
        "We will provide unlimited free enhancements for three years following "
        "the go-live date at no additional charge.",
        "All source code is transferred to the client under an irrevocable "
        "perpetual open source licence on completion.",
        "Our team includes twelve certified data protection officers based "
        "permanently in the client country office.",
    ]
    for prop in props:
        for f in fakes:
            fabricated.append(verify_quote(prop, f).score)

    def stats(xs):
        return {"n": len(xs),
                "min": round(min(xs), 1) if xs else None,
                "mean": round(sum(xs) / len(xs), 1) if xs else None,
                "max": round(max(xs), 1) if xs else None}

    false_rejects = sum(1 for x in genuine if x < VERIFY_THRESHOLD)
    false_accepts = sum(1 for x in fabricated if x >= VERIFY_THRESHOLD)
    margin = (min(genuine) - max(fabricated)) if genuine and fabricated else None

    return {
        "dataset": dataset,
        "threshold": VERIFY_THRESHOLD,
        "genuine": stats(genuine),
        "cross_document": stats(cross),
        "fabricated": stats(fabricated),
        "false_rejects": false_rejects,
        "false_accepts": false_accepts,
        "false_reject_rate": round(false_rejects / len(genuine), 4)
                             if genuine else 0.0,
        "false_accept_rate": round(false_accepts / len(fabricated), 4)
                             if fabricated else 0.0,
        "margin": round(margin, 1) if margin is not None else None,
    }


# ================================================ full: end to end agent
def _load_dataset(dataset: str, base: Path
                  ) -> tuple[dict, list[Criterion], dict[str, Proposal]]:
    cfg = DATASETS[dataset]
    truth = json.loads((base / cfg["ground_truth"]).read_text())
    rubric = get_template(cfg["rubric"])
    props = {}
    for vendor, t in truth.items():
        path = base / t["file"]
        if not path.exists():
            path = base / cfg["folder"] / Path(t["file"]).name
        props[vendor] = load_proposal(path, vendor)
    return truth, rubric, props


def evaluate_agent(ask, dataset: str = "software", base: str | Path = ".",
                   verification: bool = True, progress=None) -> EvalResult:
    """Score every proposal and compare gap detection against ground truth.

    A "gap" is a criterion the agent scores 0 or 1. Ground truth says which
    criteria each proposal genuinely does not address. So:

      true positive   agent flagged a gap that is really absent
      false positive  agent flagged a gap on content that is present
      false negative  agent missed a gap that is really absent

    False positives are the expensive error in procurement: they penalise a
    vendor for something they actually wrote.

    Set verification=False to run the ablation: the model still cites, but
    fabricated citations are neither caught nor re-scored, so the fabrication
    rate is what the model produces unaided.
    """
    base = Path(base)
    truth, rubric, props = _load_dataset(dataset, base)
    result = EvalResult(dataset=dataset,
                        mode="with_verification" if verification
                        else "no_verification")

    if not verification:
        # Patch the rescore ceiling to 1 so a failed check cannot trigger a
        # retry. Citations are still verified for measurement, but the result
        # no longer influences the score, which is exactly the ablation.
        import core.scoring as sc
        original = sc.MAX_RESCORE_ATTEMPTS
        sc.MAX_RESCORE_ATTEMPTS = 1

    try:
        total_cases = sum(len(rubric) for _ in props)
        done = 0
        for vendor, prop in props.items():
            # Both absent and vague count as gaps: a section that commits to
            # nothing checkable has not addressed the criterion, and catching
            # that vendor is the main thing this system is for.
            expected = set(truth[vendor].get(
                "expected_gaps", truth[vendor]["absent"]))
            for crit in rubric:
                done += 1
                if progress:
                    progress(done, total_cases, f"{vendor} / {crit.id}")

                score, trace = score_criterion(ask, prop, crit)

                really_absent = crit.id in expected
                flagged = score.is_gap

                if flagged and really_absent:
                    result.gap_detection.tp += 1
                elif flagged and not really_absent:
                    result.gap_detection.fp += 1
                elif not flagged and really_absent:
                    result.gap_detection.fn += 1
                else:
                    result.gap_detection.tn += 1

                result.citations_total += len(score.citations)
                result.citations_unverified += sum(
                    1 for c in score.citations if not c.verified)
                if trace.needed_rescore:
                    result.rescores += 1
                if trace.needed_requery:
                    result.requeries += 1

                result.per_case.append({
                    "vendor": vendor,
                    "criterion": crit.id,
                    "criterion_name": crit.name,
                    "really_absent": really_absent,
                    "agent_score": score.score,
                    "agent_flagged_gap": flagged,
                    "correct": flagged == really_absent,
                    "citations": len(score.citations),
                    "unverified": sum(1 for c in score.citations
                                      if not c.verified),
                    "attempts": trace.attempts,
                })
    finally:
        if not verification:
            import core.scoring as sc
            sc.MAX_RESCORE_ATTEMPTS = original

    return result


def run_ablation(ask, dataset: str = "software", base: str | Path = ".",
                 progress=None) -> dict:
    """Run the agent with and without verification and compare.

    This is the headline experiment. Same proposals, same rubric, same model.
    The only difference is whether fabricated citations are caught and
    re-scored.
    """
    without = evaluate_agent(ask, dataset, base, verification=False,
                             progress=progress)
    with_ver = evaluate_agent(ask, dataset, base, verification=True,
                              progress=progress)

    return {
        "dataset": dataset,
        "without_verification": without.summary(),
        "with_verification": with_ver.summary(),
        "fabrication_rate_before": round(without.fabrication_rate, 4),
        "fabrication_rate_after": round(with_ver.fabrication_rate, 4),
        "gap_f1_before": round(without.gap_detection.f1, 3),
        "gap_f1_after": round(with_ver.gap_detection.f1, 3),
    }


# ==================================================== reporting helpers
def print_offline_report(base: str | Path = ".") -> dict:
    """Run and print everything measurable without an API key."""
    out = {}
    print("=" * 66)
    print("OFFLINE EVALUATION (no API key required)")
    print("=" * 66)

    for dataset in DATASETS:
        print(f"\n--- {dataset} ---\n")

        r = evaluate_retrieval(dataset, base)
        out[f"{dataset}_retrieval"] = r
        print(f"Retrieval recall on criteria the vendor did address:")
        print(f"  {r['retrieved']}/{r['addressed_criteria']} found "
              f"({r['recall']:.1%})")
        if r["misses"]:
            print(f"  Missed:")
            for m in r["misses"]:
                print(f"    {m['vendor']} / {m['criterion']} {m['name']}")

        v = evaluate_verifier(dataset, base)
        out[f"{dataset}_verifier"] = v
        print(f"\nVerifier, threshold {v['threshold']:.0f}:")
        print(f"  genuine quotes    n={v['genuine']['n']:3}  "
              f"min {v['genuine']['min']:5.1f}  mean {v['genuine']['mean']:5.1f}")
        print(f"  cross-document    n={v['cross_document']['n']:3}  "
              f"mean {v['cross_document']['mean']:5.1f}")
        print(f"  fabricated        n={v['fabricated']['n']:3}  "
              f"max {v['fabricated']['max']:5.1f}")
        print(f"  false rejects {v['false_rejects']} "
              f"({v['false_reject_rate']:.1%}), "
              f"false accepts {v['false_accepts']} "
              f"({v['false_accept_rate']:.1%})")
        if v["margin"] is not None:
            print(f"  margin between worst genuine and best fabricated: "
                  f"{v['margin']:.1f} points")

    print("\n" + "=" * 66)
    return out


def print_agent_report(result: EvalResult) -> None:
    """Print an end-to-end evaluation result."""
    s = result.summary()
    g = s["gap_detection"]
    print(f"\n--- {result.dataset}, {result.mode} ---")
    print(f"Gap detection:")
    print(f"  precision {g['precision']:.3f}   recall {g['recall']:.3f}   "
          f"F1 {g['f1']:.3f}   accuracy {g['accuracy']:.3f}")
    print(f"  tp {g['tp']}  fp {g['fp']}  tn {g['tn']}  fn {g['fn']}")
    print(f"Citations: {s['citations']} total, "
          f"{s['unverified_citations']} unverified "
          f"({s['fabrication_rate']:.1%})")
    print(f"Loops: {s['rescores_triggered']} rescores, "
          f"{s['requeries_triggered']} requeries")

    wrong = [c for c in result.per_case if not c["correct"]]
    if wrong:
        print(f"\nFailure cases ({len(wrong)}):")
        for c in wrong[:12]:
            kind = ("false positive, flagged a gap that is not there"
                    if c["agent_flagged_gap"] else
                    "false negative, missed a real gap")
            print(f"  {c['vendor']:28} {c['criterion']:8} "
                  f"score {c['agent_score']}  {kind}")


if __name__ == "__main__":
    import sys

    base = Path(__file__).resolve().parent.parent
    offline = print_offline_report(base)

    key = ""
    for i, arg in enumerate(sys.argv):
        if arg == "--key" and i + 1 < len(sys.argv):
            key = sys.argv[i + 1]

    if not key:
        print("\nFor the end-to-end and ablation numbers, supply a Groq key:")
        print("  python core/evaluate.py --key YOUR_GROQ_KEY")
        raise SystemExit

    from core.llm import list_models, make_ask, make_client, pick_model

    client = make_client(key)
    model = pick_model(list_models(client))
    ask = make_ask(client, model)
    print(f"\nUsing model: {model}")

    def prog(i, n, label):
        if i % 5 == 0 or i == n:
            print(f"  [{i}/{n}] {label}")

    print("\n" + "=" * 66)
    print("END TO END EVALUATION")
    print("=" * 66)

    for dataset in DATASETS:
        print(f"\nRunning ablation on {dataset}...")
        ab = run_ablation(ask, dataset, base, prog)
        print(f"\nABLATION, {dataset}:")
        print(f"  fabricated citations without verification: "
              f"{ab['fabrication_rate_before']:.1%}")
        print(f"  fabricated citations with verification:    "
              f"{ab['fabrication_rate_after']:.1%}")
        print(f"  gap detection F1 without: {ab['gap_f1_before']:.3f}")
        print(f"  gap detection F1 with:    {ab['gap_f1_after']:.3f}")

        out = base / f"eval_results_{dataset}.json"
        out.write_text(json.dumps(ab, indent=2))
        print(f"  written to {out.name}")

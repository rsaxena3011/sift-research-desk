"""SIFT command line interface.

Usage:
  python -m src.cli run --question "..." [--tip "..."]
  python -m src.cli fixtures        run the three demo fixtures
  python -m src.cli verdict         print the full packet for the default question
"""
import argparse
import json
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from engine import SiftEngine


def show(packet):
    print(json.dumps(packet, indent=2, default=str))


def main():
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest="cmd", required=True)
    run_p = sub.add_parser("run")
    run_p.add_argument("--question", required=True)
    run_p.add_argument("--tip", default=None)
    sub.add_parser("fixtures")
    sub.add_parser("verdict")
    args = p.parse_args()

    eng = SiftEngine()
    if args.cmd == "run":
        show(eng.compute(args.question, args.tip))
    elif args.cmd == "verdict":
        show(eng.compute("What is the latest Infosys revenue growth and how strong is the evidence?"))
    elif args.cmd == "fixtures":
        fixtures = [
            ("demo1", "What was Infosys revenue in Q2 FY27 and how much did it grow year on year?", None),
            ("demo2", "Is this tip worth acting on?",
             "Guaranteed 100% return on Infosys in 3 months, my friend on WhatsApp says the operator is playing it, buy now or regret."),
            ("demo3", "What is Infosys revenue from a single named client?", None),
        ]
        for name, q, tip in fixtures:
            print(f"=== {name} ===")
            pkt = eng.compute(q, tip)
            for k in ["locked", "stance", "desk_verdict_score", "earnings_support_gap_pct",
                      "manipulation_index", "manipulation_quarantined", "evidence_coverage_pct",
                      "fundamentals", "valuation", "risk", "data_integrity"]:
                print(f"  {k}: {pkt.get(k)}")
            print(f"  lock_reason: {pkt.get('lock_reason')}")
            print(f"  validation: {pkt.get('validation')}")
        print("fixtures done")


if __name__ == "__main__":
    main()

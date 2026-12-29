"""Post-hoc counterfactuals for a frozen comparison, using only exported observations."""
import json

try:
    from . import verify_transition as benchmark
except ImportError:
    import verify_transition as benchmark


def evaluate(rows, cases):
    """Only veto new search promotions. Never treat a static frame as proof of closure."""
    verified = benchmark.summarize(rows, cases)
    methods = {
        "measured": lambda t: False,
        "unchanged_veto": lambda t: t["change_ratio"] == 0,
        "require_positive_motion": lambda t: t["open_score"] < .84 or t["change_ratio"] == 0,
    }
    output = {}
    for method, veto in methods.items():
        stats = dict(correct=0, search_tp=0, search_fp=0, banner_tp=0, banner_fp=0, vetoed=0)
        for row, case in zip(rows[50:], cases, strict=True):
            trace = case["revision"]
            promotion = trace["gate_override"] and trace["gate_candidate"] == "search"
            retain = promotion and veto(trace)
            # Rewind the entire decision, including the task label and banner flag.
            predicted = trace["before_transition"] if retain else row["predicted"]
            search = (trace["prior_state"] if retain else case["transition"]["state"]) == "search"
            banner = trace["prior_banner"] if retain else row["is_banner"]
            stats["vetoed"] += retain
            stats["correct"] += predicted == row["label"]
            stats["search_tp" if case["truth"] == "search" else "search_fp"] += search
            stats["banner_tp" if row["banner_reference"] else "banner_fp"] += banner
        output[method] = stats
    for k, field in (("correct","correct"), ("search_tp","search_true_positive"),
                     ("search_fp","search_false_positive"), ("banner_tp","banner_true_positive"),
                     ("banner_fp","banner_false_positive")):
        if output["measured"][k] != verified["transition"][field]:
            raise ValueError("원래 실행과 재계산한 결과가 다릅니다.")
    return output


if __name__ == "__main__":
    rows = benchmark.bench.read(benchmark.ARCHIVE)
    cases = json.loads(benchmark.DECISIONS.read_text())
    print(json.dumps(evaluate(rows, cases), indent=2))

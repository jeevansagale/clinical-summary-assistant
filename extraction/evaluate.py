# extraction/evaluate.py
from lexicon import canonicalize_drug


def _norm(s: str) -> str:
    return " ".join((s or "").lower().strip().split())


def _item_key(category: str, item: dict) -> tuple:
    if category == "medications":
        return (
            canonicalize_drug(item.get("drug", "")),
            _norm(item.get("dose", "")),
            _norm(item.get("status", "")),
            item.get("source", {}).get("chunk_id", item.get("chunk_id", "")),
        )
    if category == "problems":
        return (
            _norm(item.get("diagnosis", "")),
            _norm(item.get("status", "")),
            item.get("source", {}).get("chunk_id", item.get("chunk_id", "")),
        )
    if category == "allergies":
        return (
            _norm(item.get("substance", "")),
            item.get("source", {}).get("chunk_id", item.get("chunk_id", "")),
        )
    if category == "labs":
        return (
            _norm(item.get("test_name", "")),
            _norm(str(item.get("value", ""))),
            item.get("source", {}).get("chunk_id", item.get("chunk_id", "")),
        )
    return (
        _norm(item.get("description", "")),
        item.get("source", {}).get("chunk_id", item.get("chunk_id", "")),
    )


def score_predictions(predicted_records: dict, gold_records: dict, chunks_by_id: dict) -> dict:
    """
    Computes Precision, Recall, F1 per category and % of predicted items with verified quotes.
    """
    report = {"per_category": {}, "overall": {}}
    total_tp = total_fp = total_fn = 0
    total_items = 0
    verified_quotes = 0

    for cat in ("medications", "problems", "allergies", "labs", "timeline_events"):
        preds = predicted_records.get(cat, [])
        golds = gold_records.get(cat, [])

        # Check quote verification against original chunk text
        for p in preds:
            total_items += 1
            src = p.get("source", p)
            cid = src.get("chunk_id", "")
            quote = src.get("quote", "")
            c_text = chunks_by_id.get(cid, {}).get("text", "")
            if quote and quote in c_text:
                verified_quotes += 1

        pred_keys = {_item_key(cat, p) for p in preds}
        gold_keys = {_item_key(cat, g) for g in golds}

        tp = len(pred_keys & gold_keys)
        fp = len(pred_keys - gold_keys)
        fn = len(gold_keys - pred_keys)

        prec = tp / (tp + fp) if (tp + fp) else 1.0
        rec = tp / (tp + fn) if (tp + fn) else 1.0
        f1 = (2 * prec * rec / (prec + rec)) if (prec + rec) else 0.0

        report["per_category"][cat] = {
            "precision": round(prec, 4),
            "recall": round(rec, 4),
            "f1": round(f1, 4),
            "tp": tp,
            "fp": fp,
            "fn": fn,
        }
        total_tp += tp
        total_fp += fp
        total_fn += fn

    o_prec = total_tp / (total_tp + total_fp) if (total_tp + total_fp) else 1.0
    o_rec = total_tp / (total_tp + total_fn) if (total_tp + total_fn) else 1.0
    o_f1 = (2 * o_prec * o_rec / (o_prec + o_rec)) if (o_prec + o_rec) else 0.0

    report["overall"] = {
        "precision": round(o_prec, 4),
        "recall": round(o_rec, 4),
        "f1": round(o_f1, 4),
        "verified_quote_pct": round((verified_quotes / total_items) * 100, 2) if total_items else 100.0,
    }
    return report
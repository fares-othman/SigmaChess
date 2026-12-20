"""Run the five independent developer comparisons against the same input."""

import json
import sys
from time import perf_counter

from . import aco, ga, pso
from .compare import SearchRequest
from .position_models import VERSION, PositionModels
from .versions import PILOT_SHA256


def compare(req, models):
    board = req.position()
    rows = []
    for name, method in (("ANN", models.ann), ("SVM", models.svm)):
        start = perf_counter()
        score = method(board)
        elapsed = (perf_counter() - start) * 1000
        row = {
            "algorithm": name,
            "modelVersion": VERSION,
            "modelSha256": models.digest,
            "elapsedMs": round(elapsed, 3),
        }
        if name == "SVM":
            row["margin"], score = score
        rows.append(row | {"scoreCpWhite": score})
    for module in (pso, aco, ga):
        rows.append(module.recommend(req))
    return {"requestId": req.requestId, "results": rows}


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Expected pilot model path")
    try:
        req = SearchRequest.model_validate_json(sys.stdin.read())
        models = PositionModels(sys.argv[1], expected_sha256=PILOT_SHA256)
        print(json.dumps(compare(req, models)))
    except ValueError as error:
        raise SystemExit(str(error)) from None

"""MySQL review queue. Commit one analysis and its cursor atomically."""

from time import sleep

from ai import inference
from .database import db, one


def enqueue(c, gid, plies):
    mid = inference.register_model(c)
    c.execute(
        """INSERT INTO review_jobs(game_id,model_id,status) VALUES(%s,%s,%s)
        ON DUPLICATE KEY UPDATE status=IF(status='failed','queued',status)""",
        (gid, mid, "queued" if plies else "done"),
    )
    return one(
        c,
        "SELECT status,next_ply AS nextPly FROM review_jobs WHERE game_id=%s AND model_id=%s",
        (gid, mid),
    )


def step(models, game_id=None):
    with db() as c:
        model = one(
            c,
            "SELECT model_id FROM ai_models WHERE name='Sigma' AND version=%s",
            (inference.HYBRID_VERSION,),
        )
        if not model:
            return False
        mid = model["model_id"]
        job = one(
            c,
            """SELECT game_id,next_ply FROM review_jobs WHERE model_id=%s
            AND status IN ('queued','running') AND (%s IS NULL OR game_id=%s)
            ORDER BY game_id LIMIT 1 FOR UPDATE SKIP LOCKED""",
            (mid, game_id, game_id),
        )
        if not job:
            return False
        gid, ply = job["game_id"], job["next_ply"]
        game = one(
            c,
            "SELECT initial_fen,version FROM games WHERE game_id=%s AND state='finished'",
            (gid,),
        )
        c.execute(
            "SELECT uci FROM moves WHERE game_id=%s ORDER BY ply LIMIT %s",
            (gid, ply + 1),
        )
        moves = [r["uci"] for r in c.fetchall()]
        status = "failed"
        if game and len(moves) >= ply and ply > 0:
            try:
                req = inference.Request(
                    requestId=f"{gid}_{ply}",
                    version=game["version"],
                    mode="review",
                    task="review",
                    startFen=game["initial_fen"],
                    movesUci=moves[: ply - 1],
                    playedMove=moves[ply - 1],
                    depthPlies=2,
                    timeMs=2000,
                    seed=42,
                )
                result = inference.infer(req, models)
            except (TimeoutError, ValueError):
                result = None
            if result and result.status == "ok" and result.bestMove:
                mate = result.mate
                distance = (
                    mate.plies * (1 if mate.winner == "white" else -1) if mate else None
                )
                c.execute(
                    """INSERT INTO analysis_runs(game_id,position_ply,model_id,depth,time_ms,score_cp,mate_in,best_uci)
                    VALUES(%s,%s,%s,%s,%s,%s,%s,%s)""",
                    (
                        gid,
                        ply - 1,
                        mid,
                        req.depthPlies,
                        round(result.elapsedMs),
                        result.scoreCpWhite,
                        distance,
                        result.bestMove,
                    ),
                )
                status = "done" if ply == len(moves) else "running"
                ply += 1
        c.execute(
            "UPDATE review_jobs SET status=%s,next_ply=%s WHERE game_id=%s AND model_id=%s",
            (status, ply, gid, mid),
        )
        return True


if __name__ == "__main__":
    models = inference.configured()
    if models is None:
        raise SystemExit("Set SIGMA_HYBRID_MODEL before starting review jobs")
    while True:
        if not step(models):
            sleep(1)

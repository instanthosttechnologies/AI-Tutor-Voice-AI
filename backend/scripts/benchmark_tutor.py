"""Performance & Concurrency Benchmark for AI Tutor Voice AI (Step 18)."""
import statistics
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.db.session import SessionLocal
from app.services.rag.hybrid_rag import hybrid_search_chunks
from app.services.tutor.engine import process_tutor_turn


def _percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    s = sorted(values)
    k = min(len(s) - 1, int(len(s) * pct))
    return round(s[k], 2)


def main() -> None:
    db = SessionLocal()
    try:
        # 1. Hybrid RAG retrieval latency (20 runs)
        rag_times = []
        queries = [
            "torque specification",
            "preventive maintenance",
            "brake lining precautions",
            "warranty details",
        ]
        for i in range(20):
            q = queries[i % len(queries)]
            t0 = time.perf_counter()
            hybrid_search_chunks(db, q, top_k=3)
            rag_times.append((time.perf_counter() - t0) * 1000.0)

        # 2. Full Tutor Turn latency (20 runs)
        turn_times = []
        msgs = ["Hello", "Trailer Axle", "Don'ts", "Explain step by step", "Next point"]
        for i in range(20):
            t0 = time.perf_counter()
            process_tutor_turn(db, "bench-seq-1", msgs[i % len(msgs)])
            turn_times.append((time.perf_counter() - t0) * 1000.0)

        print(f"RAG_LATENCY_MS | p50={_percentile(rag_times, 0.5):.2f} p95={_percentile(rag_times, 0.95):.2f} max={max(rag_times):.2f}")
        print(f"TURN_LATENCY_MS | p50={_percentile(turn_times, 0.5):.2f} p95={_percentile(turn_times, 0.95):.2f} max={max(turn_times):.2f}")
    finally:
        db.close()

    # 3. Concurrent session burst (10 threads)
    def worker(idx: int) -> float:
        s = SessionLocal()
        try:
            t0 = time.perf_counter()
            process_tutor_turn(s, f"bench-conc-{idx}", "TMS warranty")
            return (time.perf_counter() - t0) * 1000.0
        finally:
            s.close()

    with ThreadPoolExecutor(max_workers=10) as ex:
        conc_times = list(ex.map(worker, range(10)))
    print(f"CONCURRENT_10_MS | avg={statistics.mean(conc_times):.2f} p95={_percentile(conc_times, 0.95):.2f} max={max(conc_times):.2f}")


if __name__ == "__main__":
    main()

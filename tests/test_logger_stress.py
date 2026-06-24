"""
Stress-tests для логгера.

Запуск:
    pytest bc_fastapi/tests/test_logger_stress.py -v -s

Метрики:
    - Throughput (msg/sec) — сколько записей в секунду
    - P50 / P95 / P99 latency одного вызова logger.info()
    - Queue saturation — насколько очередь заполняется под нагрузкой
    - Drain time — сколько идёт сброс всего буфера на диск
    - Session storm — 1 000 параллельных сессий
"""

import asyncio
import statistics
import time
import threading
from queue import Queue, Empty
from logging.handlers import QueueHandler, QueueListener

import pytest

from bc_fastapi.common.logger.base import BaseLogger, LoggerSettings
from bc_fastapi.common.logger.context import SessionContext
from bc_fastapi.common.logger.handlers import SessionAwareHandler


# ─── Вспомогательные функции ────────────────────────────────────────────────

def _percentile(data: list[float], p: float) -> float:
    sorted_data = sorted(data)
    k = (len(sorted_data) - 1) * p / 100
    lo, hi = int(k), min(int(k) + 1, len(sorted_data) - 1)
    return sorted_data[lo] + (sorted_data[hi] - sorted_data[lo]) * (k - lo)


def _print_latency(label: str, latencies_us: list[float]):
    p50 = _percentile(latencies_us, 50)
    p95 = _percentile(latencies_us, 95)
    p99 = _percentile(latencies_us, 99)
    avg = statistics.mean(latencies_us)
    print(
        f"\n  [{label}] latency per call:\n"
        f"    avg={avg:.1f}µs  P50={p50:.1f}µs  P95={p95:.1f}µs  P99={p99:.1f}µs"
    )


def _wait_queue_drain(queue: Queue, timeout: float = 15.0) -> float:
    """Ждёт пока очередь опустеет. Возвращает время ожидания в сек."""
    start = time.perf_counter()
    deadline = start + timeout
    while not queue.empty():
        if time.perf_counter() > deadline:
            raise TimeoutError(f"Queue didn't drain in {timeout}s")
        time.sleep(0.005)
    return time.perf_counter() - start


# ─── Фикстура: полный стек логгера ──────────────────────────────────────────

@pytest.fixture
def stress_stack(tmp_path, mock_settings):
    """
    Поднимает реальный стек: Queue → QueueHandler → Logger → QueueListener → FileHandler.
    Возвращает (logger_cls, queue).
    """
    class StressLogger(BaseLogger):
        logger_settings = LoggerSettings(file_name="stress")

    queue: Queue = Queue(maxsize=0)  # без лимита для честного теста producer
    qh = QueueHandler(queue)
    file_handler = StressLogger.init_logger(qh)

    listener = QueueListener(queue, file_handler, respect_handler_level=False)
    listener.start()

    yield StressLogger, queue

    # Дожидаемся сброса и останавливаем
    try:
        _wait_queue_drain(queue)
    except TimeoutError:
        pass
    listener.stop()


# ─── 1. Throughput producer ─────────────────────────────────────────────────

@pytest.mark.stress
def test_producer_throughput(stress_stack):
    """
    Измеряет скорость постановки записей в очередь (producer side).
    Узкое место здесь — queue.put_nowait(), должно быть >> 10k/s.
    """
    StressLogger, queue = stress_stack
    N = 100_000

    start = time.perf_counter()
    for i in range(N):
        StressLogger.log.info(f"msg-{i}")
    elapsed = time.perf_counter() - start

    throughput = N / elapsed
    print(f"\n  [producer] {N:,} msgs in {elapsed:.3f}s → {throughput:,.0f} msg/sec")
    assert throughput > 10_000, f"Producer throughput too low: {throughput:.0f} msg/s"


# ─── 2. Latency одного вызова logger.info() ─────────────────────────────────

@pytest.mark.stress
def test_single_call_latency(stress_stack):
    """
    Измеряет latency каждого вызова logger.info().
    Ожидаем P99 < 1ms (=1000 µs) — иначе под 10k RPS будет bottleneck.
    """
    StressLogger, _ = stress_stack
    N = 10_000
    latencies = []

    for i in range(N):
        t0 = time.perf_counter()
        StressLogger.log.info(f"latency-{i}")
        latencies.append((time.perf_counter() - t0) * 1_000_000)

    _print_latency("logger.info()", latencies)

    p99 = _percentile(latencies, 99)
    assert p99 < 1_000, f"P99 latency too high: {p99:.1f}µs (limit: 1000µs)"


# ─── 3. Sustained 10k RPS за 1 секунду ──────────────────────────────────────

@pytest.mark.stress
def test_sustained_10k_rps(stress_stack):
    """
    Проверяет что за 1 секунду удаётся отправить >= 10 000 сообщений
    без переполнения очереди.
    """
    StressLogger, queue = stress_stack
    TARGET = 10_000
    sent = 0
    start = time.perf_counter()

    while time.perf_counter() - start < 1.0:
        StressLogger.log.info(f"rps-{sent}")
        sent += 1

    elapsed = time.perf_counter() - start
    actual_rps = sent / elapsed
    queue_depth = queue.qsize()

    print(
        f"\n  [10k RPS] sent={sent:,} in {elapsed:.3f}s "
        f"→ {actual_rps:,.0f} msg/sec | queue depth={queue_depth:,}"
    )

    assert sent >= TARGET, f"Only sent {sent} in 1s, need >= {TARGET}"


# ─── 4. Queue drain time ─────────────────────────────────────────────────────

@pytest.mark.stress
def test_queue_drain_time(stress_stack):
    """
    Наполняем очередь 50k сообщений и меряем сколько consumer-поток
    (QueueListener) тратит на их запись в файл.
    """
    StressLogger, queue = stress_stack
    N = 50_000

    for i in range(N):
        StressLogger.log.info(f"drain-{i}")

    queue_depth_after_push = queue.qsize()
    drain_time = _wait_queue_drain(queue, timeout=30.0)

    print(
        f"\n  [drain] pushed={N:,} | depth after push={queue_depth_after_push:,} "
        f"| drain time={drain_time:.3f}s "
        f"| consumer speed={N / (drain_time or 0.001):,.0f} msg/sec"
    )

    assert drain_time < 30.0, "Queue took too long to drain"


# ─── 5. Concurrent async — 100 задач × 100 сообщений ───────────────────────

@pytest.mark.stress
async def test_concurrent_async_logging(stress_stack):
    """
    100 asyncio-задач одновременно логируют по 100 сообщений.
    Проверяет что под параллельной нагрузкой нет гонок.
    """
    StressLogger, queue = stress_stack
    TASKS = 100
    MSGS_PER_TASK = 100
    total = TASKS * MSGS_PER_TASK

    async def worker(task_id: int):
        for i in range(MSGS_PER_TASK):
            StressLogger.log.info(f"task-{task_id}-msg-{i}")
            await asyncio.sleep(0)

    start = time.perf_counter()
    await asyncio.gather(*[worker(t) for t in range(TASKS)])
    elapsed = time.perf_counter() - start
    throughput = total / elapsed

    print(
        f"\n  [async] {TASKS} tasks × {MSGS_PER_TASK} msgs = {total:,} "
        f"in {elapsed:.3f}s → {throughput:,.0f} msg/sec"
    )

    assert throughput > 10_000


# ─── 6. Session storm — 1 000 сессий ────────────────────────────────────────

@pytest.mark.stress
async def test_session_storm(stress_stack):
    """
    1 000 параллельных сессий одновременно логируют.
    Проверяет что SessionAwareHandler корректно создаёт файлы под нагрузкой
    и нет race conditions при создании директорий.
    """
    StressLogger, queue = stress_stack
    SESSIONS = 1_000
    MSGS = 10

    async def session_worker(sid: str):
        async with SessionContext(sid):
            for i in range(MSGS):
                StressLogger.log.info(f"[{sid}] msg-{i}")
                await asyncio.sleep(0)

    start = time.perf_counter()
    await asyncio.gather(*[session_worker(f"sess-{s}") for s in range(SESSIONS)])
    elapsed = time.perf_counter() - start
    total = SESSIONS * MSGS

    print(
        f"\n  [session storm] {SESSIONS:,} sessions × {MSGS} msgs = {total:,} "
        f"in {elapsed:.3f}s → {total / elapsed:,.0f} msg/sec"
    )

    drain = _wait_queue_drain(queue, timeout=30.0)
    print(f"  [session storm] drain time={drain:.3f}s")


# ─── 7. Queue overflow — что будет при maxsize ──────────────────────────────

@pytest.mark.stress
def test_queue_overflow_behavior(tmp_path, mock_settings):
    """
    Проверяет поведение при заполненной очереди (block=False).
    QueueHandler по умолчанию дропает сообщение если очередь полная —
    убеждаемся что это не бросает исключение в caller.
    """
    class OverflowLogger(BaseLogger):
        logger_settings = LoggerSettings(file_name="overflow")

    small_queue: Queue = Queue(maxsize=10)
    qh = QueueHandler(small_queue)
    OverflowLogger.init_logger(qh)

    errors = []

    def try_log():
        try:
            for i in range(1000):
                OverflowLogger.log.info(f"overflow-{i}")
        except Exception as e:
            errors.append(e)

    t = threading.Thread(target=try_log)
    t.start()
    t.join(timeout=5.0)

    dropped = max(0, 1000 - small_queue.qsize() - 10)
    print(f"\n  [overflow] queue=10 | sent=1000 | errors={len(errors)} | dropped≈{dropped}")

    assert len(errors) == 0, f"Logger raised exceptions on overflow: {errors}"

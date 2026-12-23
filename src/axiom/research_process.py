"""Optional killable execution wrapper for a serializable analytical adapter."""
import multiprocessing
from time import monotonic
from src.axiom.analytical_contracts import ToolResult


def _execute(connection, engine, plan, budget, with_audit):
    try:
        if with_audit:
            result, audit = engine.execute_with_audit(plan, budget=budget)
        else:
            result, audit = engine.execute(plan, budget=budget), None
        if len(result.rows) > budget.max_rows:
            raise ValueError('Analytical row budget exceeded.')
        connection.send(('ok', (result.to_dict(), audit)))
    except BaseException as error:
        connection.send(('error', type(error).__name__))
    finally:
        connection.close()


class IsolatedAnalyticalExecutor:
    """Run each tool in a fresh spawn process and stop it on cancellation/deadline.

    The engine must be pickleable; it must construct database connections inside
    execute(). The wrapper is opt-in until integration validates that property.
    """
    def __init__(self, engine):
        self.engine = engine
        self.cancelled = lambda: False
        self.deadline = None

    def begin_job(self, budget, *, cancelled=lambda: False):
        self.cancelled = cancelled
        self.deadline = monotonic() + budget.max_job_wall_s

    def execute(self, plan, *, budget):
        result, _ = self._run(plan, budget=budget, with_audit=False)
        return result

    def execute_with_audit(self, plan, *, budget):
        if not hasattr(self.engine, 'execute_with_audit'):
            raise ValueError('The isolated engine does not provide an audit record.')
        return self._run(plan, budget=budget, with_audit=True)

    def _run(self, plan, *, budget, with_audit):
        if self.deadline is None: self.begin_job(budget)
        ctx = multiprocessing.get_context('spawn')
        parent, child = ctx.Pipe(duplex=False)
        worker = ctx.Process(target=_execute, args=(child, self.engine, plan, budget, with_audit))
        try:
            worker.start()
            child.close()
            deadline = min(self.deadline, monotonic() + budget.sql_timeout_s)
            while True:
                if self.cancelled(): raise InterruptedError('Analytical execution cancelled.')
                remaining = deadline - monotonic()
                if remaining <= 0: raise TimeoutError('Analytical execution deadline exceeded.')
                if parent.poll(min(.05, remaining)):
                    status, payload = parent.recv()
                    if status != 'ok': raise RuntimeError(f'Analytical worker failed ({payload}).')
                    result, audit = payload
                    return ToolResult.from_dict(result), audit
                if not worker.is_alive(): raise RuntimeError('Analytical worker exited without a result.')
        finally:
            parent.close()
            child.close()
            if worker.is_alive():
                worker.terminate()
                worker.join(1)
                if worker.is_alive(): worker.kill()
            if worker.pid is not None: worker.join()

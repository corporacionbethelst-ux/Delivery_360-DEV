"""Monotonic timing of a local restore rehearsal; no production RTO/RPO claim."""
from datetime import datetime, timezone
import math
import time


def objective_seconds(value):
    if type(value) is not int or not 1 <= value <= 86400:
        raise ValueError('Local recovery objective must be 1..86400 whole seconds')
    return value


class RehearsalTimer:
    phases = ('preflight', 'restore_and_verification', 'shutdown')
    def __init__(self, objective=None, *, clock=time.monotonic, now=lambda:datetime.now(timezone.utc)):
        if objective is not None:objective_seconds(objective)
        self.objective=objective;self.clock=clock;self.now=now;self.started=self.previous=self.read();self.started_at=now().isoformat();self.values={}
    def read(self):
        value=self.clock()
        if type(value) not in (int,float) or not math.isfinite(value):raise ValueError('Invalid monotonic timing')
        return value
    def mark(self,name):
        if len(self.values)>=3 or name!=self.phases[len(self.values)]:raise ValueError('Recovery phases out of order')
        current=self.read()
        if current<self.previous:raise ValueError('Monotonic clock reversed')
        self.values[name]=current-self.previous;self.previous=current
    def finish(self):
        self.mark('shutdown');elapsed=self.previous-self.started
        return dict(schema=1,scope='local_isolated_restore',started_at_utc=self.started_at,completed_at_utc=self.now().isoformat(),
                    elapsed_seconds=round(elapsed,6),phases_seconds={key:round(value,6) for key,value in self.values.items()},
                    objective_seconds=self.objective,objective_met=None if self.objective is None else elapsed<=self.objective,
                    production_rto_verified=False,production_rpo_verified=False,changes_readiness=False)

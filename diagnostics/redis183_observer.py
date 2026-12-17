"""Observe one synthetic Redis model case without retries or timeout changes."""
import asyncio,json,time
from pathlib import Path
import pytest
STATE={}
def pytest_runtest_setup(item):
 if item.originalname!='test_async_token_real_redis_integer_reference_large_policy':return
 from tests.test_async_fixed_rate_budget import ClockRedis
 original=ClockRedis.eval
 STATE.clear();STATE.update(nodeid=item.nodeid,records=[])
 async def observe(self,script,*args):
  row=dict(clock_ms=self.clock.ms,policy=list(args[2:4]));start=time.perf_counter()
  pool=self.client.connection_pool
  row['available_reader_loop_matches']=[getattr(getattr(c,'_reader',None),'_loop',None) is asyncio.get_running_loop() for c in pool._available_connections]
  try:
   reply=await original(self,script,*args);row.update(reply=reply,types=[type(x).__name__ for x in reply]);return reply
  except BaseException as error:
   row.update(error_type=type(error).__name__,message=str(error)[:250]);raise
  finally:
   row['elapsed_ms']=round((time.perf_counter()-start)*1000,3);STATE['records'].append(row);STATE['records']=STATE['records'][-5:]
 ClockRedis.eval=observe;STATE['restore']=(ClockRedis,original)
@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item,call):
 outcome=yield;report=outcome.get_result()
 if report.when!='call' or item.originalname!='test_async_token_real_redis_integer_reference_large_policy':return
 cls,original=STATE.pop('restore');cls.eval=original
 data=dict(nodeid=item.nodeid,outcome=report.outcome,records=STATE['records'])
 folder=Path('/tmp/redis183-diagnostic');folder.mkdir(exist_ok=True);name=item.nodeid.rsplit('[',1)[-1].rstrip(']');(folder/(name+'.json')).write_text(json.dumps(data,indent=2))
 report.sections.append(('Synthetic Redis observation',json.dumps(data)))
 print('REDIS183_DIAGNOSTIC '+json.dumps(data),flush=True)

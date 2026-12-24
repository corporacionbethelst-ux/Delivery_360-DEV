"""Compare two complete fifty-rider rehearsals against explicit local goals."""
import argparse
import math
from pathlib import Path
if __package__:
    from .capacity_review import review, integer, require
    from .report_io import read_report, write_report
else:
    from capacity_review import review, integer, require
    from report_io import read_report, write_report


def compare(baseline, candidate, baseline_image, candidate_image, minimum_duration, maximum_p95, maximum_regression):
    integer(maximum_regression,0,1000)
    before=review(baseline,baseline_image,minimum_duration,maximum_p95)
    after=review(candidate,candidate_image,minimum_duration,maximum_p95)
    for key in ['duration_seconds','interval_seconds','riders','endpoints','expected_rounds','expected_requests']:
        require(baseline['workload'][key]==candidate['workload'][key])
    def difference(endpoint,old,new):
        return dict(endpoint=endpoint,baseline_ms=old,candidate_ms=new,
                    difference_ms=new-old,change_percent=(100*(new-old)/old if old else 0 if new==0 else None),
                    within_local_regression_limit=new<=old*(1+maximum_regression/100))
    rows=[difference(endpoint,old,after['max_round_p95_ms'][endpoint]) for endpoint,old in before['max_round_p95_ms'].items()]
    rounds=[]
    for index,(old_round,new_round) in enumerate(zip(baseline['rounds'],candidate['rounds'])):
        comparisons=[]
        for endpoint in before['max_round_p95_ms']:
            def p95(row):
                values=sorted(sample['milliseconds'] for sample in row['samples'] if sample['endpoint']==endpoint)
                return values[math.ceil(len(values)*.95)-1]
            comparisons.append(difference(endpoint,p95(old_round),p95(new_round)))
        rounds.append(dict(index=index,endpoints=comparisons))
    return dict(schema=1,scope='local_capacity_comparison',baseline=before,candidate=after,
                maximum_regression_percent=maximum_regression,endpoints=rows,rounds=rounds,
                local_objectives_met=before['local_objectives_met'] and after['local_objectives_met'] and all(row['within_local_regression_limit'] for row in rows) and all(row['within_local_regression_limit'] for item in rounds for row in item['endpoints']),
                authenticity_verified=False,business_slo_verified=False,production_capacity_verified=False,changes_readiness=False)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ['baseline','candidate']:
        p.add_argument('--'+name,type=Path,required=True);p.add_argument('--'+name+'-image',required=True);p.add_argument('--'+name+'-sha256',required=True)
    p.add_argument('--minimum-duration-seconds',type=int,required=True);p.add_argument('--maximum-p95-ms',type=int,required=True);p.add_argument('--maximum-regression-percent',type=int,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    try:
        baseline,before=read_report(a.baseline,expected_digest=a.baseline_sha256);candidate,after=read_report(a.candidate,expected_digest=a.candidate_sha256)
        result=compare(baseline,candidate,a.baseline_image,a.candidate_image,a.minimum_duration_seconds,a.maximum_p95_ms,a.maximum_regression_percent)
        result['input_sha256']=dict(baseline=before,candidate=after);write_report(a.output,result)
    except (OSError,ValueError,KeyError,TypeError,OverflowError,RecursionError):
        raise SystemExit('Capacity comparison rejected; private evidence omitted. Use complete comparable reports and a new output.') from None
    if not result['local_objectives_met']:raise SystemExit('Local comparison goals not met; report preserved. Production remains unverified.')
    print('Comparable local rehearsals reviewed; production and business SLO remain unverified.')

if __name__=='__main__':main()

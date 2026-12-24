"""Compare two isolated restores of the same archived bytes, without production claims."""
import argparse
from pathlib import Path
if __package__:
    from .recovery_review import review
    from .capacity_review import integer, require
    from .report_io import read_report, write_report
else:
    from recovery_review import review
    from capacity_review import integer, require
    from report_io import read_report, write_report


def compare(baseline,candidate,baseline_images,candidate_images,backup_hashes,maximum_elapsed,maximum_regression):
    integer(maximum_regression,0,1000)
    before=review(baseline,*baseline_images,backup_hashes,maximum_elapsed)
    after=review(candidate,*candidate_images,backup_hashes,maximum_elapsed)
    for key in ['tables','rows','documents']:require(before[key]==after[key])
    old,new=before['elapsed_seconds'],after['elapsed_seconds']
    within=new<=old*(1+maximum_regression/100)
    return dict(schema=1,scope='local_recovery_comparison',baseline=before,candidate=after,
                maximum_regression_percent=maximum_regression,elapsed_difference_seconds=new-old,
                elapsed_change_percent=100*(new-old)/old,
                phase_difference_seconds={k:after['phases_seconds'][k]-v for k,v in before['phases_seconds'].items()},
                within_local_regression_limit=within,local_objectives_met=before['local_objective_met'] and after['local_objective_met'] and within,
                authenticity_verified=False,production_rto_verified=False,production_rpo_verified=False,changes_readiness=False)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ['baseline','candidate']:
        p.add_argument('--'+name,type=Path,required=True);p.add_argument('--'+name+'-sha256',required=True)
        p.add_argument('--'+name+'-api-image',required=True);p.add_argument('--'+name+'-web-image',required=True)
    p.add_argument('--database-sha256',required=True);p.add_argument('--uploads-sha256',required=True);p.add_argument('--maximum-elapsed-seconds',type=int,required=True);p.add_argument('--maximum-regression-percent',type=int,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    try:
        baseline,before=read_report(a.baseline,expected_digest=a.baseline_sha256);candidate,after=read_report(a.candidate,expected_digest=a.candidate_sha256)
        result=compare(baseline,candidate,(a.baseline_api_image,a.baseline_web_image),(a.candidate_api_image,a.candidate_web_image),{'database.dump':a.database_sha256,'uploads.tar.gz':a.uploads_sha256},a.maximum_elapsed_seconds,a.maximum_regression_percent)
        result['input_sha256']=dict(baseline=before,candidate=after);write_report(a.output,result)
    except (OSError,ValueError,KeyError,TypeError,OverflowError,RecursionError):raise SystemExit('Recovery comparison rejected; private payload omitted. Use restores of the same backup and a new output.') from None
    if not result['local_objectives_met']:raise SystemExit('Local recovery comparison goals not met; report preserved. Production remains unverified.')
    print('Same-backup restores compared; production RTO/RPO remain unverified.')

if __name__=='__main__':main()

"""Offline review of a completed isolated restore; never a production RTO/RPO certificate."""
import argparse
from datetime import datetime, timezone
from pathlib import Path
import re
if __package__:
    from .capacity_review import require, integer, finite
    from .report_io import read_report, write_report
    from .recovery_timing import objective_seconds
else:
    from capacity_review import require, integer, finite
    from report_io import read_report, write_report
    from recovery_timing import objective_seconds

CHECKS = frozenset('backup_hashes_and_archive_validated database_restored_after_final_postgres_start all_table_rows_and_migration_head_match all_document_bytes_modes_and_owners_match restored_api_database_redis_ready anonymous_orders_rejected restored_login_works restored_superadmin_identity restored_orders_read restored_zones_read restored_exact_settings_read restored_order_creation_receipt_matches_backup_without_post restored_zone_deletion_receipt_matches_backup_without_mutation anonymous_document_rejected authenticated_document_matches_backup api_reads_preserve_operational_financial_history'.split())
FRONTEND = frozenset('anonymous_restored_manager_requires_login restored_frontend_assets_and_login_loaded real_superadmin_browser_login_on_copy restored_order_visible_desktop browser_order_identity_matches_backup restored_order_controls_unclipped_at_five_viewports restored_zone_visible_desktop restored_browser_session_survives_reload restored_order_visible_mobile restored_zone_visible_mobile restored_pages_fit_mobile_viewport all_requests_bound_to_restored_endpoints no_unapproved_mutation_or_browser_error'.split()) | frozenset(prefix+role for role in ['SUPERADMIN','GERENTE','OPERADOR','REPARTIDOR','AUDITOR','CLIENTE'] for prefix in ['restored_verified_identity_','restored_payout_read_boundary_','restored_cookie_independent_ui_boundary_'])


def named_checks(values, required):
    require(type(values) is list and all(type(v) is str for v in values))
    require(len(values)==len(set(values)) and required<=set(values))


def utc(value):
    require(type(value) is str)
    stamp=datetime.fromisoformat(value.replace('Z','+00:00'))
    require(stamp.tzinfo is not None and stamp.utcoffset()==timezone.utc.utcoffset(stamp))
    return stamp


def review(data, api_image, web_image, backup_hashes, maximum_elapsed):
    objective_seconds(maximum_elapsed)
    require(type(data) is dict and type(data.get('version')) is int and data['version']==1)
    require(data.get('mode')=='isolated_container' and data.get('errors')==[] and data.get('production_readiness') is False)
    for key in ['no_source_writes','no_seed_or_migration','frontend_verified','containers_stopped','volumes_retained']:require(data.get(key) is True)
    for key in ['run_id','backup_id']:require(type(data.get(key)) is str and re.fullmatch(r'[a-f0-9]{12}',data[key]))
    for expected,key in [(api_image,'api_image_id'),(web_image,'web_image_id')]:
        require(type(expected) is str and re.fullmatch(r'sha256:[a-f0-9]{64}',expected) and data.get(key)==expected)
    require(type(backup_hashes) is dict and set(backup_hashes)=={'database.dump','uploads.tar.gz'})
    require(all(type(v) is str and re.fullmatch(r'[a-f0-9]{64}',v) for v in backup_hashes.values()) and data.get('backup_sha256')==backup_hashes)
    integer(data['tables'],1,100000);integer(data['rows'],0,1000000000);integer(data['documents'],0,100000000)
    named_checks(data['checks'],CHECKS);named_checks(data['frontend_checks'],FRONTEND)
    timing=data['rehearsal_timing'];require(type(timing) is dict and type(timing.get('schema')) is int and timing['schema']==1 and timing['scope']=='local_isolated_restore')
    for key in ['production_rto_verified','production_rpo_verified','changes_readiness']:require(timing.get(key) is False)
    elapsed=finite(timing['elapsed_seconds']);require(elapsed>0)
    phases=timing['phases_seconds'];require(type(phases) is dict and set(phases)=={'preflight','restore_and_verification','shutdown'})
    require(abs(sum(finite(v) for v in phases.values())-elapsed)<=0.000004)
    start,end=utc(timing['started_at_utc']),utc(timing['completed_at_utc']);require(end>=start and abs((end-start).total_seconds()-elapsed)<=1)
    original=timing['objective_seconds'];met=timing['objective_met']
    if original is None:require(met is None)
    else:
        objective_seconds(original);require(type(met) is bool)
        if abs(elapsed-original)>0.000001:require(met==(elapsed<original))
    boundary=abs(elapsed-maximum_elapsed)<=0.000001
    return dict(schema=1,scope='local_recovery_objective_review',api_image_id=api_image,web_image_id=web_image,
                backup_sha256=dict(backup_hashes),tables=data['tables'],rows=data['rows'],documents=data['documents'],
                elapsed_seconds=elapsed,phases_seconds=dict(phases),maximum_elapsed_seconds=maximum_elapsed,
                rounding_boundary=boundary,local_objective_met=elapsed<maximum_elapsed and not boundary,
                authenticity_verified=False,production_rto_verified=False,production_rpo_verified=False,changes_readiness=False)


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('report',type=Path);p.add_argument('--expected-report-sha256',required=True);p.add_argument('--expected-api-image',required=True);p.add_argument('--expected-web-image',required=True);p.add_argument('--database-sha256',required=True);p.add_argument('--uploads-sha256',required=True);p.add_argument('--maximum-elapsed-seconds',type=int,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    try:
        data,digest=read_report(a.report,expected_digest=a.expected_report_sha256)
        result=review(data,a.expected_api_image,a.expected_web_image,{'database.dump':a.database_sha256,'uploads.tar.gz':a.uploads_sha256},a.maximum_elapsed_seconds)
        result['input_sha256']=digest;write_report(a.output,result)
    except (OSError,ValueError,KeyError,TypeError,OverflowError,RecursionError):raise SystemExit('Recovery review rejected; private payload omitted. Use complete evidence and a new output.') from None
    if not result['local_objective_met']:raise SystemExit('Local recovery goal not met or rounding boundary uncertain; review preserved. Production remains unverified.')
    print('Local restore evidence reviewed; production RTO/RPO remain unverified.')

if __name__=='__main__':main()

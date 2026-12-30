import { PHASE_TWO_STEPS,isPhaseTwoCase,phaseTwoAcceptance } from "@/lib/phase-two-acceptance";
import { initialResults,makeReport,catalog } from "@/lib/local-acceptance";

it("binds exactly five financial cases to the existing acceptance criterion",()=>{
  expect(PHASE_TWO_STEPS.map(s=>s.id)).toEqual(catalog.cases.filter(c=>c.criterion==="finance.acceptance").map(c=>c.id));
  expect(isPhaseTwoCase("fin.bcv")).toBe(true);expect(isPhaseTwoCase("op.deliver")).toBe(false);
  const plan=phaseTwoAcceptance(initialResults());
  expect(plan).toMatchObject({total:5,fullRoundTotal:15,valid:true,next:"fin.bcv",readyForResponsibleReview:false,counts:{not_run:5,passed:0,failed:0,blocked:0}});
});
it("counts the original rows without changing hidden operation/interface results",()=>{
  const rows=initialResults().map(row=>({...row,status:row.id==="op.create"?"failed" as const:row.id==="fin.bcv"?"passed" as const:row.status,note:row.id==="op.create"?"Controlled issue":row.note}));
  const before=JSON.stringify(rows),plan=phaseTwoAcceptance(rows);
  expect(plan.counts.passed).toBe(1);expect(plan.next).toBe("fin.cash");expect(JSON.stringify(rows)).toBe(before);
});
it.each(["missing","duplicate","invalid"] as const)("does not count a %s case as a valid declared pass",mode=>{
  const rows=initialResults().map(row=>({...row,status:"passed" as const}));
  const altered=mode==="missing"?rows.filter(row=>row.id!=="fin.bcv"):mode==="duplicate"?[...rows,{...rows.find(row=>row.id==="fin.bcv")!}]:rows.map(row=>row.id==="fin.bcv"?{...row,status:"unknown" as never}:row);
  const plan=phaseTwoAcceptance(altered);
  expect(plan.valid).toBe(false);expect(plan.counts.passed).toBe(4);expect(plan.next).toBe("fin.bcv");expect(plan.readyForResponsibleReview).toBe(false);
});
it("keeps a five-case declaration partial and cannot change verified readiness",()=>{
  const rows=initialResults().map(row=>({...row,status:isPhaseTwoCase(row.id)?"passed" as const:row.status}));
  expect(phaseTwoAcceptance(rows).readyForResponsibleReview).toBe(true);
  const report=makeReport({revision:"a".repeat(40),device:"Linux",browser:"Chrome",operator_id:"11111111-1111-4111-8111-111111111111",operator_role:"GERENTE",started_at:"2026-12-30T17:00:00.000Z"},rows);
  expect(report.counts).toEqual({not_run:10,passed:5,failed:0,blocked:0});
  expect(report.acceptance_verified).toBe(false);expect(report.changes_readiness).toBe(false);expect(report.ready_for_review).toBe(false);
  expect(report.baseline).toEqual({verified:23,total:35});
});

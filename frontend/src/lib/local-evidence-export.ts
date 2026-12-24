import type { AcceptanceMatrix } from '@/lib/acceptance-matrix';
import { serializeCSV } from '@/lib/csv-export';

export function acceptanceSummary(matrix: AcceptanceMatrix) {
  return {schema:'delivery360.acceptance-summary',version:1,declared_revision:matrix.revision,
    report_count:matrix.report_count,declared_operator_count:matrix.declared_operator_count,
    baseline:{...matrix.baseline},authenticity_verified:false,acceptance_verified:false,changes_readiness:false,
    identities_included:false,notes_included:false,device_metadata_included:false,
    criteria:matrix.criteria.map(c=>({id:c.id,case_count:c.case_count,ready_for_responsible_review:c.ready_for_responsible_review})),
    cases:matrix.cases.map(c=>({id:c.id,criterion:c.criterion,counts:{...c.counts},state:c.state,conflicting_declarations:c.conflicting_declarations})),
  };
}
export function acceptanceSummaryCSV(matrix: AcceptanceMatrix) {
  return serializeCSV(matrix.cases.map(c=>({revision_declarada:matrix.revision,informes:matrix.report_count,caso:c.id,criterio:c.criterion,
    estado_declarado:c.state,conformes:c.counts.passed,fallos:c.counts.failed,bloqueos:c.counts.blocked,sin_ejecutar:c.counts.not_run,
    contradiccion:c.conflicting_declarations,aceptacion_verificada:false,cambia_avance:false})));
}

/** Guard both Blob creation and the actual click; release resources even if the second guard fails. */
export function downloadLocalEvidence(content:string,type:string,name:string,guard:()=>void) {
  guard();
  const url=URL.createObjectURL(new Blob([content],{type}));let link:HTMLAnchorElement|undefined;
  try {
    link=document.createElement('a');link.href=url;link.download=name.replace(/[\\/:*?"<>|\u0000-\u001f]/g,'_');
    link.style.visibility='hidden';document.body.appendChild(link);guard();link.click();
  } finally {link?.remove();setTimeout(()=>URL.revokeObjectURL(url),1000);}
}

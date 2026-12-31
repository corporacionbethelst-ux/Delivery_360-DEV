"use client";
import Link from 'next/link';
import { ClipboardList } from 'lucide-react';
import { ManagerPageBoundary } from '@/components/layout/ManagerPageBoundary';
import { OperationsHeader, operationStyles } from '@/components/operations/OperationsUI';
import { AcceptanceMatrixReview } from '@/components/acceptance/AcceptanceMatrixReview';
import { OperationalReportReview } from '@/components/acceptance/OperationalReportReview';
import { CapacityEvidenceReview } from '@/components/acceptance/CapacityEvidenceReview';
import { AcceptanceRetestReview } from '@/components/acceptance/AcceptanceRetestReview';
import { baseline } from '@/lib/local-acceptance';

export default function LocalReviewPage(){return <ManagerPageBoundary scope="local-evidence-review" requireActive><main className={operationStyles.page}>
  <OperationsHeader icon={ClipboardList} eyebrow="Preparación para producción" title="Revisión de evidencias locales" description="Reúne declaraciones de los responsables y conserva visibles sus diferencias para preparar la revisión." />
  <p className="rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-950">Preparación verificada: {baseline.verified}/{baseline.total} ({Math.round(baseline.verified / baseline.total * 100)}%). Los archivos declarados no acreditan autenticidad, aceptación ni condiciones productivas. Cambiar de sesión o salir retira esta revisión.</p>
  <Link href="/manager/admin/acceptance" className={operationStyles.link}>Registrar o retomar una ronda de aceptación</Link>
  <AcceptanceMatrixReview />
  <AcceptanceRetestReview />
  <OperationalReportReview />
  <CapacityEvidenceReview />
</main></ManagerPageBoundary>;}

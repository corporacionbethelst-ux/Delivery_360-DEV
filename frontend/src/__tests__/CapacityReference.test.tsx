import { act, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { CapacityReference } from '@/components/acceptance/CapacityReference';
import { toast } from '@/lib/feedback';

jest.mock('@/lib/feedback', () => ({ toast: { info: jest.fn() } }));
let captured: Blob;
beforeEach(() => {
  jest.clearAllMocks();
  URL.createObjectURL = jest.fn(blob => { captured = blob as Blob; return 'blob:capacity-plan'; });
  URL.revokeObjectURL = jest.fn();
  jest.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {});
});
afterEach(() => { jest.restoreAllMocks(); jest.useRealTimers(); });
const open = () => fireEvent.click(screen.getByRole('button', { name: 'Preparar prueba de capacidad' }));

it('shows the combined load beside the limited read reference without claiming production capacity', () => {
  render(<CapacityReference />);
  expect(screen.getByRole('region', { name: 'Carga combinada acordada' })).toHaveTextContent('15 órdenes · 1 por minuto');
  expect(screen.getByRole('region', { name: 'Carga combinada acordada' })).toHaveTextContent('30 tareas SLA · 1 worker real');
  expect(screen.getByRole('complementary')).toHaveTextContent('esa referencia no incluye órdenes completas');
  expect(screen.getByRole('complementary')).toHaveTextContent('servidor definitivo');
});
it('opens a structured plan without requesting identities or changing declarations', () => {
  render(<CapacityReference />); open();
  const dialog = screen.getByRole('dialog', { name: 'Plan de capacidad acordado' });
  expect(dialog).toHaveTextContent('Operación'); expect(dialog).toHaveTextContent('Administración e infraestructura');
  expect(dialog).toHaveTextContent('no incluye cuentas, observaciones');
  expect(dialog.querySelector('input')).toBeNull(); expect(URL.createObjectURL).not.toHaveBeenCalled();
});
it('downloads static Markdown and retires its temporary anchor and object URL', () => {
  render(<CapacityReference />); open(); jest.useFakeTimers();
  fireEvent.click(screen.getByRole('button', { name: 'Descargar plan de capacidad' }));
  expect(captured.type).toBe('text/markdown;charset=utf-8');
  expect(toast.info).toHaveBeenCalledWith(expect.stringContaining('no contiene resultados'));
  expect(document.querySelector('a[download]')).toBeNull();
  act(() => { jest.advanceTimersByTime(1000); }); expect(URL.revokeObjectURL).toHaveBeenCalledWith('blob:capacity-plan');
});
it('shows a centered error without exposing browser exception details and frees a failed download URL', () => {
  render(<CapacityReference />); open(); jest.useFakeTimers();
  jest.mocked(HTMLAnchorElement.prototype.click).mockImplementationOnce(() => { throw Error('PRIVATE-BROWSER-ERROR'); });
  fireEvent.click(screen.getByRole('button', { name: 'Descargar plan de capacidad' }));
  const dialog = screen.getByRole('dialog', { name: 'No se pudo descargar el plan' });
  expect(dialog).not.toHaveTextContent('PRIVATE-BROWSER-ERROR'); expect(dialog).toHaveTextContent('resultados de la ronda se conservan');
  expect(document.querySelector('a[download]')).toBeNull();
  act(() => { jest.advanceTimersByTime(1000); }); expect(URL.revokeObjectURL).toHaveBeenCalledWith('blob:capacity-plan');
});
it('returns keyboard focus to the plan trigger on Escape', async () => {
  render(<CapacityReference />); const trigger = screen.getByRole('button', { name: 'Preparar prueba de capacidad' }); open();
  fireEvent.keyDown(screen.getByRole('dialog'), { key: 'Escape' });
  await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
  await waitFor(() => expect(trigger).toHaveFocus());
});

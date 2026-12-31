import { act, fireEvent, render, screen } from '@testing-library/react';
import Page from '@/app/(dashboard)/manager/admin/acceptance/page';
import { clearStoredTokens, storeTokens } from '@/lib/auth-session';
import { catalog } from '@/lib/local-acceptance';
import { toast } from '@/lib/feedback';
import { NAVIGATION_CONFIG } from '@/config/navigation.config';
const owner = '11111111-1111-4111-8111-111111111111';
let mockAuth = { isAuthenticated: true, user: { is_active: true, id: owner, role: 'SUPERADMIN' } };
const mockReplace = jest.fn();
jest.mock('@/stores/authStore', () => ({ useAuthStore: Object.assign((selector?: (s: typeof mockAuth) => unknown) => selector ? selector(mockAuth) : mockAuth, { getState: () => mockAuth }) }));
jest.mock('next/navigation', () => ({ useRouter: () => ({ replace: mockReplace }) }));
jest.mock('@/lib/feedback', () => ({ toast: { info: jest.fn() } }));
let downloaded: Blob | undefined;
const click = (name: string) => act(() => { fireEvent.click(screen.getByRole('button', { name })); });
function start() {
  fireEvent.change(screen.getByLabelText('Revisión Git (40 caracteres)'), { target: { value: 'a'.repeat(40) } });
  fireEvent.change(screen.getByLabelText('Dispositivo'), { target: { value: 'Linux' } });
  fireEvent.change(screen.getByLabelText('Navegador'), { target: { value: 'Chrome' } }); click('Iniciar ronda');
}
beforeEach(() => {
  jest.clearAllMocks(); clearStoredTokens(); storeTokens({ access_token: 'acceptance212', refresh_token: 'r212' });
  mockAuth = { isAuthenticated: true, user: { is_active: true, id: owner, role: 'SUPERADMIN' } }; downloaded = undefined;
  URL.createObjectURL = jest.fn(b => { downloaded = b as Blob; return 'blob:local'; }); URL.revokeObjectURL = jest.fn();
  jest.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {});
});
afterEach(() => { clearStoredTokens(); jest.restoreAllMocks(); });
it.each(['SUPERADMIN', 'GERENTE'])('%s has fifteen disabled cases until context is locked', role => {
  mockAuth.user.role = role; render(<Page />); expect(screen.getAllByRole('combobox')).toHaveLength(15);
  screen.getAllByRole('combobox').forEach(e => expect(e).toBeDisabled()); start();
  screen.getAllByRole('combobox').forEach(e => expect(e).not.toBeDisabled()); expect(screen.getByLabelText('Dispositivo')).toBeDisabled();
});
it('exposes a separate navigation entry without broadening Administration', () => {
  expect(NAVIGATION_CONFIG.find(n => n.href === '/manager/admin/acceptance')?.roles).toEqual(['SUPERADMIN', 'GERENTE']);
  expect(NAVIGATION_CONFIG.find(n => n.href === '/manager/admin')?.roles).toEqual(['SUPERADMIN']);
});
it.each(['OPERADOR', 'REPARTIDOR', 'CLIENTE', 'AUDITOR'])('blocks %s', role => {
  mockAuth.user.role = role; render(<Page />); expect(screen.queryByText('Identificar la prueba')).not.toBeInTheDocument(); expect(mockReplace).toHaveBeenCalledWith('/login');
});
it('shows invalid metadata in a central modal', () => {
  render(<Page />); click('Iniciar ronda'); expect(screen.getByRole('dialog', { name: 'Revisa la ronda' })).toHaveTextContent('40 caracteres'); expect(toast.info).not.toHaveBeenCalled();
});
it('downloads a partial declaration without changing baseline or business data', () => {
  render(<Page />); start(); click('Descargar informe JSON'); expect(URL.createObjectURL).toHaveBeenCalledTimes(1); expect(downloaded).toBeInstanceOf(Blob);
  expect(screen.getByLabelText('Avance verificado')).toHaveTextContent('66%'); expect(screen.getByTestId('declared-count')).toHaveTextContent('0/15');
});
it('distinguishes the shared route from the private declaration when both are downloaded', () => {
  render(<Page />); start(); click('Descargar informe JSON');
  expect(downloaded?.type).toBe('application/json');
  const first = jest.mocked(toast.info).mock.calls.at(-1)?.[0];
  click('Descargar recorrido de aceptación');
  expect(downloaded?.type).toBe('text/markdown;charset=utf-8');
  expect(URL.createObjectURL).toHaveBeenCalledTimes(2);
  const second = jest.mocked(toast.info).mock.calls.at(-1)?.[0];
  expect(first).not.toBe(second);
  expect(second).toContain('sin observaciones ni cuentas');
  expect(screen.getByTestId('declared-count')).toHaveTextContent('0/15');
});
it('requires failed observations before download and permits correction', () => {
  render(<Page />); start(); fireEvent.change(screen.getAllByRole('combobox')[0], { target: { value: 'failed' } }); click('Descargar informe JSON');
  expect(URL.createObjectURL).not.toHaveBeenCalled(); expect(screen.getByRole('dialog')).toHaveTextContent('observaciones'); click('Entendido');
  fireEvent.change(screen.getByLabelText('Observación: ' + catalog.cases[0].title), { target: { value: 'Revisar un fallo visible' } }); click('Descargar informe JSON'); expect(URL.createObjectURL).toHaveBeenCalledTimes(1);
});
it('preserves the draft when reset is cancelled and clears it only after confirmation', () => {
  render(<Page />); start(); fireEvent.change(screen.getAllByRole('combobox')[0], { target: { value: 'passed' } }); click('Preparar otra ronda'); click('Conservar ronda');
  expect(screen.getByTestId('declared-count')).toHaveTextContent('1/15'); click('Preparar otra ronda'); click('Retirar borrador y continuar');
  expect(screen.getByTestId('declared-count')).toHaveTextContent('0/15'); expect(screen.getByLabelText('Dispositivo')).toHaveValue(''); expect(screen.getAllByRole('combobox')[0]).toBeDisabled();
});
it.each(['actor', 'role', 'logout'])('refuses an old download control after %s', change => {
  render(<Page />); start(); const button = screen.getByRole('button', { name: 'Descargar informe JSON' });
  if (change === 'actor') mockAuth = { ...mockAuth, user: { ...mockAuth.user, id: '22222222-2222-4222-8222-222222222222' } };
  if (change === 'role') mockAuth = { ...mockAuth, user: { ...mockAuth.user, role: 'OPERADOR' } };
  if (change === 'logout') mockAuth = { ...mockAuth, isAuthenticated: false };
  act(() => { fireEvent.click(button); }); expect(URL.createObjectURL).not.toHaveBeenCalled();
});
it('retires the private round when credential generation changes', () => {
  render(<Page />); start(); act(() => storeTokens({ access_token: 'rotated212', refresh_token: 'r212b' }));
  expect(screen.queryByRole('button', { name: 'Descargar informe JSON' })).not.toBeInTheDocument(); expect(screen.getByLabelText('Dispositivo')).toHaveValue('');
});
it.each(['storage', 'focus'])('observes credentials changed outside the current document on %s', event => {
  render(<Page />); start();
  act(() => {
    localStorage.setItem('access_token', 'external212');
    window.dispatchEvent(event === 'storage' ? new StorageEvent('storage', { key: 'access_token', storageArea: localStorage }) : new Event('focus'));
  });
  expect(screen.queryByRole('button', { name: 'Descargar informe JSON' })).not.toBeInTheDocument(); expect(screen.getByLabelText('Dispositivo')).toHaveValue('');
});
it('refuses export if the click itself first discovers changed browser credentials', () => {
  render(<Page />); start(); const button = screen.getByRole('button', { name: 'Descargar informe JSON' });
  localStorage.setItem('access_token', 'not-yet-observed212');
  act(() => { fireEvent.click(button); }); expect(URL.createObjectURL).not.toHaveBeenCalled();
});
it('handles failed file generation in a central modal', () => {
  render(<Page />); start(); jest.mocked(URL.createObjectURL).mockImplementationOnce(() => { throw Error('No se pudo generar el archivo.'); });
  click('Descargar informe JSON'); expect(screen.getByRole('dialog')).toHaveTextContent('No se pudo descargar el informe.'); expect(screen.getByRole('dialog')).not.toHaveTextContent('No se pudo generar el archivo.');
});

it('guide restores the full case list from a filter and focuses the requested article without editing declarations', () => {
  render(<Page />); start();
  fireEvent.change(screen.getByLabelText('Resultado: Crear una orden USD'), { target: { value: 'failed' } });
  fireEvent.change(screen.getByLabelText('Observación: Crear una orden USD'), { target: { value: 'Incidencia local' } });
  click('Fallos y bloqueos'); expect(screen.getAllByRole('combobox')).toHaveLength(1);
  click('Revisar caso: Devolución con tasa original');
  expect(screen.getAllByRole('combobox')).toHaveLength(15);
  expect(document.activeElement).toBe(document.getElementById('acceptance-case-fin.refund'));
  expect(screen.getByLabelText('Resultado: Crear una orden USD')).toHaveValue('failed');
  expect(screen.getByLabelText('Observación: Crear una orden USD')).toHaveValue('Incidencia local');
  expect(screen.getByTestId('declared-count')).toHaveTextContent('0/15');
  expect(screen.getByLabelText('Avance verificado')).toHaveTextContent('66%');
});
it('guide derives priority declarations from the same round and clears them on an explicit reset', () => {
  render(<Page />); start();
  fireEvent.change(screen.getByLabelText('Resultado: Referencia BCV y cotización'), { target: { value: 'passed' } });
  expect(screen.getByTestId('functional-declared-count')).toHaveTextContent('1/8');
  click('Preparar otra ronda'); click('Conservar ronda'); expect(screen.getByTestId('functional-declared-count')).toHaveTextContent('1/8');
  click('Preparar otra ronda'); click('Retirar borrador y continuar');
  expect(screen.getByTestId('functional-declared-count')).toHaveTextContent('0/8');
  expect(screen.getByTestId('declared-count')).toHaveTextContent('0/15');
});

it.each(['storage', 'focus', 'visibility'])('withdraws the private round through the existing session-expired event after missing access (%s)', event => {
  render(<Page />); start(); const expired = jest.fn();
  const logout = () => { expired(); mockAuth = { ...mockAuth, isAuthenticated: false }; };
  window.addEventListener('delivery360-session-expired', logout);
  try {
    act(() => {
      localStorage.removeItem('access_token'); localStorage.removeItem('refresh_token');
      if (event === 'storage') window.dispatchEvent(new StorageEvent('storage', { key: 'access_token', newValue: null }));
      else if (event === 'focus') window.dispatchEvent(new Event('focus'));
      else document.dispatchEvent(new Event('visibilitychange'));
    });
    expect(expired).toHaveBeenCalledTimes(1);
    expect(screen.queryByRole('region', { name: 'Guía de validación funcional' })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Descargar informe JSON' })).not.toBeInTheDocument();
    expect(mockReplace).toHaveBeenCalledWith('/login');
  } finally { window.removeEventListener('delivery360-session-expired', logout); }
});

it('retires an open OTP help portal with the private round on credential withdrawal', () => {
  render(<Page />); start(); click('¿Dónde recibo el OTP de prueba?');
  expect(screen.getByRole('dialog', { name: 'Recibir el OTP autorizado' })).toBeVisible();
  const logout = () => { mockAuth = { ...mockAuth, isAuthenticated: false }; };
  window.addEventListener('delivery360-session-expired', logout);
  try {
    act(() => { localStorage.removeItem('access_token'); localStorage.removeItem('refresh_token'); window.dispatchEvent(new StorageEvent('storage', { key: 'access_token' })); });
    expect(screen.queryByRole('dialog', { name: 'Recibir el OTP autorizado' })).not.toBeInTheDocument();
    expect(screen.queryByRole('region', { name: 'Guía de validación funcional' })).not.toBeInTheDocument();
    expect(URL.createObjectURL).not.toHaveBeenCalled(); expect(mockReplace).toHaveBeenCalledWith('/login');
  } finally { window.removeEventListener('delivery360-session-expired', logout); }
});

it('retires an open capacity plan portal when the current credentials are withdrawn', () => {
  render(<Page />); start(); click('Preparar prueba de capacidad');
  expect(screen.getByRole('dialog', { name: 'Plan de capacidad acordado' })).toBeVisible();
  const logout = () => { mockAuth = { ...mockAuth, isAuthenticated: false }; };
  window.addEventListener('delivery360-session-expired', logout);
  try {
    act(() => { localStorage.removeItem('access_token'); localStorage.removeItem('refresh_token'); window.dispatchEvent(new StorageEvent('storage', { key: 'access_token' })); });
    expect(screen.queryByRole('dialog', { name: 'Plan de capacidad acordado' })).not.toBeInTheDocument();
    expect(URL.createObjectURL).not.toHaveBeenCalled(); expect(mockReplace).toHaveBeenCalledWith('/login');
  } finally { window.removeEventListener('delivery360-session-expired', logout); }
});

async function phaseOneDownloadedReport() {
  const text = await new Promise<string>((resolve, reject) => {
    const reader = new FileReader(); reader.onload = () => resolve(String(reader.result)); reader.onerror = () => reject(Error("read failed"));
    reader.readAsText(downloaded!);
  });
  return JSON.parse(text);
}
it("focuses phase 1 without discarding hidden financial results or narrowing the complete report", async () => {
  render(<Page/>); start();
  fireEvent.change(screen.getByLabelText("Resultado: Referencia BCV y cotización"), { target: { value: "passed" } });
  fireEvent.change(screen.getByLabelText("Resultado: Crear una orden USD"), { target: { value: "failed" } });
  fireEvent.change(screen.getByLabelText("Observación: Crear una orden USD"), { target: { value: "Controlled incident" } });
  click("Trabajar fase 1 · 10 casos");
  expect(screen.getAllByRole("combobox")).toHaveLength(10);
  expect(screen.queryByLabelText("Resultado: Referencia BCV y cotización")).not.toBeInTheDocument();
  expect(screen.queryByRole("region", { name: "Guía de validación funcional" })).not.toBeInTheDocument();
  expect(screen.getByTestId("phase-one-declared-count")).toHaveTextContent("0/10");
  click("Fallos y bloqueos"); expect(screen.getAllByRole("combobox")).toHaveLength(1);
  click("Revisar siguiente de fase 1");
  expect(document.activeElement).toBe(document.getElementById("acceptance-case-op.create"));
  expect(screen.getAllByRole("combobox")).toHaveLength(10);
  expect(screen.getByLabelText("Observación: Crear una orden USD")).toHaveValue("Controlled incident");
  click("Descargar informe JSON");
  const report = await phaseOneDownloadedReport();
  expect(report.results).toHaveLength(15); expect(report.counts).toEqual({ not_run: 13, passed: 1, failed: 1, blocked: 0 });
  expect(report.acceptance_verified).toBe(false); expect(report.changes_readiness).toBe(false);
  click("Ver ronda completa · 15 casos");
  expect(screen.getAllByRole("combobox")).toHaveLength(15);
  expect(screen.getByLabelText("Resultado: Referencia BCV y cotización")).toHaveValue("passed");
  expect(screen.getByLabelText("Resultado: Crear una orden USD")).toHaveValue("failed");
  expect(screen.getByTestId("declared-count")).toHaveTextContent("1/15");
});
it("retains the 66 percent baseline and partial-report status after ten declared phase passes", async () => {
  render(<Page/>); start(); click("Trabajar fase 1 · 10 casos");
  screen.getAllByRole("combobox").forEach(input => fireEvent.change(input, { target: { value: "passed" } }));
  expect(screen.getByTestId("phase-one-declared-count")).toHaveTextContent("10/10");
  expect(screen.getByTestId("declared-count")).toHaveTextContent("10/15");
  expect(screen.getByLabelText("Avance verificado")).toHaveTextContent("66%");
  click("Descargar informe JSON");
  const report = await phaseOneDownloadedReport();
  expect(report.counts).toEqual({ not_run: 5, passed: 10, failed: 0, blocked: 0 });
  expect(report.acceptance_verified).toBe(false); expect(report.changes_readiness).toBe(false); expect(report.ready_for_review).toBe(false);
  expect(report.baseline).toEqual({ verified: 23, total: 35 });
});
it("shows the actual pending count and keeps scope changes distinct from accepting criteria", () => {
  render(<Page/>);
  expect(screen.getByLabelText("Todos los pendientes")).toHaveTextContent(`${catalog.pending.length} criterios pendientes`);
  click("Trabajar fase 1 · 10 casos");
  expect(screen.getAllByRole("combobox")).toHaveLength(10);
  screen.getAllByRole("combobox").forEach(input => expect(input).toBeDisabled());
  expect(screen.getByTestId("declared-count")).toHaveTextContent("0/15");
  expect(screen.getByTestId("phase-one-declared-count")).toHaveTextContent("0/10");
});
it("conserves focused results when a reset is cancelled and restores the complete blank round only after confirmation", () => {
  render(<Page/>); start(); click("Trabajar fase 1 · 10 casos");
  fireEvent.change(screen.getByLabelText("Resultado: Crear una orden USD"), { target: { value: "passed" } });
  click("Preparar otra ronda"); click("Conservar ronda");
  expect(screen.getAllByRole("combobox")).toHaveLength(10);
  expect(screen.getByTestId("phase-one-declared-count")).toHaveTextContent("1/10");
  click("Preparar otra ronda"); click("Retirar borrador y continuar");
  expect(screen.getAllByRole("combobox")).toHaveLength(15);
  expect(screen.getByTestId("phase-one-declared-count")).toHaveTextContent("0/10");
});
it.each(["actor", "role", "logout"])("refuses a captured phase navigation control after %s", change => {
  render(<Page/>); start();
  const button = screen.getByRole("button", { name: "Trabajar fase 1 · 10 casos" });
  if (change === "actor") mockAuth = { ...mockAuth, user: { ...mockAuth.user, id: "22222222-2222-4222-8222-222222222222" } };
  if (change === "role") mockAuth = { ...mockAuth, user: { ...mockAuth.user, role: "OPERADOR" } };
  if (change === "logout") mockAuth = { ...mockAuth, isAuthenticated: false };
  act(() => fireEvent.click(button));
  expect(screen.getByRole("dialog", { name: "Revisa la ronda" })).toHaveTextContent("La sesión cambió");
  expect(document.querySelectorAll("[data-case]")).toHaveLength(15);
  expect(screen.getByTestId("phase-one-declared-count")).toHaveTextContent("0/10");
  expect(URL.createObjectURL).not.toHaveBeenCalled();
});
it("retires phase declarations along with the private round when raw credentials change", () => {
  render(<Page/>); start(); click("Trabajar fase 1 · 10 casos");
  fireEvent.change(screen.getByLabelText("Resultado: Crear una orden USD"), { target: { value: "passed" } });
  act(() => storeTokens({ access_token: "phase1-new", refresh_token: "phase1-new-refresh" }));
  expect(screen.getByTestId("phase-one-declared-count")).toHaveTextContent("0/10");
  expect(screen.queryByRole("button", { name: "Descargar informe JSON" })).not.toBeInTheDocument();
  expect(screen.getByLabelText("Dispositivo")).toHaveValue("");
});

it("focuses phase 2 while preserving hidden operation results and complete partial exports", async()=>{
  render(<Page/>);start();
  fireEvent.change(screen.getByLabelText("Resultado: Crear una orden USD"),{target:{value:"failed"}});
  fireEvent.change(screen.getByLabelText("Observación: Crear una orden USD"),{target:{value:"Controlled operation issue"}});
  fireEvent.change(screen.getByLabelText("Resultado: Referencia BCV y cotización"),{target:{value:"passed"}});
  click("Trabajar fase 2 · 5 casos");
  expect(screen.getAllByRole("combobox")).toHaveLength(5);
  expect(screen.queryByLabelText("Resultado: Crear una orden USD")).not.toBeInTheDocument();
  expect(screen.getByTestId("phase-two-declared-count")).toHaveTextContent("1/5");
  click("Revisar siguiente de fase 2");
  expect(document.activeElement).toBe(document.getElementById("acceptance-case-fin.cash"));
  click("Descargar informe JSON");
  const report=await phaseOneDownloadedReport();
  expect(report.results).toHaveLength(15);
  expect(report.results.find((row:any)=>row.id==="op.create")).toMatchObject({status:"failed",note:"Controlled operation issue"});
  expect(report.counts).toEqual({not_run:13,passed:1,failed:1,blocked:0});
  expect(report.acceptance_verified).toBe(false);expect(report.changes_readiness).toBe(false);
  click("Trabajar fase 1 · 10 casos");
  expect(screen.getAllByRole("combobox")).toHaveLength(10);
  expect(screen.getByLabelText("Observación: Crear una orden USD")).toHaveValue("Controlled operation issue");
  click("Volver a los 15 casos");
  expect(screen.getAllByRole("combobox")).toHaveLength(15);
  expect(screen.getByLabelText("Resultado: Referencia BCV y cotización")).toHaveValue("passed");
});
it("does not close finance.acceptance after five local passes",async()=>{
  render(<Page/>);start();click("Trabajar fase 2 · 5 casos");
  screen.getAllByRole("combobox").forEach(input=>fireEvent.change(input,{target:{value:"passed"}}));
  expect(screen.getByTestId("phase-two-declared-count")).toHaveTextContent("5/5");
  expect(screen.getByLabelText("Avance verificado")).toHaveTextContent("66%");
  click("Descargar informe JSON");const report=await phaseOneDownloadedReport();
  expect(report.counts).toEqual({not_run:10,passed:5,failed:0,blocked:0});
  expect(report.acceptance_verified).toBe(false);expect(report.ready_for_review).toBe(false);expect(report.changes_readiness).toBe(false);
});
it.each(["actor","role","logout"])("refuses retained phase 2 navigation after %s before rerender",change=>{
  render(<Page/>);start();
  const button=screen.getByRole("button",{name:"Trabajar fase 2 · 5 casos"});
  if(change==="actor")mockAuth={...mockAuth,user:{...mockAuth.user,id:"22222222-2222-4222-8222-222222222222"}};
  if(change==="role")mockAuth={...mockAuth,user:{...mockAuth.user,role:"OPERADOR"}};
  if(change==="logout")mockAuth={...mockAuth,isAuthenticated:false};
  act(()=>fireEvent.click(button));
  expect(screen.getByRole("dialog",{name:"Revisa la ronda"})).toHaveTextContent("La sesión cambió");
  expect(document.querySelectorAll("[data-case]")).toHaveLength(15);
  expect(URL.createObjectURL).not.toHaveBeenCalled();
});

it("blocks a financial declaration export from an inactive live profile",()=>{
  render(<Page/>);start();click("Trabajar fase 2 · 5 casos");
  mockAuth={...mockAuth,user:{...mockAuth.user,is_active:false}};
  click("Descargar informe JSON");
  expect(screen.getByRole("dialog",{name:"Revisa la ronda"})).toHaveTextContent("No se pudo descargar");
  expect(URL.createObjectURL).not.toHaveBeenCalled();
});

async function closureDownloadedText() {
  return new Promise<string>((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result));
    reader.onerror = () => reject(Error('read failed'));
    reader.readAsText(downloaded!);
  });
}
it('downloads all twelve closure criteria from a filtered round without private notes or accounts', async () => {
  render(<Page />); start();
  fireEvent.change(screen.getByLabelText('Resultado: Crear una orden USD'), { target: { value: 'failed' } });
  fireEvent.change(screen.getByLabelText('Observación: Crear una orden USD'), { target: { value: 'PRIVATE CLOSURE INCIDENT' } });
  click('Ver plan de cierre'); click('Entorno y proveedores · 9');
  click('Trabajar fase 2 · 5 casos'); click('Descargar plan de cierre');
  const text = await closureDownloadedText();
  expect(downloaded?.type).toBe('text/markdown;charset=utf-8');
  expect(text.match(/^### /gm)).toHaveLength(12);
  for (const secret of [owner, 'PRIVATE CLOSURE INCIDENT', 'Linux', 'Chrome']) expect(text).not.toContain(secret);
  expect(text).toContain('23/35 (66%)'); expect(text).toContain('Revisar fallos o bloqueos');
  expect(jest.mocked(toast.info).mock.calls.at(-1)?.[0]).toContain('12 criterios, sin observaciones ni cuentas');
  expect(screen.getByTestId('declared-count')).toHaveTextContent('0/15');
  click('Volver a los 15 casos');
  expect(screen.getByLabelText('Observación: Crear una orden USD')).toHaveValue('PRIVATE CLOSURE INCIDENT');
});
it.each(['actor', 'role', 'logout', 'inactive', 'credentials'])('refuses a retained closure download after %s', change => {
  render(<Page />); start(); const button = screen.getByRole('button', { name: 'Descargar plan de cierre' });
  if (change === 'actor') mockAuth = { ...mockAuth, user: { ...mockAuth.user, id: '22222222-2222-4222-8222-222222222222' } };
  if (change === 'role') mockAuth = { ...mockAuth, user: { ...mockAuth.user, role: 'OPERADOR' } };
  if (change === 'logout') mockAuth = { ...mockAuth, isAuthenticated: false };
  if (change === 'inactive') mockAuth = { ...mockAuth, user: { ...mockAuth.user, is_active: false } };
  if (change === 'credentials') localStorage.setItem('access_token', 'unobserved-phase7');
  act(() => fireEvent.click(button)); expect(URL.createObjectURL).not.toHaveBeenCalled();
});
it('keeps invalid failed notes in the round and shows a central error before closure download', () => {
  render(<Page />); start(); fireEvent.change(screen.getAllByRole('combobox')[0], { target: { value: 'failed' } });
  click('Descargar plan de cierre');
  expect(URL.createObjectURL).not.toHaveBeenCalled();
  expect(screen.getByRole('dialog', { name: 'Revisa la ronda' })).toHaveTextContent('observaciones');
  expect(screen.getByTestId('closure-local-ready')).toHaveTextContent('0/3');
});
it('retires an expanded closure plan and its export control with credential generation', () => {
  render(<Page />); start(); click('Ver plan de cierre'); click('Cierres locales · 3');
  expect(document.querySelectorAll('[data-closure-criterion]')).toHaveLength(3);
  act(() => storeTokens({ access_token: 'closure-new', refresh_token: 'closure-refresh' }));
  expect(document.querySelectorAll('[data-closure-criterion]')).toHaveLength(0);
  expect(screen.getByRole('button', { name: 'Ver plan de cierre' })).toHaveAttribute('aria-expanded', 'false');
  expect(screen.queryByRole('button', { name: 'Descargar plan de cierre' })).not.toBeInTheDocument();
  expect(screen.getByTestId('closure-local-ready')).toHaveTextContent('0/3');
});

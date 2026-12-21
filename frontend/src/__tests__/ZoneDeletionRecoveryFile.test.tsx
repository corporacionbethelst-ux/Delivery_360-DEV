import { act, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { ZoneDeletionRecoveryFile } from '@/components/zones/ZoneDeletionRecoveryFile';
import { readPendingZoneDeletion, rememberZoneDeletion, ZONE_DELETION_IMPORTED } from '@/lib/zone-deletion-journal';
import { clearStoredTokens, storeTokens } from '@/lib/auth-session';
import { toast } from '@/lib/feedback';
const actor='11111111-1111-4111-8111-111111111111', other='22222222-2222-4222-8222-222222222222';
let mockActor=actor, mockRole='GERENTE', mockAuthenticated=true;
jest.mock('@/stores/authStore',()=>({useAuthStore:()=>({user:{id:mockActor,role:mockRole},isAuthenticated:mockAuthenticated})}));
jest.mock('@/lib/feedback',()=>({toast:{success:jest.fn()}}));
const record={version:1 as const,actorId:actor,zoneId:other,requestKey:'11111111-1111-4111-8111-111111111120',metadataRevision:'a'.repeat(64)};
beforeEach(()=>{jest.restoreAllMocks();jest.clearAllMocks();sessionStorage.clear();clearStoredTokens();storeTokens({access_token:'synthetic204',refresh_token:'refresh204'});mockActor=actor;mockRole='GERENTE';mockAuthenticated=true;});
afterEach(()=>{jest.restoreAllMocks();clearStoredTokens();});
function open(){fireEvent.click(screen.getByRole('button',{name:'Recuperar solicitud desde archivo'}));}
function file(raw=JSON.stringify(record), read=()=>Promise.resolve(raw)){
 const value=new File([raw],'recovery.json',{type:'application/json'});Object.defineProperty(value,'text',{value:jest.fn(read)});return value;
}
function select(value:File){fireEvent.change(screen.getByLabelText('Archivo de recuperación'),{target:{files:[value]}});}
it.each(['GERENTE','SUPERADMIN'])('imports an owned file explicitly for %s without treating it as a deletion proof',async role=>{
 mockRole=role;const event=jest.fn();window.addEventListener(ZONE_DELETION_IMPORTED,event);
 try{render(<ZoneDeletionRecoveryFile/>);expect(readPendingZoneDeletion(actor)).toBeNull();open();expect(readPendingZoneDeletion(actor)).toBeNull();select(file());await waitFor(()=>expect(event).toHaveBeenCalledTimes(1));expect(readPendingZoneDeletion(actor)).toEqual(record);expect(toast.success).toHaveBeenCalledWith(expect.stringContaining('Consulta el comprobante'));expect(screen.queryByRole('dialog')).not.toBeInTheDocument();}finally{window.removeEventListener(ZONE_DELETION_IMPORTED,event);}
});
it.each(['OPERADOR','CLIENTE','AUDITOR'])('hides recovery for %s',role=>{mockRole=role;render(<ZoneDeletionRecoveryFile/>);expect(screen.queryByRole('button')).not.toBeInTheDocument();});
it('hides recovery from an unauthenticated session',()=>{mockAuthenticated=false;render(<ZoneDeletionRecoveryFile/>);expect(screen.queryByRole('button')).not.toBeInTheDocument();});
it.each(['','x'.repeat(1025)])('rejects empty or oversized files before reading',async raw=>{render(<ZoneDeletionRecoveryFile/>);open();const f=file(raw);select(f);expect(await screen.findByRole('alert')).toHaveTextContent('hasta 1 KB');expect(f.text).not.toHaveBeenCalled();expect(readPendingZoneDeletion(actor)).toBeNull();});
it.each(['{invalid',JSON.stringify({...record,actorId:other}),JSON.stringify({...record,version:2}),JSON.stringify({...record,token:'extra'})])('rejects an incompatible file without replacing data: %s',async raw=>{render(<ZoneDeletionRecoveryFile/>);open();select(file(raw));expect(await screen.findByRole('alert')).toHaveTextContent('no se reemplaza ni reenvía');expect(readPendingZoneDeletion(actor)).toBeNull();expect(toast.success).not.toHaveBeenCalled();});
it('preserves an occupied tab journal',async()=>{const original={...record,requestKey:other};rememberZoneDeletion(original);render(<ZoneDeletionRecoveryFile/>);open();select(file());await screen.findByRole('alert');expect(readPendingZoneDeletion(actor)).toEqual(original);});
it('shows bounded errors for unreadable files',async()=>{render(<ZoneDeletionRecoveryFile/>);open();select(file('small',()=>Promise.reject(Error('private path'))));const error=await screen.findByRole('alert');expect(error).not.toHaveTextContent('private path');expect(readPendingZoneDeletion(actor)).toBeNull();});
it('does not import after the dialog closes',async()=>{let done!:(s:string)=>void;const f=file('small',()=>new Promise(r=>{done=r;}));render(<ZoneDeletionRecoveryFile/>);open();select(f);fireEvent.click(screen.getByRole('button',{name:'Cerrar recuperación'}));await act(async()=>done(JSON.stringify(record)));expect(readPendingZoneDeletion(actor)).toBeNull();expect(toast.success).not.toHaveBeenCalled();});
it.each(['account','credentials','disabled'])('fences a delayed file when %s changes',async change=>{let done!:(s:string)=>void;const f=file('small',()=>new Promise(r=>{done=r;}));const view=render(<ZoneDeletionRecoveryFile/>);open();select(f);if(change==='account')mockActor=other;if(change==='credentials')storeTokens({access_token:'rotated204',refresh_token:'rotated-refresh204'});view.rerender(<ZoneDeletionRecoveryFile disabled={change==='disabled'}/>);await act(async()=>done(JSON.stringify(record)));expect(readPendingZoneDeletion(actor)).toBeNull();expect(toast.success).not.toHaveBeenCalled();});
it('reserves only one same-tick file read',async()=>{let done!:(s:string)=>void;const f=file('small',()=>new Promise(r=>{done=r;}));render(<ZoneDeletionRecoveryFile/>);open();select(f);select(f);expect(f.text).toHaveBeenCalledTimes(1);await act(async()=>done(JSON.stringify(record)));expect(toast.success).toHaveBeenCalledTimes(1);});
it('fails closed when the tab cannot store the imported identity',async()=>{render(<ZoneDeletionRecoveryFile/>);open();jest.spyOn(Storage.prototype,'setItem').mockImplementation(()=>{throw Error('private quota');});select(file());expect(await screen.findByRole('alert')).not.toHaveTextContent('private quota');expect(readPendingZoneDeletion(actor)).toBeNull();});

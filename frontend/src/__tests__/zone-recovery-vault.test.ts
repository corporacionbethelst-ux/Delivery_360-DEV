import { saveZoneRecoveryCopy, loadZoneRecoveryCopy, removeVerifiedZoneRecoveryCopy } from '@/lib/zone-recovery-vault';
const actor='abcdef01-abcd-4abc-8abc-abcdef012345', zone='22222222-2222-4222-8222-222222222222';
const record={version:1 as const,actorId:actor,zoneId:zone,requestKey:'11111111-1111-4111-8111-111111111120',metadataRevision:'a'.repeat(64)};
const guard=jest.fn(), open=jest.fn();
const original=Object.getOwnPropertyDescriptor(window,'indexedDB');
beforeEach(()=>{jest.clearAllMocks();Object.defineProperty(window,'indexedDB',{configurable:true,value:{open}});open.mockImplementation(()=>{throw Error('private quota');});});
afterEach(()=>{jest.useRealTimers();if(original)Object.defineProperty(window,'indexedDB',original);else Reflect.deleteProperty(window,'indexedDB');});
it.each([{...record,version:2},{...record,token:'secret'},{...record,zoneId:'invalid'},{...record,metadataRevision:'invalid'}])('rejects invalid records before opening storage',value=>{expect(()=>saveZoneRecoveryCopy(value as typeof record,guard)).toThrow();expect(open).not.toHaveBeenCalled();});
it.each([null,{version:1},{version:1,actor_id:zone,request_key:record.requestKey,zone_id:zone,metadata_revision:record.metadataRevision,created_at:'2026-12-21T00:00:00Z',result:{id:zone,message:'Zona eliminada exitosamente',metadata_revision:record.metadataRevision}}])('rejects removal without an exact complete receipt',receipt=>{expect(()=>removeVerifiedZoneRecoveryCopy(record,receipt,guard)).toThrow();expect(open).not.toHaveBeenCalled();});
it('fails privately when IndexedDB is unavailable',async()=>{await expect(saveZoneRecoveryCopy(record,guard)).rejects.toThrow('Copia local no disponible');expect(guard).toHaveBeenCalled();expect(open).toHaveBeenCalledTimes(1);});
it('checks the session before opening storage',async()=>{guard.mockImplementationOnce(()=>{throw Error('retired');});await expect(loadZoneRecoveryCopy(actor,guard)).rejects.toThrow('Copia local no disponible');expect(open).not.toHaveBeenCalled();});
it('rejects an invalid account without opening storage',()=>{expect(()=>loadZoneRecoveryCopy('invalid',guard)).toThrow();expect(open).not.toHaveBeenCalled();});
it('bounds a stalled open and closes a connection arriving after timeout',async()=>{
 jest.useFakeTimers();const request:any={};open.mockReturnValueOnce(request);const result=expect(loadZoneRecoveryCopy(actor,guard)).rejects.toThrow('Copia local no disponible');jest.advanceTimersByTime(4000);await result;const close=jest.fn();request.result={close};request.onsuccess();expect(close).toHaveBeenCalledTimes(1);
});
it('rejects a blocked open without leaking a late connection',async()=>{
 const request:any={};open.mockReturnValueOnce(request);const result=expect(loadZoneRecoveryCopy(actor,guard)).rejects.toThrow('Copia local no disponible');request.onblocked();await result;const close=jest.fn();request.result={close};request.onsuccess();expect(close).toHaveBeenCalledTimes(1);
});

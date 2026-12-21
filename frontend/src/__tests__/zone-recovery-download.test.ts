import { downloadZoneDeletionRecovery } from '@/lib/zone-recovery-download';
import { serializeZoneDeletionRecovery, importZoneDeletionRecovery, readPendingZoneDeletion, ZONE_DELETION_IMPORTED } from '@/lib/zone-deletion-journal';
const actor='11111111-1111-4111-8111-111111111111';
const record={version:1 as const,actorId:actor,zoneId:'22222222-2222-4222-8222-222222222222',requestKey:'11111111-1111-4111-8111-111111111120',metadataRevision:'a'.repeat(64)};
beforeEach(()=>{sessionStorage.clear();jest.useFakeTimers();Object.defineProperty(URL,'createObjectURL',{configurable:true,value:jest.fn(()=> 'blob:synthetic204')});Object.defineProperty(URL,'revokeObjectURL',{configurable:true,value:jest.fn()});});
afterEach(()=>{jest.runOnlyPendingTimers();jest.useRealTimers();jest.restoreAllMocks();});
it('serializes the minimal validated identity and round-trips it into an empty tab',()=>{const raw=serializeZoneDeletionRecovery(record);expect(JSON.parse(raw)).toEqual(record);expect(raw.length).toBeLessThan(1024);importZoneDeletionRecovery(raw,actor);expect(readPendingZoneDeletion(actor)).toEqual(record);});
it.each([{...record,token:'not-exported'},{...record,metadataRevision:'invalid'},{...record,zoneId:'invalid'}])('does not export incompatible records', value=>{expect(()=>serializeZoneDeletionRecovery(value)).toThrow();expect(URL.createObjectURL).not.toHaveBeenCalled();});
it('emits no import event when existing data prevents recovery',()=>{importZoneDeletionRecovery(JSON.stringify(record),actor);const event=jest.fn();window.addEventListener(ZONE_DELETION_IMPORTED,event);try{expect(()=>importZoneDeletionRecovery(JSON.stringify(record),actor)).toThrow();expect(event).not.toHaveBeenCalled();expect(readPendingZoneDeletion(actor)).toEqual(record);}finally{window.removeEventListener(ZONE_DELETION_IMPORTED,event);}});
it('downloads only on explicit invocation and releases the temporary object URL',()=>{const click=jest.spyOn(HTMLAnchorElement.prototype,'click').mockImplementation(function(this:HTMLAnchorElement){expect(this.download).toBe('delivery360-solicitud-pendiente.json');expect(this.href).toBe('blob:synthetic204');expect(this.isConnected).toBe(true);});downloadZoneDeletionRecovery(record);expect(click).toHaveBeenCalledTimes(1);expect(document.querySelector('a[download]')).toBeNull();expect(URL.revokeObjectURL).not.toHaveBeenCalled();jest.advanceTimersByTime(1000);expect(URL.revokeObjectURL).toHaveBeenCalledWith('blob:synthetic204');expect(readPendingZoneDeletion(actor)).toBeNull();});
it('also cleans up when the browser download fails',()=>{jest.spyOn(HTMLAnchorElement.prototype,'click').mockImplementation(()=>{throw Error('unsupported');});expect(()=>downloadZoneDeletionRecovery(record)).toThrow();expect(document.querySelector('a[download]')).toBeNull();jest.advanceTimersByTime(1000);expect(URL.revokeObjectURL).toHaveBeenCalledTimes(1);});

it('binds equivalent UUID casing to the authenticated actor representation',()=>{
 const account='abcdef01-abcd-4abc-8abc-abcdef012345';
 importZoneDeletionRecovery(JSON.stringify({...record,actorId:account.toUpperCase()}),account);
 expect(readPendingZoneDeletion(account)?.actorId).toBe(account);
});

import { notificationInbox } from '@/services/notification-inbox.service';
import { api } from '@/lib/api';
import { storeTokens, clearStoredTokens } from '@/lib/auth-session';
import { isTerminalExternal } from '@/services/terminal-notifications.service';

jest.mock('@/lib/api', () => ({ api: { get: jest.fn(), patch: jest.fn(), delete: jest.fn() } }));
const id='11111111-1111-4111-8111-111111111111';
function row() { return {id,template_code:'whatsapp_notice',channel:'WHATSAPP',status:'ENVIADO',
 title:'Aviso privado',body:'Contenido',created_at:'2027-01-01T00:00:00Z',read_at:null,
 acceptance_state:'accepted',provider_reference:'wamid.test-id'}; }
function page(item:unknown) { return {items:[item],page:1,size:10,total:1,pages:1,unread_count:0}; }
beforeEach(()=>{jest.clearAllMocks();storeTokens({access_token:'whatsapp-test',refresh_token:'wa-refresh'});});
afterEach(()=>clearStoredTokens());
it('reads a private Meta acceptance without interpreting it as delivery',async()=>{
 jest.mocked(api.get).mockResolvedValue(page(row()));
 const data=await notificationInbox.page();
 expect(data.items[0]).toMatchObject({channel:'WHATSAPP',status:'ENVIADO',acceptance_state:'accepted',provider_reference:'wamid.test-id'});
 expect(isTerminalExternal(data.items[0])).toBe(true);
 await expect(notificationInbox.act(data.items[0],'delete')).rejects.toThrow();
 await expect(notificationInbox.act(data.items[0],'read')).rejects.toThrow();
 expect(api.delete).not.toHaveBeenCalled();expect(api.patch).not.toHaveBeenCalled();
});
it.each(['missing-reference','false-state','secret-reference'])('rejects a contradictory WhatsApp receipt: %s',async fault=>{
 const data=row();
 if(fault==='missing-reference')(data as any).provider_reference=null;
 if(fault==='false-state')data.acceptance_state='delivered';
 if(fault==='secret-reference')data.provider_reference='PRIVATE_TOKEN';
 jest.mocked(api.get).mockResolvedValue(page(data));
 await expect(notificationInbox.page()).rejects.toThrow();
});
it('retains uncertainty with no inferred provider receipt',async()=>{
 jest.mocked(api.get).mockResolvedValue(page({...row(),status:'PENDIENTE',acceptance_state:'uncertain',provider_reference:null}));
 const data=await notificationInbox.page();
 expect(data.items[0].acceptance_state).toBe('uncertain');
 expect(data.items[0].provider_reference).toBeNull();
});

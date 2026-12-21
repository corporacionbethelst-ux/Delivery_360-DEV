import {readPendingZoneDeletion as read, rememberZoneDeletion as save, forgetZoneDeletion as clear} from '@/lib/zone-deletion-journal';
const actor = '11111111-1111-4111-8111-111111111111', other = '22222222-2222-4222-8222-222222222222';
const value = {version: 1 as const, actorId: actor, zoneId: other, metadataRevision: 'a'.repeat(64), requestKey: '11111111-1111-4111-8111-111111111120'};
const key = 'delivery360:pending-zone-deletion:v1:' + actor;
beforeEach(() => {jest.restoreAllMocks(); sessionStorage.clear();});
afterEach(() => jest.restoreAllMocks());
it('persists only request identity in this tab and isolates accounts', () => {
  save(value); expect(read(actor)).toEqual(value); expect(read(other)).toBeNull();
  expect(localStorage.getItem(key)).toBeNull();
  expect(Object.keys(JSON.parse(sessionStorage.getItem(key)!))).toEqual(Object.keys(value));
});
it('never overwrites a prior reservation', () => {
  save(value); expect(() => save({...value, zoneId: actor})).toThrow(); expect(read(actor)).toEqual(value);
});
it.each(['null','[]','{}','{broken','x'.repeat(1025),
  JSON.stringify({...value, version: 2}), JSON.stringify({...value, actorId: other}),
  JSON.stringify({...value, metadataRevision: 'invalid'}), JSON.stringify({...value, zoneId: 'invalid'}),
  JSON.stringify({...value, requestKey: 'invalid'}), JSON.stringify({...value, token: 'extra'})])(
  'keeps malformed data blocked without replacing it: %s', raw => {
    sessionStorage.setItem(key, raw); expect(() => read(actor)).toThrow();
    expect(() => save(value)).toThrow(); expect(sessionStorage.getItem(key)).toBe(raw);
  });
it.each([true,false])('fails closed on unavailable or silently discarded writes: %s', throws => {
  jest.spyOn(Storage.prototype,'setItem').mockImplementation(() => {if(throws) throw Error('quota');});
  expect(() => save(value)).toThrow();
});
it.each(['requestKey','zoneId','metadataRevision'] as const)('does not clear a different %s', field => {
  save(value); expect(clear({...value,[field]: field === 'metadataRevision' ? 'b'.repeat(64) : actor})).toBe(false);
  expect(read(actor)).toEqual(value);
});
it('clears the exact operation and preserves another account', () => {
  save(value); save({...value,actorId: other}); expect(clear(value)).toBe(true);
  expect(read(actor)).toBeNull(); expect(read(other)).not.toBeNull();
});
it('reports a silent failed removal without losing the record', () => {
  save(value); jest.spyOn(Storage.prototype,'removeItem').mockImplementation(() => {});
  expect(clear(value)).toBe(false); expect(read(actor)).toEqual(value);
});

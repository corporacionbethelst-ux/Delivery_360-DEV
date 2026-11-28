import { legacyMapRiders, positionObservedAt, OPERATIONAL_MAP_CENTER } from '@/lib/operational-map';
it('keeps real zero coordinates and availability without creating local movements', () => {
  const row = {
    id: 'r',
    first_name: 'Ana',
    last_name: 'Pérez',
    lat: 0,
    lng: 0,
    isOnline: true,
    status: 'OCUPADO',
  };
  const before = JSON.stringify(row);
  expect(legacyMapRiders([row])).toEqual([
    {
      id: 'r',
      name: 'Ana Pérez',
      lat: 0,
      lng: 0,
      status: 'BUSY',
      lastUpdate: 'Fecha no disponible',
    },
  ]);
  expect(JSON.stringify(row)).toBe(before);
  expect(legacyMapRiders([row])).toEqual(legacyMapRiders([row]));
});
it.each([
  { lat: 91 },
  { lat: -91 },
  { lng: 181 },
  { lng: -181 },
  { lat: null },
  { lat: NaN },
  { lng: Infinity },
  { id: '' },
  { isOnline: 'true' },
  { lat: '0' },
])('excludes malformed legacy points %#', (patch) =>
  expect(legacyMapRiders([{ id: 'r', lat: 0, lng: 0, isOnline: false, ...patch }])).toEqual([]),
);
it('does not fabricate an online rider from an absent boolean or duplicate identifiers', () => {
  expect(
    legacyMapRiders([
      { id: 'r', lat: 1, lng: 2 },
      null,
      {},
      [],
      { id: 'r', lat: 1, lng: 2, isOnline: false },
      { id: 'r', lat: 3, lng: 4, isOnline: true },
    ]),
  ).toEqual([
    {
      id: 'r',
      name: 'Repartidor',
      lat: 1,
      lng: 2,
      status: 'OFFLINE',
      lastUpdate: 'Fecha no disponible',
    },
  ]);
});
it('formats the observed full date in Caracas and interprets naive protocol timestamps as UTC', () => {
  expect(positionObservedAt('2026-10-27T10:00:00Z')).toContain('27/10/2026');
  expect(positionObservedAt('2026-10-27T10:00:00Z')).toContain('06:00:00');
  expect(positionObservedAt('2026-10-27T10:00:00')).toBe(
    positionObservedAt('2026-10-27T10:00:00Z'),
  );
});
it.each([null, undefined, '', 'bad', '2026-99-99'])(
  'never replaces missing or invalid observed dates with the current clock %#',
  (v) => expect(positionObservedAt(v)).toBe('Fecha no disponible'),
);
it('uses Caracas only as the empty camera reference', () =>
  expect(OPERATIONAL_MAP_CENTER).toEqual([10.4806, -66.9036]));

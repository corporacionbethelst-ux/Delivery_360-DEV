import {
  catalogDate,
  catalogInstant,
  catalogPriceColumns,
  catalogReadFailure,
  catalogWindow,
} from "@/lib/manager-order-catalog";
import { priceOrder } from "@/lib/order-pricing";
import { serializeCSV } from "@/lib/csv-export";

const exact = {
  currency: "USD",
  pricing: {
    ...priceOrder([{ quantity: "3", unit_price: "0.10" }], "0.01"),
    revision: 2,
  },
  total: 999,
  total_amount: 888,
};
it("exports only versioned exact money with its revision, regardless of compatibility aliases", () => {
  expect(catalogPriceColumns(exact)).toEqual({
    Estado_precio: "Versionado",
    Moneda_precio: "USD",
    Revision_precio: 2,
    Subtotal_precio: "0.30",
    Envio_precio: "0.01",
    Total_precio: "0.31",
  });
});
it.each([null, undefined])(
  "keeps legacy currency and amounts out of exact CSV columns (%s)",
  (pricing) => {
    expect(
      catalogPriceColumns({
        currency: "USD",
        total: 42,
        total_amount: 43,
        pricing,
      }),
    ).toMatchObject({
      Estado_precio: "No disponible",
      Moneda_precio: "",
      Total_precio: "",
      Revision_precio: "",
    });
  },
);
it("preserves exact zero without confusing it with missing money", () => {
  expect(
    catalogPriceColumns({
      currency: "USD",
      pricing: { ...priceOrder([], "0.00"), revision: 1 },
    }),
  ).toMatchObject({ Total_precio: "0.00", Estado_precio: "Versionado" });
});
it.each([
  { ...exact, currency: "VES" },
  { ...exact, pricing: { ...exact.pricing, total: "0.32" } },
])(
  "marks contradictory exact prices for review instead of exporting them",
  (value) => {
    expect(catalogPriceColumns(value)).toMatchObject({
      Estado_precio: "Por revisar",
      Total_precio: "",
      Moneda_precio: "",
    });
  },
);
it("keeps amounts as decimal text in the actual CSV serializer and escapes spreadsheet formulas", () => {
  const csv = serializeCSV([
    { Cliente: "=HYPERLINK(secret)", ...catalogPriceColumns(exact) },
  ]);
  expect(csv).toContain('"0.31"');
  expect(csv).toContain("'=HYPERLINK");
  expect(csv).not.toContain('"999"');
});
it("uses UTC for naive API timestamps and Caracas for display, independent of the device timezone", () => {
  expect(catalogInstant("2026-11-29T02:15:00")).toBe("2026-11-29T02:15:00Z");
  expect(catalogDate("2026-11-29T02:15:00")).toContain("28/11/2026");
  expect(catalogDate("2026-11-29T02:15:00")).toContain("22:15");
  expect(catalogDate("2026-11-28T22:15:00-04:00")).toBe(
    catalogDate("2026-11-29T02:15:00Z"),
  );
});
it.each([
  null,
  undefined,
  "",
  0,
  "bad",
  "2026-02-30T12:00:00Z",
  "2026-11-29T24:00:00Z",
  "2026-11-29",
])("does not invent a date for %s", (value) => {
  expect(catalogInstant(value)).toBeNull();
  expect(catalogDate(value)).toBe("Fecha no informada");
});
it("windows the entire loaded result and clamps the page after a shorter read", () => {
  const rows = Array.from({ length: 201 }, (_, i) => i);
  expect(catalogWindow(rows, 11, 20)).toEqual({
    page: 11,
    pages: 11,
    from: 201,
    to: 201,
    rows: [200],
  });
  expect(catalogWindow(rows.slice(0, 1), 11, 20)).toMatchObject({
    page: 1,
    from: 1,
    to: 1,
    rows: [0],
  });
  expect(catalogWindow([], 1, 20)).toMatchObject({
    page: 1,
    pages: 1,
    from: 0,
    to: 0,
    rows: [],
  });
});
it.each([
  [0, 20],
  [1, 0],
  [1, 21],
  [1.5, 20],
  [Infinity, 20],
])("rejects invalid client page arguments %s/%s", (page, size) => {
  expect(() => catalogWindow([], page, size)).toThrow();
});
it.each([401, 403, 500, undefined])(
  "does not echo server or exception bodies in public read errors %s",
  (status) => {
    const value = catalogReadFailure({
      response: { status, data: { detail: "SELECT password FROM secret" } },
      message: "token=secret",
    });
    expect(value).not.toMatch(/SELECT|password|secret|token/);
    expect(value).toMatch(
      status === 401 || status === 403 ? /retiraron/ : /catálogo parcial/,
    );
  },
);

import { orderReadWaitSeconds, MAX_ORDER_READ_WAIT_SECONDS } from "@/lib/order-read-wait";
const now = Date.parse("Fri, 01 Jan 2027 00:00:00 GMT");
const error = (status: number, hint?: unknown, date?: unknown) => ({
  response: { status, headers: { "Retry-After": hint, ...(date ? { Date: date } : {}) },
    data: { detail: "PRIVATE", retry_after: 999 } },
});
it.each([0, 1, 60, MAX_ORDER_READ_WAIT_SECONDS])("accepts a bounded integer delta %s", n => {
  expect(orderReadWaitSeconds(error(429, String(n)), now)).toBe(n);
});
it("reads AxiosHeaders and case-insensitive plain headers without reading private bodies", () => {
  expect(orderReadWaitSeconds({ response: { status: 503, headers: { get: (name: string) => name === "retry-after" ? "3" : undefined } } }, now)).toBe(3);
  expect(orderReadWaitSeconds({ response: { status: 429, headers: { "rEtRy-AfTeR": " 0002 " } } }, now)).toBe(2);
});
it("compares a canonical HTTP date to the server Date when the browser clock is skewed", () => {
  const e = error(503, "Fri, 01 Jan 2027 00:00:03 GMT", "Fri, 01 Jan 2027 00:00:00 GMT");
  expect(orderReadWaitSeconds(e, now + 86400000)).toBe(3);
  expect(orderReadWaitSeconds(e, now - 86400000)).toBe(3);
});
it("uses the receipt clock only when the server date is missing or invalid", () => {
  expect(orderReadWaitSeconds(error(503, "Fri, 01 Jan 2027 00:00:03 GMT"), now + 1)).toBe(3);
  expect(orderReadWaitSeconds(error(503, "Fri, 01 Jan 2027 00:00:03 GMT", "invalid"), now)).toBe(3);
});
it("a past or equal valid deadline adds no delay", () => {
  expect(orderReadWaitSeconds(error(429, "Fri, 01 Jan 2027 00:00:00 GMT"), now)).toBe(0);
});
it.each([undefined, "", "PRIVATE", "-1", "1.5", "Infinity", "1e3", "2147483648",
  "9".repeat(100), ["2"], 2, "Thu, 01 Jan 2027 00:00:01 GMT", "2027-01-01T00:00:01Z"].map(hint => ({ hint })))(
  "invalid hints never display raw data and use only the 429 minimum: %p", ({ hint }) => {
    expect(orderReadWaitSeconds(error(429, hint), now)).toBe(1);
    expect(orderReadWaitSeconds(error(503, hint), now)).toBe(0);
  });
it.each([400, 401, 403, 404, 409, 422, 500, 200])("does not schedule other HTTP%s replies", status => {
  expect(orderReadWaitSeconds(error(status, "60"), now)).toBe(0);
});
it("does not read arbitrary response bodies and safely handles broken header accessors", () => {
  const data = Object.defineProperty({}, "detail", { get() { throw Error("PRIVATE"); } });
  expect(orderReadWaitSeconds({ response: { status: 429, headers: {}, data } }, now)).toBe(1);
  expect(orderReadWaitSeconds({ response: { status: 429, headers: { get() { throw Error("PRIVATE"); } } } }, now)).toBe(1);
});

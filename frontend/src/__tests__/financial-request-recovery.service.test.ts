import { api } from "@/lib/api";
import { recoverFinancialRequest } from "@/services/financial-request-recovery.service";
import { customerCollectionsService } from "@/services/customer-collections.service";
import { customerRefundsService } from "@/services/customer-refunds.service";
import { collection, reviewed } from "../../test-utils/customer-collection-fixtures";
import { refund, returned, approval } from "../../test-utils/customer-refund-fixtures";
import type { FinancialRequestReminder } from "@/lib/financial-request-reminder";

let mockGeneration = 0;
jest.mock("@/lib/api", () => ({ api: { get: jest.fn() } }));
jest.mock("@/services/customer-collections.service", () => ({ customerCollectionsService: { receipt: jest.fn() } }));
jest.mock("@/services/customer-refunds.service", () => ({ customerRefundsService: { receipt: jest.fn() } }));
jest.mock("@/lib/private-task", () => ({
  capturePrivateTask: () => {
    const generation = mockGeneration;
    return { assertCurrent: () => { if (generation !== mockGeneration) throw Error("session"); } };
  },
}));
const intent = (kind: FinancialRequestReminder["kind"]): FinancialRequestReminder => ({
  version: 1, domain: kind.startsWith("collection") ? "collections" : "refunds", kind,
  order: collection.order_id,
  owner: kind === "collection_review" ? reviewed.review!.reviewed_by : kind === "refund_event" ? approval.actor_id : collection.declared_by,
  key: kind === "collection_declare" ? collection.request_key : kind === "collection_review" ? reviewed.review!.request_key : kind === "refund_request" ? refund.request_key : approval.request_key,
  target: kind === "collection_declare" ? null : kind === "refund_event" ? refund.id : collection.id,
  action: kind === "refund_event" ? approval.kind : null,
  revision: kind === "refund_event" ? approval.revision : null,
});
const reference = (i: FinancialRequestReminder) => ({
  version: 1, scope: "manual_financial_request", bank_verified: false, kind: i.kind,
  request_key: i.key, actor_id: i.owner, order_id: i.order,
  record_id: i.kind === "collection_declare" ? collection.id : i.kind === "collection_review" ? reviewed.review!.id : i.kind === "refund_request" ? refund.id : approval.id,
  collection_id: collection.id, refund_id: i.domain === "refunds" ? refund.id : null,
  action: i.action, revision: i.revision,
});
beforeEach(() => {
  jest.resetAllMocks(); mockGeneration = 0;
  jest.mocked(customerCollectionsService.receipt).mockResolvedValue(reviewed);
  jest.mocked(customerRefundsService.receipt).mockResolvedValue(returned);
});
it.each(["collection_declare","collection_review","refund_request","refund_event"] as const)("resolves %s by exact original identity then independently reads the current receipt", async kind => {
  const i = intent(kind);
  jest.mocked(api.get).mockResolvedValue(reference(i));
  const result = await recoverFinancialRequest(i);
  expect(result.reference).toEqual(reference(i));
  expect(api.get).toHaveBeenCalledTimes(1);
  expect(api.get).toHaveBeenCalledWith(`/financial-requests/orders/${i.order}/${kind}/${i.key}`);
  if (i.domain === "collections") {
    expect(customerCollectionsService.receipt).toHaveBeenCalledWith(i.order,collection.id);
    expect(customerRefundsService.receipt).not.toHaveBeenCalled();
  } else {
    expect(customerRefundsService.receipt).toHaveBeenCalledWith(i.order,refund.id);
    expect(result.receipt).toEqual(returned);
  }
});
it.each([401,403,404,503])("does not infer absence or retry on lookup status %s", async status => {
  jest.mocked(api.get).mockRejectedValue({ response: { status } });
  await expect(recoverFinancialRequest(intent("collection_declare"))).rejects.toMatchObject({ response: { status } });
  expect(api.get).toHaveBeenCalledTimes(1);
  expect(customerCollectionsService.receipt).not.toHaveBeenCalled();
});
it("rejects contradictory actor metadata before reading a private receipt", async () => {
  const i = intent("collection_declare");
  jest.mocked(api.get).mockResolvedValue({ ...reference(i),actor_id:approval.actor_id });
  await expect(recoverFinancialRequest(i)).rejects.toThrow();
  expect(customerCollectionsService.receipt).not.toHaveBeenCalled();
});
it("retires a lookup result from credentials that changed during the GET", async () => {
  const i = intent("refund_request");
  let resolve!: (value: unknown) => void;
  jest.mocked(api.get).mockReturnValue(new Promise(yes => { resolve = yes; }));
  const pending = recoverFinancialRequest(i);
  mockGeneration++; resolve(reference(i));
  await expect(pending).rejects.toThrow("session");
  expect(customerRefundsService.receipt).not.toHaveBeenCalled();
});
it("rejects a changed session after the current receipt read", async () => {
  const i = intent("refund_event");
  jest.mocked(api.get).mockResolvedValue(reference(i));
  let resolve!: (value: typeof returned) => void;
  jest.mocked(customerRefundsService.receipt).mockReturnValue(new Promise(yes => { resolve = yes; }));
  const pending = recoverFinancialRequest(i);
  await Promise.resolve(); await Promise.resolve();
  mockGeneration++; resolve(returned);
  await expect(pending).rejects.toThrow("session");
});
it("checks the matched original event when it is still present in the current history", async () => {
  const i = intent("refund_event");
  jest.mocked(api.get).mockResolvedValue({ ...reference(i),record_id:refund.collection_id });
  await expect(recoverFinancialRequest(i)).rejects.toThrow(/evento/);
});
it("rejects a collection receipt from another request and keeps review identity distinct", async () => {
  const i = intent("collection_review");
  jest.mocked(api.get).mockResolvedValue(reference(i));
  jest.mocked(customerCollectionsService.receipt).mockResolvedValue(collection);
  await expect(recoverFinancialRequest(i)).rejects.toThrow(/comprobante/);
});

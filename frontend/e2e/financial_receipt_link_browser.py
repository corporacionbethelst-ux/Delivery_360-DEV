"""Clipboard and manual receipt links over the actual financial detail, without writes."""
from urllib.parse import urlparse
from playwright.sync_api import expect
from order_read_control_browser import dialog_geometry


def exercise_receipt_link(page, order_id, receipt_id, kind, out):
    key = "customer_collection" if kind == "collection" else "refund"
    label = "Copiar enlace del cobro" if kind == "collection" else "Copiar enlace de devolución"
    title = "Conservar enlace del cobro" if kind == "collection" else "Conservar enlace de devolución"
    origin = page.url.split("/manager/", 1)[0]
    expected = origin + "/manager/operations/orders/" + order_id + "?" + key + "=" + receipt_id
    page.bring_to_front()
    context = page.context
    context.grant_permissions(["clipboard-read", "clipboard-write"], origin=origin)
    page.evaluate("""() => {
      window.__receiptClipboard = { own: Object.getOwnPropertyDescriptor(navigator, 'clipboard') };
      const url = new URL(location.href); url.searchParams.set('private_note', 'OMIT-FROM-COPY'); url.hash = 'OMIT-FROM-COPY';
      history.replaceState(null, '', url);
    }""")
    writes, screens = [], []
    def request(request):
        if request.method in ("POST", "PUT", "PATCH", "DELETE") and any(
            name in urlparse(request.url).path for name in ("customer-collections", "customer-refunds")
        ):
            writes.append(request.method)
    page.on("request", request)
    try:
        button = page.get_by_role("button", name=label, exact=True)
        button.click()
        expect(button).to_be_enabled()
        copied = page.evaluate("navigator.clipboard.readText()")
        assert copied == expected and "OMIT-FROM-COPY" not in copied
        for width, height, mode in ((320, 844, "missing"), (844, 390, "rejected"), (390, 844, "pending"), (1280, 900, "missing")):
            page.set_viewport_size(dict(width=width, height=height))
            page.evaluate("""mode => Object.defineProperty(navigator, 'clipboard', {
              configurable: true, value: mode === 'missing' ? undefined : {
                writeText: mode === 'pending' ? () => new Promise(() => {}) : () => Promise.reject(Error('PRIVATE-CLIPBOARD'))
              }
            })""", mode)
            button.click()
            modal = page.get_by_role("dialog", name=title, exact=True)
            expect(modal).to_be_visible()
            field = modal.get_by_role("textbox", name="Enlace del registro conservado", exact=True)
            expect(field).to_have_value(expected)
            expect(field).to_have_attribute("readonly", "")
            expect(modal).not_to_contain_text("PRIVATE-CLIPBOARD")
            expect(modal).not_to_contain_text("OMIT-FROM-COPY")
            field.focus()
            field.press("Control+A")
            assert field.evaluate("e => e.selectionStart === 0 && e.selectionEnd === e.value.length")
            close = modal.get_by_role("button", name="Cerrar enlace manual", exact=True)
            dialog_geometry(page, modal, close)
            filename = "receipt-link-" + kind + "-" + str(width) + "x" + str(height) + ".png"
            page.screenshot(path=str(out / filename), animations="disabled")
            screens.append(filename)
            close.click()
            expect(modal).to_have_count(0)
            expect(button).to_be_enabled()
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        page.goto(copied, wait_until="domcontentloaded")
        target = "Registro de cobro conservado" if kind == "collection" else "Devolución conservada"
        expect(page.get_by_label(target, exact=True)).to_contain_text(receipt_id, timeout=20000)
        assert not writes
        return dict(native_clipboard_verified=True, manual_modes=["missing", "rejected", "pending"],
                    orientations=[dict(width=w, height=h) for w, h in ((320,844),(844,390),(390,844),(1280,900))],
                    canonical_lookup_verified=True, unrelated_url_data_omitted=True,
                    financial_writes=writes, screenshots=screens)
    finally:
        page.remove_listener("request", request)
        page.evaluate("""() => {
          const state = window.__receiptClipboard;
          if (state) {
            if (state.own) Object.defineProperty(navigator, 'clipboard', state.own);
            else delete navigator.clipboard;
            delete window.__receiptClipboard;
          }
        }""")

"""Inspect Chromium's real date/time editor and picker, including its UA shadow tree."""


def assert_native_datetime_visible(page, control):
    control.scroll_into_view_if_needed()
    label = control.get_attribute('aria-label')
    session = page.context.new_cdp_session(page)

    def nodes(node):
        yield node
        for child in node.get('children', []) + node.get('shadowRoots', []):
            yield from nodes(child)

    def attributes(node):
        raw = node.get('attributes', [])
        return dict(zip(raw[::2], raw[1::2]))

    def rect(node, part='border'):
        q = session.send('DOM.getBoxModel', {'nodeId': node['nodeId']})['model'][part]
        return dict(left=min(q[::2]), right=max(q[::2]), top=min(q[1::2]), bottom=max(q[1::2]))

    try:
        root = session.send('DOM.getDocument', {'depth': -1, 'pierce': True})['root']
        matches = [n for n in nodes(root) if n['nodeName'] == 'INPUT' and attributes(n).get('aria-label') == label]
        assert len(matches) == 1, 'The date/time field must be identified unambiguously'
        field = matches[0]
        children = list(nodes(field))
        pickers = [n for n in children if attributes(n).get('pseudo') == '-webkit-calendar-picker-indicator']
        assert len(pickers) == 1, 'The real native picker must remain available'
        content, picker = rect(field, 'content'), rect(pickers[0])
        assert picker['left'] >= content['left'] - 1 and picker['right'] <= content['right'] + 1, f'Native picker escapes input content: {label}: {picker} / {content}'
        assert picker['top'] >= content['top'] - 1 and picker['bottom'] <= content['bottom'] + 1
        fields = [rect(n) for n in children if attributes(n).get('role') == 'spinbutton']
        assert len(fields) >= 5, 'Keep editable day, month, year, hour and minute segments'
        assert all(r['left'] >= content['left'] - 1 and r['right'] <= picker['left'] + 1 for r in fields), 'Date/time segments must remain visible beside the native picker'
        hit = session.send('DOM.getNodeForLocation', {'x': int((picker['left']+picker['right'])/2), 'y': int((picker['top']+picker['bottom'])/2), 'includeUserAgentShadowDOM': True})
        assert hit['backendNodeId'] in {n['backendNodeId'] for n in nodes(pickers[0])}, 'The native picker must be directly reachable'
        return dict(label=label, width=page.viewport_size['width'], populated=bool(control.input_value()), content=content, picker=picker, editable_segments=len(fields), native_picker_hit=True)
    finally:
        session.detach()

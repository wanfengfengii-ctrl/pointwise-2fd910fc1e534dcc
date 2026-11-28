import json
import tempfile
import threading
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import ProxyHandler, Request, build_opener

from control.http_service import serve_local
from control.storage import DeliveryUnknown, LocalDelivery


class ControlledDelivery(LocalDelivery):
    def __init__(self):
        self.holds = {}

    def hold(self, when, channel, *identity):
        if when not in ('before', 'after'):
            raise ValueError(when)
        self.holds[(channel, identity)] = when

    def deliver(self, channel, identity, action):
        hold = self.holds.pop((channel, identity), None)
        if hold == 'before':
            raise DeliveryUnknown()
        result = super().deliver(channel, identity, action)
        if hold == 'after':
            raise DeliveryUnknown()
        return result


class Theatre:
    def __init__(self, case):
        self.case = case
        directory = tempfile.TemporaryDirectory()
        case.addCleanup(directory.cleanup)
        self.database = str(Path(directory.name) / 'show.sqlite')
        self.delivery = ControlledDelivery()
        self.client = build_opener(ProxyHandler({}))
        self.sample = json.loads((Path(__file__).resolve().parents[1] / 'samples' / 'day.json').read_text(encoding='utf-8'))
        self.scope = {'show': 'evening', 'screen': 'foyer'}
        self.server = None
        case.addCleanup(self.stop)
        self.start()

    def start(self):
        self.server = serve_local(self.database, delivery=self.delivery)
        self.thread = threading.Thread(target=self.server.serve_forever, kwargs={'poll_interval': 0.01}, daemon=True)
        self.thread.start()

    def stop(self):
        if self.server is not None:
            self.server.shutdown()
            self.thread.join(timeout=5)
            self.server.server_close()
            self.server = None
            self.case.assertFalse(self.thread.is_alive(), 'local HTTP thread did not stop')

    def reopen(self):
        self.stop()
        self.start()

    def call(self, path, *, body=None, query=None, code=200):
        suffix = '' if query is None else '?' + urlencode(query)
        url = f'http://127.0.0.1:{self.server.server_port}{path}{suffix}'
        request = Request(url, data=None if body is None else json.dumps(body, ensure_ascii=False).encode('utf-8'),
                          headers={'Content-Type': 'application/json'})
        try:
            reply = self.client.open(request, timeout=5)
        except HTTPError as error:
            reply = error
        with reply:
            payload = json.load(reply)
            self.case.assertEqual(reply.code, code, payload)
            return payload

    def audit(self, revision, variant='old', *, with_sheet=True, code=200):
        body = {'revision': revision, 'profile': self.sample['profile'], 'glyphs': self.sample[variant]}
        if with_sheet:
            body['sheet'] = self.sample['sheet']
        return self.call('/audit', body=body, code=code)

    def freeze(self, sheet_id='script', revision='original', code=200):
        return self.call('/freeze', body={'id': sheet_id, 'revision': revision, 'sheet': self.sample['sheet']}, code=code)

    def open(self, sheet='script', profile=None, code=200):
        profile = self.sample['profile']['id'] if profile is None else profile
        return self.call('/show_ops', body={**self.scope, 'action': 'open', 'sheet': sheet, 'profile': profile}, code=code)

    def prepare(self, slots=3):
        self.sample['profile']['slots'] = slots
        self.audit('original')
        self.freeze()
        return self.open()

    def issue(self, issue, beat, code=200):
        return self.call('/show_ops', body={**self.scope, 'action': 'issue', 'issue': issue, 'beat': beat}, code=code)

    def change(self, op='swap', target='revised', code=200):
        return self.call('/change', body={**self.scope, 'op': op, 'target': target}, code=code)

    def read(self, kind, op=None, code=200):
        query = {**self.scope, 'kind': kind}
        if op is not None:
            query['op'] = op
        return self.call('/readback', query=query, code=code)

    def close(self, op='handoff', code=200):
        return self.call('/close_show', body={**self.scope, 'op': op}, code=code)

    def report(self, op='handoff', code=200):
        return self.call('/close_show', query={**self.scope, 'op': op}, code=code)

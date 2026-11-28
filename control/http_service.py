import argparse
import json
from contextlib import closing
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlsplit

from closeout.read import read_sealed_report
from closeout.seal import seal_show
from control.changes import ChangeRequest, require_change, submit_change
from control.dispatch import issue_beat
from control.orders import read_show
from control.readiness import open_show
from control.status import lookup_change, lookup_issue
from control.storage import (BusinessError, LocalDelivery, canonical, connect_store, identifier,
                             initialize_store, object_value, read_transaction)
from fonts.revisions import audit_revision, read_revision
from program.freeze import freeze_cue_sheet, read_frozen_sheet
from program.timeline import rows_at_beat
from screen.changes import list_steps
from screen.snapshots import capture_screen


def _scope(data):
    return identifier(data.get('show'), 'show'), identifier(data.get('screen'), 'screen')


def _readback(db, query):
    show, screen = _scope(query)
    kind = query.get('kind')
    if kind == 'show':
        return read_show(db, show, screen).as_dict()
    if kind == 'snapshot':
        with read_transaction(db):
            read_show(db, show, screen)
            return capture_screen(db, show, screen).as_dict()
    op = identifier(data := query.get('op'), 'op')
    if kind == 'issue':
        return lookup_issue(db, show, screen, op).as_dict()
    if kind == 'change':
        return lookup_change(db, show, screen, op)
    if kind == 'steps':
        with read_transaction(db):
            require_change(db, show, screen, op)
            return {'op': op, 'steps': list_steps(db, show, screen, op)}
    raise BusinessError('invalid_readback_kind', kind=kind)


def route_request(db, delivery, method, path, data):
    if path == '/healthz' and method == 'GET':
        return {'status': 'ready'}
    if path == '/audit':
        if method == 'POST':
            return audit_revision(db, data).as_dict()
        return read_revision(db, identifier(data.get('revision'), 'revision')).as_dict()
    if path == '/freeze':
        if method == 'POST':
            return freeze_cue_sheet(db, data).as_dict()
        sheet = read_frozen_sheet(db, identifier(data.get('id'), 'id'))
        if 'beat' in data:
            try:
                beat = int(data['beat'])
            except ValueError as exc:
                raise BusinessError('invalid_integer', field='beat') from exc
            return rows_at_beat(sheet.timeline, sheet.first, sheet.last, beat).as_dict()
        return sheet.as_dict()
    if path == '/show_ops' and method == 'POST':
        show, screen = _scope(data)
        if data.get('action') == 'open':
            return open_show(db, delivery, show, screen, identifier(data.get('sheet'), 'sheet'),
                             identifier(data.get('profile'), 'profile')).as_dict()
        if data.get('action') == 'issue':
            return issue_beat(db, delivery, show, screen, identifier(data.get('issue'), 'issue'), data.get('beat')).as_dict()
        raise BusinessError('invalid_show_action')
    if path == '/change' and method == 'POST':
        show, screen = _scope(data)
        request = ChangeRequest(show, screen, identifier(data.get('op'), 'op'), identifier(data.get('target'), 'target'))
        return submit_change(db, delivery, request)
    if path == '/readback' and method == 'GET':
        return _readback(db, data)
    if path == '/close_show':
        show, screen = _scope(data)
        op = identifier(data.get('op'), 'op')
        if method == 'POST':
            return seal_show(db, delivery, show, screen, op)
        read_show(db, show, screen)
        report = read_sealed_report(db, show, screen, op)
        if report is None:
            raise BusinessError('report_not_found', 404, show=show, op=op)
        return report.as_dict()
    raise BusinessError('route_not_found', 404, path=path)


class ShowRequestHandler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        return

    def _input(self, query):
        if self.command == 'GET':
            values = parse_qs(query, keep_blank_values=True)
            if any(len(parts) != 1 for parts in values.values()):
                raise BusinessError('repeated_query_parameter')
            return {name: parts[0] for name, parts in values.items()}
        try:
            size = int(self.headers.get('Content-Length', '0'))
            if size <= 0:
                raise ValueError('empty body')
            if size > 4 * 1024 * 1024:
                raise BusinessError('request_too_large', 413)
            data = json.loads(self.rfile.read(size).decode('utf-8'))
        except (ValueError, UnicodeError) as exc:
            raise BusinessError('invalid_json') from exc
        return object_value(data, 'request')

    def _handle(self):
        try:
            url = urlsplit(self.path)
            data = self._input(url.query)
            with closing(connect_store(self.server.database)) as db:
                result = route_request(db, self.server.delivery, self.command, url.path, data)
            code = 200
        except BusinessError as exc:
            code, result = exc.http, {'error': exc.code, **exc.details}
        body = canonical(result).encode('utf-8', errors='backslashreplace')
        self.send_response(code)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            return

    def do_GET(self):
        self._handle()

    def do_POST(self):
        self._handle()


class ShowServer(HTTPServer):
    def __init__(self, port, database, delivery):
        self.database = database
        self.delivery = delivery
        super().__init__(('127.0.0.1', port), ShowRequestHandler)


def serve_local(database, port=0, delivery=None):
    with closing(connect_store(database)) as db:
        initialize_store(db)
    return ShowServer(port, database, LocalDelivery() if delivery is None else delivery)


def main():
    parser = argparse.ArgumentParser(description='Serve the theatre cue desk on loopback.')
    parser.add_argument('--db', required=True)
    parser.add_argument('--host', default='127.0.0.1', choices=['127.0.0.1'])
    parser.add_argument('--port', type=int, default=8765)
    arguments = parser.parse_args()
    with serve_local(arguments.db, arguments.port) as server:
        print(f'Listening on 127.0.0.1:{server.server_port}', flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            return


if __name__ == '__main__':
    main()

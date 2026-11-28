import json
import sqlite3
from contextlib import contextmanager


class BusinessError(Exception):
    def __init__(self, code, http=400, **details):
        super().__init__(code)
        self.code = code
        self.http = http
        self.details = details


class DeliveryUnknown(Exception):
    pass


class LocalDelivery:
    def deliver(self, channel, identity, action):
        return action()


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'))


def identifier(value, field):
    if not isinstance(value, str) or not value.strip():
        raise BusinessError('invalid_identifier', field=field)
    return value


def integer(value, field, minimum=None):
    if type(value) is not int or (minimum is not None and value < minimum):
        raise BusinessError('invalid_integer', field=field)
    return value


def object_value(value, field):
    if not isinstance(value, dict):
        raise BusinessError('invalid_object', field=field)
    return value


def array_value(value, field):
    if not isinstance(value, list):
        raise BusinessError('invalid_array', field=field)
    return value


def connect_store(path):
    db = sqlite3.connect(path, isolation_level=None)
    db.row_factory = sqlite3.Row
    db.execute('PRAGMA foreign_keys = ON')
    return db


@contextmanager
def _transaction(db, begin):
    db.execute(begin)
    try:
        yield db
        db.commit()
    except BaseException:
        db.rollback()
        raise


def write_transaction(db):
    return _transaction(db, 'BEGIN IMMEDIATE')


def read_transaction(db):
    return _transaction(db, 'BEGIN')


def initialize_store(db):
    from closeout.seal import install_report_schema
    from control.orders import install_order_schema
    from fonts.revisions import install_font_schema
    from program.freeze import install_cue_schema
    from screen.changes import install_screen_change_schema
    from screen.receipts import install_receipt_schema
    from screen.rows import install_row_schema
    from screen.slots import install_slot_schema

    with write_transaction(db):
        install_font_schema(db)
        install_cue_schema(db)
        install_order_schema(db)
        install_slot_schema(db)
        install_row_schema(db)
        install_receipt_schema(db)
        install_screen_change_schema(db)
        install_report_schema(db)

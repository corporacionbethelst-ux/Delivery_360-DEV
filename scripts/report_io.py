"""Bounded offline JSON evidence; private errors and exclusive private outputs."""
import hashlib
import json
import math
import os
import re
import stat

LIMIT = 2 * 1024 * 1024


def duplicate_pairs(items):
    result = {}
    for key, value in items:
        if key in result:
            raise ValueError('Duplicate evidence key')
        result[key] = value
    return result


def finite_float(value):
    number = float(value)
    if not math.isfinite(number):
        raise ValueError('Nonfinite evidence number')
    return number


def reject_constant(_):
    raise ValueError('Nonfinite evidence number')


def read_report(path, *, expected_digest=None, limit=LIMIT):
    """Hash the bytes actually parsed; do not follow links or block on a FIFO."""
    if type(limit) is not int or not 1 <= limit <= LIMIT:
        raise ValueError('Invalid evidence limit')
    if expected_digest is not None and not re.fullmatch(r'sha256:[a-f0-9]{64}', expected_digest):
        raise ValueError('Invalid independent evidence digest')
    descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        info = os.fstat(descriptor)
        if not stat.S_ISREG(info.st_mode) or info.st_size > limit:
            raise ValueError('Evidence must be a bounded regular file')
        with os.fdopen(descriptor, 'rb', closefd=False) as stream:
            raw = stream.read(limit + 1)
        if len(raw) > limit:
            raise ValueError('Evidence exceeds size limit')
    finally:
        os.close(descriptor)
    digest = 'sha256:' + hashlib.sha256(raw).hexdigest()
    if expected_digest is not None and digest != expected_digest:
        raise ValueError('Independent evidence digest mismatch')
    try:
        data = json.loads(raw.decode('utf-8'), object_pairs_hook=duplicate_pairs,
                          parse_float=finite_float, parse_constant=reject_constant)
    except (UnicodeError, RecursionError) as exc:
        raise ValueError('Invalid evidence encoding or nesting') from exc
    return data, digest


def write_report(path, data):
    raw = (json.dumps(data, indent=2, allow_nan=False) + '\n').encode('utf-8')
    if len(raw) > LIMIT:
        raise ValueError('Review output exceeds size limit')
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(descriptor, 'wb') as stream:
        stream.write(raw)

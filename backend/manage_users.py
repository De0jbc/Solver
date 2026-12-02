"""Manage private CSV users; passwords are read with getpass, never CLI arguments.

Examples:
  python backend/manage_users.py add New.User --display-name "New User"
  python backend/manage_users.py update Fernando
  python backend/manage_users.py update Fernando --active false --keep-password
  python backend/manage_users.py import-passwords
"""
from __future__ import annotations

from contextlib import contextmanager
from pathlib import Path
import argparse
import csv
import getpass
import hmac
import os
import sys
import tempfile

from auth import LEGACY_USER_COLUMNS, USER_COLUMNS, hash_password, load_users, normalize_username, users_csv_path


@contextmanager
def _exclusive_update(path):
    lock_path = path.with_name(path.name + '.lock')
    try:
        descriptor = os.open(lock_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError as exc:
        raise ValueError('Another user-registry update is in progress; retry after it completes') from exc
    try:
        os.close(descriptor)
        yield
    finally:
        lock_path.unlink(missing_ok=True)


def _stamp(path):
    if not path.exists():
        return None
    info = path.stat()
    return info.st_mtime_ns, info.st_size


def _atomic_write(path, rows, expected_stamp):
    descriptor, temporary_name = tempfile.mkstemp(prefix='.' + path.name + '.', suffix='.tmp', dir=path.parent)
    temporary = Path(temporary_name)
    try:
        with os.fdopen(descriptor, 'w', newline='', encoding='utf-8') as stream:
            writer = csv.DictWriter(stream, fieldnames=USER_COLUMNS)
            writer.writeheader()
            for row in rows:
                writer.writerow({**row, 'password': '', 'active': 'true' if row['active'] else 'false'})
            stream.flush()
            os.fsync(stream.fileno())
        load_users(temporary)  # Validate every candidate row before replacing the registry.
        if _stamp(path) != expected_stamp:
            raise ValueError('The CSV changed during this update; retry to preserve the other changes')
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def _read_admin_rows(path):
    with path.open('r', newline='', encoding='utf-8-sig') as stream:
        reader = csv.DictReader(stream)
        columns = reader.fieldnames or []
        if len(columns) != len(set(columns)) or set(columns) not in (set(LEGACY_USER_COLUMNS), set(USER_COLUMNS)):
            raise ValueError('User registry requires the supported four or five columns')
        rows = []
        for row in reader:
            if None in row or any(value is None for value in row.values()):
                raise ValueError('Malformed user registry row')
            if not any(row.values()):
                continue
            active = row['active'].strip().casefold()
            if active not in {'true', 'false', '1', '0', 'yes', 'no'}:
                raise ValueError('User active flag must be true or false')
            row['active'] = active in {'true', '1', 'yes'}
            rows.append(row)
    return rows


def import_passwords(path=None):
    """Apply explicit nonempty password cells, then clear them in one atomic update."""
    target = users_csv_path(path)
    with _exclusive_update(target):
        stamp = _stamp(target)
        rows = _read_admin_rows(target)
        pending = [row for row in rows if row.get('password', '') != '']
        if not pending:
            load_users(target)
            return 0, target
        for row in pending:
            row['password_hash'] = hash_password(row['password'])
        _atomic_write(target, rows, stamp)
    return len(pending), target

def update_user(username, *, command, display_name=None, active=None, keep_password=False, path=None):
    """Apply one deliberate local account edit, using an atomic private-file replace."""
    canonical = username.strip()
    key = normalize_username(canonical)
    target = users_csv_path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    with _exclusive_update(target):
        stamp = _stamp(target)
        if stamp is not None and any(row.get('password', '') != '' for row in _read_admin_rows(target)):
            raise ValueError('Pending password cells exist; run import-passwords before add or update')
        users = load_users(target) if stamp is not None else {}
        previous = users.get(key)
        if command == 'add' and previous:
            raise ValueError('That username already exists (matching is case-insensitive); use update')
        if command == 'update' and not previous:
            raise ValueError('That username does not exist; use add')
        if command not in {'add', 'update'}:
            raise ValueError('Choose add or update')
        if command == 'add' and keep_password:
            raise ValueError('A new user requires a password')
        name = (display_name if display_name is not None else (previous['display_name'] if previous else canonical)).strip()
        if not 1 <= len(name) <= 120 or any(ord(char) < 32 or ord(char) == 127 for char in name):
            raise ValueError('Display name must contain one to 120 printable characters')
        if keep_password:
            encoded = previous['password_hash']
        else:
            password = getpass.getpass('New password: ')
            confirmation = getpass.getpass('Confirm password: ')
            if not hmac.compare_digest(password.encode('utf-8'), confirmation.encode('utf-8')):
                raise ValueError('Passwords do not match')
            encoded = hash_password(password)
        users[key] = {'username': previous['username'] if previous else canonical,
                      'display_name': name, 'password_hash': encoded,
                      'active': active if active is not None else (previous['active'] if previous else True)}
        _atomic_write(target, users.values(), stamp)
    return users[key]['username'], target


def main(argv=None):
    parser = argparse.ArgumentParser(description='Add or update private CSV users without exposing passwords in shell history.')
    parser.add_argument('--file', dest='users_file', help='Private users CSV; defaults to USERS_CSV_PATH or data/users.csv')
    commands = parser.add_subparsers(dest='command', required=True)
    for name in ('add', 'update'):
        command = commands.add_parser(name, help=name.title() + ' a case-insensitive username')
        command.add_argument('username')
        command.add_argument('--display-name')
        command.add_argument('--active', choices=('true', 'false'))
        command.add_argument('--file', dest='users_file', default=argparse.SUPPRESS)
        if name == 'update':
            command.add_argument('--keep-password', action='store_true', help='Keep the hash while editing name or active status')
    command = commands.add_parser('import-passwords', help='Hash pending password cells and atomically clear them')
    command.add_argument('--file', dest='users_file', default=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    try:
        if args.command == 'import-passwords':
            count, path = import_passwords(args.users_file)
            print(str(count) + ' pending password(s) imported and cleared in ' + str(path))
            return 0
        username, path = update_user(args.username, command=args.command, display_name=args.display_name,
                                     active=None if args.active is None else args.active == 'true',
                                     keep_password=getattr(args, 'keep_password', False), path=args.users_file)
    except (OSError, ValueError) as exc:
        print('User update failed: ' + str(exc), file=sys.stderr)
        return 2
    except (EOFError, KeyboardInterrupt):
        print('\nUser update cancelled; no credentials changed.', file=sys.stderr)
        return 130
    print('User ' + username + ' saved to ' + str(path))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())

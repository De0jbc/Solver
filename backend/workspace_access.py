"""Account identity and server-configured workspace administration."""
import os
from fastapi import HTTPException
from auth import load_users

def user_id(user):
    return str(user.get('username', user.get('user_id', ''))).strip().casefold()

def is_admin(user):
    configured = os.getenv('WORKSPACE_ADMIN_USERS', os.getenv('INITIAL_ADMIN_USERNAME', ''))
    return user_id(user) in {name.strip().casefold() for name in configured.split(',') if name.strip()}

def require_admin(user):
    if not is_admin(user):
        raise HTTPException(403, 'Workspace administrator permission required')

def registered_users():
    return [{'user_id': key, 'username': value['username'], 'display_name': value['display_name']}
            for key, value in load_users().items() if value['active']]

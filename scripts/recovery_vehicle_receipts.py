"""Retain original registration evidence through restore and read-only probes."""
import re


def verify_vehicle_receipts(before, after):
    name='vehicle_creation_receipts'
    if name not in before and name not in after:
        return False
    for mapping in [before,after]:
        value=mapping.get(name)
        if not isinstance(value,dict) or set(value)!={'rows','sha256'} or type(value['rows']) is not int or value['rows']<0 or not isinstance(value['sha256'],str) or not re.fullmatch('[a-f0-9]{64}',value['sha256']):
            raise ValueError('Invalid vehicle receipt recovery evidence')
    if before[name]!=after[name]:
        raise ValueError('Original vehicle creation receipts changed during recovery')
    return True

"""Pure business rules; intentionally independent of Odoo for fast unit tests."""

def new_round_state(used, limit):
    if used < 0 or limit < 0:
        raise ValueError('Batas dan jumlah revisi tidak boleh negatif.')
    return 'active' if used < limit else 'pending'

def remaining(used, limit):
    return max(0, limit-used)

def can_update_status(old, new, assigned, terms, has_version):
    if not assigned or not terms:
        return False
    return ((new == 'work' and old in ('queue', 'work', 'revision')) or
            (new == 'review' and old == 'review' and has_version))

def status_bucket(state):
    if state == 'approved':
        return 'Selesai'
    if state in ('brief','queue'):
        return 'Belum dikerjakan'
    return 'Sedang dikerjakan'

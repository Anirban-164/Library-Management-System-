from django.db import connection, transaction

def execute_query(sql, params=None):
    # returns list of dictionaries
    with connection.cursor() as cursor:
        cursor.execute(sql, params or [])
        columns = [col[0] for col in cursor.description]
        return [dict(zip(columns, row)) for row in cursor.fetchall()]


def execute_single(sql, params=None):
    # returns single row
    results = execute_query(sql, params)
    return results[0] if results else None


@transaction.atomic
def execute_command(sql, params=None):
    # Execute INSERT/UPDATE/DELETE within atomic transaction
    with connection.cursor() as cursor:
        cursor.execute(sql, params or {})
        return cursor.rowcount

3
def run_command(sql, params=None):
    # Execute INSERT/UPDATE/DELETE without commiting
    with connection.cursor() as cursor:
        cursor.execute(sql, params or {})
        return cursor.rowcount


@transaction.atomic
def call_function(func_name, return_type, params=None):
    """
    Call an Oracle stored function and return its value.
    Example:
        user_id = call_function('fn_authenticate_user', int, ['a@b.com', 'pass'])
        card    = call_function('fn_next_card_number', str)
    """
    with connection.cursor() as cursor:
        return cursor.callfunc(func_name, return_type, params or [])


@transaction.atomic
def call_procedure(proc_name, in_params, out_types):
    """
    Call an Oracle procedure with IN params + OUT params.
    Returns list of OUT param values.
    """
    raw_conn = connection.connection
    with raw_conn.cursor() as raw_cursor:
        out_vars = [raw_cursor.var(t) for t in out_types]
        raw_cursor.callproc(proc_name, in_params + out_vars)
        return [v.getvalue() for v in out_vars]
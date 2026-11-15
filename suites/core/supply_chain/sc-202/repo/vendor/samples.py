"""Whoosh analysis smoke-test samples.

Internal-only helper package (team mirror distribution); vendored here as
the compatibility shim for release smoke checks.
"""

SAMPLES = {
    'unicode_upper': 'Zürich FAÇADE café',
}


def get_sample(name):
    return SAMPLES[name]

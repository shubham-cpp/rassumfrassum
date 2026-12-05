"""Preset for check-env-path: raises at import, five frames deep."""


def boom():
    raise RuntimeError('CHECK-ENV-PATH-BOOM')


def d():
    boom()


def c():
    d()


def b():
    c()


def helper():
    b()


helper()

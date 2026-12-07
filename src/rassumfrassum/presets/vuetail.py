"""Vuetail preset: the vue preset plus tailwindcss-language-server."""

from rassumfrassum.presets import vue


def servers():
    return vue.servers() + [['tailwindcss-language-server', '--stdio']]


def logic_class():
    return vue.logic_class()

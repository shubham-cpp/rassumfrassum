"""A logic class that cannot be subclassed: check's own
make_recording_logic then fails, an internal error (exit 3)."""

from rassumfrassum.frassum import LspLogic


class BadLogic(LspLogic):
    def __init_subclass__(cls, **kwargs):
        raise RuntimeError('CHECK-INTERNAL-BOOM')
